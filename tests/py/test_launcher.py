"""Port of tests/test-launcher.sh: hooks/run-hook.cmd launcher and hooks/hooks.json wiring."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

from tests.py.helpers import BASH, REPO, SandboxTest, run, write

LAUNCHER = os.path.join(REPO, "hooks", "run-hook.cmd")
HOOKS_JSON = os.path.join(REPO, "hooks", "hooks.json")


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class LauncherTest(SandboxTest):
    def test_launcher_exists(self):
        self.assertTrue(os.path.isfile(LAUNCHER))

    def probe_dir(self):
        h = os.path.join(self.box, "h")
        os.makedirs(h)
        shutil.copy(LAUNCHER, os.path.join(h, "run-hook.cmd"))
        write(os.path.join(h, "probe"), '#!/bin/bash\necho "$*"\ncat\nexit "${PROBE_EXIT:-0}"\n')
        return h

    def test_args_and_stdin_pass_through(self):
        h = self.probe_dir()
        env = dict(os.environ)
        r = run([os.path.join(h, "run-hook.cmd"), "probe", "a", "b"], stdin="{}\n", env=env)
        self.assertEqual(r.both, "a b\n{}")

    def test_exit_code_propagates(self):
        h = self.probe_dir()
        env = dict(os.environ, PROBE_EXIT="3")
        r = run([os.path.join(h, "run-hook.cmd"), "probe"], env=env)
        self.assertEqual(r.rc, 3)

    def test_executable_bit(self):
        if sys.platform.startswith(("win", "cygwin", "msys")):
            # Git Bash derives -x from extension/shebang; the git index mode is checked instead.
            out = subprocess.run(["git", "-C", os.path.dirname(LAUNCHER), "ls-files", "-s", "--",
                                  os.path.basename(LAUNCHER)], capture_output=True).stdout.decode()
            self.assertEqual(out[:6], "100755", "launcher mode in git index")
        else:
            self.assertTrue(os.access(LAUNCHER, os.X_OK), "launcher is executable")

    def test_hooks_json(self):
        self.assertTrue(os.path.isfile(HOOKS_JSON), "hooks.json exists")
        text = read(HOOKS_JSON)
        self.assertNotIn(".sh", text, "hooks.json contains no .sh")
        names = re.findall(r'run-hook\.cmd\\" ([a-z-]*)', text)
        bad = [s for s in names if s not in ("session-start", "check-close", "check-brief", "metrics-event")]
        n = sum(1 for ln in text.splitlines() if "run-hook.cmd" in ln)
        self.assertEqual((bad, n), ([], 7), "hooks.json names only allowed scripts (7 entries)")
        data = json.loads(text)  # hooks.json parses as JSON
        groups = data["hooks"]["SessionStart"]

        def cmds(g):
            return [h["command"] for h in g["hooks"]]

        rules = [g for g in groups if any(re.search(r'run-hook\.cmd" session-start$', c) for c in cmds(g))]
        self.assertEqual(rules[0].get("matcher"), "startup|resume|clear|compact",
                         "SessionStart rules group matcher (includes resume)")
        metrics = [g for g in groups if any(re.search(r"metrics-event session-start$", c) for c in cmds(g))]
        self.assertNotIn("matcher", metrics[0], "SessionStart metrics group has no matcher")
        self.assertEqual(len(groups), 2, "SessionStart groups do not mix rules and metrics")


if __name__ == "__main__":
    unittest.main()
