"""Port of tests/test-check-close.sh: hooks/check-close."""
import json
import os
import time
import unittest

from tests.py.helpers import REPO, SandboxTest, clean_env, run, write

HOOK = os.path.join(REPO, "hooks", "check-close")
BLOCK = '"decision":"block"'
H = 3600


class CheckCloseTest(SandboxTest):
    def setUp(self):
        super().setUp()
        self.data = os.path.join(self.box, "data")
        self.repo = os.path.join(self.box, "repo")
        self.bare = os.path.join(self.box, "bare")
        self.ctx = os.path.join(self.home, "vault", "projects", "p", "CONTEXT.md")
        self.mark = os.path.join(self.data, "sessions", "s1.start")
        self.sessions = os.path.join(self.data, "sessions")
        os.makedirs(self.sessions)
        os.makedirs(self.bare)
        write(os.path.join(self.repo, "CLAUDE.local.md"), "see ~/vault/projects/p/CONTEXT.md\n")
        write(self.ctx)
        write(self.mark)
        self.IN = json.dumps({"session_id": "s1", "cwd": self.repo})

    def ago(self, path, hours):
        t = time.time() - hours * H
        os.utime(path, (t, t))

    def hook(self, ev, stdin, **extra):
        env = dict(HOME=self.home, CLAUDE_PLUGIN_DATA=self.data)
        env.update(extra)
        return run([HOOK, ev], stdin=stdin, env=clean_env(**env))

    def stale(self):
        self.ago(self.ctx, 3)
        self.ago(self.mark, 2)

    def clear_reminded(self):
        for n in os.listdir(self.sessions):
            if n.endswith(".reminded"):
                os.remove(os.path.join(self.sessions, n))

    def test_executable(self):
        self.assertTrue(os.access(HOOK, os.X_OK), "hook is executable")

    def test_stop_stale(self):
        self.stale()
        r = self.hook("stop", self.IN)
        self.assertEqual(r.rc, 0, "stop stale: exit 0")
        self.assertIn(BLOCK, r.text, "stop stale: block")
        self.assertIn("(~/vault/projects/p/CONTEXT.md)", r.text, "stop stale: message with ~ path")
        self.assertIn("Method close rule:", r.text, "stop stale: close rule text")
        self.assertIn("/second-brain:close routine now:", r.text, "stop stale: plugin command name")
        self.assertEqual(json.loads(r.text)["decision"], "block", "stop stale: json parses")

    def test_stop_fresh(self):
        self.stale()
        os.utime(self.ctx)
        r = self.hook("stop", self.IN)
        self.assertEqual(r.rc, 0, "stop fresh: exit 0")
        self.assertEqual(r.text, "", "stop fresh: no output")

    def test_stop_hook_active(self):
        self.stale()
        r = self.hook("stop", json.dumps({"session_id": "s1", "cwd": self.repo, "stop_hook_active": True}))
        self.assertEqual(r.text, "", "stop_hook_active: no output")

    def test_precompact(self):
        self.stale()
        r = self.hook("precompact", self.IN)
        self.assertEqual(r.rc, 0, "precompact stale: exit 0")
        self.assertIn('"systemMessage":', r.text, "precompact: systemMessage")
        self.assertIn('"hookEventName":"PreCompact"', r.text, "precompact: hookEventName")
        self.assertIn("~/vault/projects/p/CONTEXT.md", r.text, "precompact: path")
        self.assertIn("run /second-brain:close to persist", r.text, "precompact: plugin command in message")
        self.assertIn("per /second-brain:close:", r.text, "precompact: plugin command in context")
        self.assertEqual(json.loads(r.text)["hookSpecificOutput"]["hookEventName"], "PreCompact",
                         "precompact: json parses")
        r = self.hook("precompact", json.dumps({"session_id": "s1", "cwd": self.repo, "stop_hook_active": True}))
        self.assertIn("PreCompact", r.text, "precompact ignores stop_hook_active")

    def test_session_start_rerun_keeps_marker(self):
        self.ago(self.mark, 2)
        os.utime(self.ctx)
        run([os.path.join(REPO, "hooks", "session-start")], stdin=self.IN,
            env=clean_env(HOME=self.home, CLAUDE_PLUGIN_DATA=self.data, CLAUDE_PLUGIN_ROOT=REPO))
        r = self.hook("stop", self.IN)
        self.assertEqual(r.text, "", "after session-start re-run: CONTEXT updated earlier, no output")

    def test_no_marker_fallback(self):
        os.remove(self.mark)
        os.utime(self.ctx)
        r = self.hook("stop", self.IN)
        self.assertEqual(r.text, "", "no marker, CONTEXT now: no output")
        self.ago(self.ctx, 2)
        self.clear_reminded()
        r = self.hook("stop", self.IN)
        self.assertIn(BLOCK, r.text, "no marker, CONTEXT 2h ago: block")

    def test_reminded_once_per_session(self):
        self.stale()
        r = self.hook("stop", self.IN)
        self.assertIn(BLOCK, r.text, "reminded: 1st stop blocks")
        self.assertTrue(os.path.isfile(os.path.join(self.sessions, "s1.reminded")), "reminded: flag created")
        r = self.hook("stop", self.IN)
        self.assertEqual(r.rc, 0, "reminded: 2nd stop exit 0")
        self.assertEqual(r.text, "", "reminded: 2nd stop no output")
        r = self.hook("stop", json.dumps({"session_id": "s2", "cwd": self.repo}))
        self.assertIn(BLOCK, r.text, "reminded: other session still blocks")
        r = self.hook("precompact", self.IN)
        self.assertIn("PreCompact", r.text, "reminded: precompact still emits")

    def test_no_plugin_data(self):
        self.stale()
        for label in ("no plugin data: 1st stop blocks", "no plugin data: 2nd stop blocks again",
                      "no plugin data: fallback block"):
            r = run([HOOK, "stop"], stdin=self.IN, env=clean_env(HOME=self.home))
            self.assertIn(BLOCK, r.text, label)

    def test_unsafe_session_id(self):
        self.ago(self.mark, 3)
        os.utime(self.ctx)
        r = self.hook("stop", json.dumps({"session_id": "../s1", "cwd": self.repo}))
        self.assertEqual(r.text, "", "unsafe session id: fallback, fresh CONTEXT no output")

    def test_no_claude_local(self):
        self.stale()
        r = self.hook("stop", json.dumps({"session_id": "s1", "cwd": self.bare}))
        self.assertEqual(r.rc, 0, "no CLAUDE.local.md: exit 0")
        self.assertEqual(r.text, "", "no CLAUDE.local.md: no output")

    def test_garbage_stdin(self):
        r = run([HOOK, "stop"], stdin="not json {{{", cwd=self.bare,
                env=clean_env(HOME=self.home, CLAUDE_PLUGIN_DATA=self.data))
        self.assertEqual(r.rc, 0, "garbage stdin: exit 0")
        self.assertEqual(r.text, "", "garbage stdin: no output")


if __name__ == "__main__":
    unittest.main()
