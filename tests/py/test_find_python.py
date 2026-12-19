"""Tests for hooks/find-python (sourced Python finder). Fake interpreters are shell scripts in a sandbox."""
import os
import re
import sys
import unittest

from tests.py.helpers import BASH, REPO, SandboxTest, run, write

FIND = os.path.join(REPO, "hooks", "find-python")
ABS = ["/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]


def root_to_native(p):
    m = re.match(r"^/([A-Za-z])(/.*)?$", p)
    return (m.group(1).upper() + ":" + (m.group(2) or "/")) if m else p


def fake(path, rc):
    write(path, "#!/bin/sh\nexit %s\n" % rc)
    os.chmod(path, 0o755)


class TestFindPython(SandboxTest):
    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.box, "bin")
        self.wa = os.path.join(self.box, "WindowsApps")
        for d in (self.bin, self.wa, os.path.join(self.box, "p1"), os.path.join(self.box, "p2")):
            os.makedirs(d)
        fake(os.path.join(self.bin, "py312"), 0)
        fake(os.path.join(self.bin, "py38"), 1)
        fake(os.path.join(self.bin, "broken"), 1)
        fake(os.path.join(self.wa, "python3"), 0)

    def run_find(self, **env):
        """-> 'rc|SB_PY|SB_ROOT' (plus anything the finder wrongly prints); runs in a fresh bash."""
        e = dict(os.environ)
        e.pop("SECOND_BRAIN_PYTHON", None)  # a caller-exported override must not leak in
        e.update(env)
        r = run(["-c", '. "$0"; rc=$?; printf "%s|%s|%s" "$rc" "$SB_PY" "$SB_ROOT"', FIND], env=e)
        out = r.both
        if os.name == "nt":  # Git Bash prints SB_ROOT as /d/a/..., the tests know REPO as D:\a\...
            parts = out.split("|")
            if len(parts) == 3:
                parts[1:] = [os.path.normpath(root_to_native(x)) if x else x for x in parts[1:]]
                out = "|".join(parts)
        return out

    def test_override_wins(self):
        py = os.path.join(self.bin, "py312")
        self.assertEqual(self.run_find(PATH="/nonexistent", SECOND_BRAIN_PYTHON=py), "0|%s|%s" % (py, os.path.normpath(REPO)))

    def test_bad_overrides_skipped(self):
        for name in ("py38", "broken"):
            with self.subTest(name="%s override skipped" % name):
                py = os.path.join(self.bin, name)
                out = self.run_find(PATH="/nonexistent", SECOND_BRAIN_PYTHON=py)
                self.assertFalse(out.startswith("0|" + py), out)

    def test_old_python_on_path_skipped(self):
        p1 = os.path.join(self.box, "p1")
        fake(os.path.join(p1, "python3"), 1)
        out = self.run_find(PATH=p1, HOME=self.box, LOCALAPPDATA=os.path.join(self.box, "none"))
        self.assertNotIn(os.path.join(p1, "python3"), out)

    def test_good_python_on_path(self):
        p2 = os.path.join(self.box, "p2")
        fake(os.path.join(p2, "python3"), 0)
        self.assertEqual(self.run_find(PATH=p2), "0|%s|%s" % (os.path.join(p2, "python3"), os.path.normpath(REPO)))

    @unittest.skipIf(os.name == "nt", "fake launcher needs the exec bit")
    def test_py_launcher_crlf(self):
        # Windows py.exe prints sys.executable with a CRLF; the CR must not end up in the path.
        pybin = os.path.join(self.box, "pybin")
        os.makedirs(pybin)
        py = os.path.join(self.bin, "py312")
        write(os.path.join(pybin, "py"), "#!/bin/sh\nprintf '%%s\\r\\n' '%s'\n" % py)
        os.chmod(os.path.join(pybin, "py"), 0o755)
        out = self.run_find(PATH=pybin, LOCALAPPDATA=os.path.join(self.box, "none"))
        self.assertEqual(out, "0|%s|%s" % (py, os.path.normpath(REPO)))

    def test_windowsapps_alias_skipped(self):
        out = self.run_find(PATH=self.wa, LOCALAPPDATA=os.path.join(self.box, "none"))
        self.assertNotIn("WindowsApps", out)

    def test_no_candidate(self):
        if any(os.access(c, os.X_OK) for c in ABS):
            self.skipTest("absolute interpreter present; skipping the 'no candidate' case")
        out = self.run_find(PATH="/nonexistent", LOCALAPPDATA=os.path.join(self.box, "none"))
        self.assertEqual(out, "1||%s" % REPO)

    def test_empty_path_finds_absolute(self):
        have = any(os.access(c, os.X_OK) for c in ABS)
        usable = have and (sys.platform != "darwin"
                           or run(["/usr/bin/xcode-select", "-p"], bash=False).rc == 0
                           or os.access(ABS[0], os.X_OK) or os.access(ABS[1], os.X_OK))
        if not usable:
            self.skipTest("no usable absolute interpreter on this machine; skipping empty-PATH case")
        out = self.run_find(PATH="/nonexistent", LOCALAPPDATA=os.path.join(self.box, "none"))
        self.assertTrue(re.match(r"0\|/", out), out)


if __name__ == "__main__":
    unittest.main()
