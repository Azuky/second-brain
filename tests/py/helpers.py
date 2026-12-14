"""Shared helpers for the black-box suites: sandbox dirs and running the bash stubs."""
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FIXTURES = os.path.join(REPO, "tests", "fixtures")
# Stubs and the finder must keep working under bash 3.2 (macOS /bin/bash), so prefer it.
BASH = "/bin/bash" if os.path.exists("/bin/bash") else "bash"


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
    env.update({k: v for k, v in extra.items() if v is not None})
    return env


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
