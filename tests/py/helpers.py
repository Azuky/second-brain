"""Shared helpers for the black-box suites: sandbox dirs and running the bash stubs."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FIXTURES = os.path.join(REPO, "tests", "fixtures")


def _find_bash():
    """Stubs and the finder must keep working under bash 3.2 (macOS /bin/bash), so prefer it.
    On Windows plain `bash` may be the WSL launcher in System32 (prints UTF-16 and runs nothing),
    so use Git Bash from its usual places, like hooks/run-hook.cmd does."""
    if os.path.exists("/bin/bash"):
        return "/bin/bash"
    if os.name == "nt":
        roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")]
        for root in filter(None, roots):
            cand = os.path.join(root, "Git", "bin", "bash.exe")
            if os.path.exists(cand):
                return cand
        for d in os.environ.get("PATH", "").split(os.pathsep):
            low = d.lower()
            if "system32" in low or "sysnative" in low or "windowsapps" in low:
                continue
            cand = os.path.join(d, "bash.exe")
            if os.path.exists(cand):
                return cand
    return shutil.which("bash") or "bash"


BASH = _find_bash()


class Result:
    def __init__(self, cp):
        self.rc = cp.returncode
        self.out = cp.stdout.decode("utf-8", "replace")
        self.err = cp.stderr.decode("utf-8", "replace")

    @property
    def text(self):
        """stdout without trailing newlines, like bash `$(...)`."""
        return self.out.rstrip("\n")

    @property
    def both(self):
        """stdout then stderr, like `2>&1` (not interleaved)."""
        return (self.out + self.err).rstrip("\n")


def clean_env(**extra):
    """Like `env -i PATH=$PATH HOME=... VAR=...`: only PATH plus what is given (None drops a var)."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    # CI pins the interpreter per matrix leg; keep it, or a bare PATH may find none (Windows toolcache)
    if os.environ.get("SECOND_BRAIN_PYTHON"):
        env["SECOND_BRAIN_PYTHON"] = os.environ["SECOND_BRAIN_PYTHON"]
    env.update({k: v for k, v in extra.items() if v is not None})
    return env


def to_msys(p):
    """C:\\x\\y -> /c/x/y, the form Git Bash tools (and the old bash code) write; unchanged off Windows."""
    if os.name != "nt":
        return p
    m = re.match(r"^([A-Za-z]):[\\/]?(.*)$", p)
    return "/%s/%s" % (m.group(1).lower(), m.group(2).replace("\\", "/")) if m else p.replace("\\", "/")


def run(args, stdin="", env=None, cwd=None, bash=True):
    """Run a script (through bash by default) and capture rc/stdout/stderr. stdin is str or bytes."""
    cmd = ([BASH] if bash else []) + list(args)
    data = stdin.encode("utf-8") if isinstance(stdin, str) else stdin
    return Result(subprocess.run(cmd, input=data, env=env if env is not None else clean_env(),
                                 cwd=cwd, capture_output=True))


def write(path, text="", mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8", "newline": ""})) as f:
        f.write(text)
    return path


class SandboxTest(unittest.TestCase):
    """Each test gets self.box (a fresh temp dir) and self.home (box/home)."""

    def setUp(self):
        self.box = os.path.realpath(tempfile.mkdtemp())
        self.home = os.path.join(self.box, "home")
        os.makedirs(self.home)
        self.addCleanup(shutil.rmtree, self.box, True)
