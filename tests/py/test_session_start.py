"""Port of tests/test-session-start.sh: hooks/session-start and method/rules.md."""
import json
import os
import shutil
import time
import unittest

from tests.py.helpers import BASH, FIXTURES, REPO, SandboxTest, clean_env, run, write

HOOK = os.path.join(REPO, "hooks", "session-start")
RULES = os.path.join(REPO, "method", "rules.md")
WARNING = ('{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":'
           '"second-brain: rules not loaded — install Python 3.9+"}}')


class SessionStartTest(SandboxTest):
    def setUp(self):
        super().setUp()
        self.vault = os.path.join(self.box, "my vault")
        self.data = os.path.join(self.box, "data")
        os.makedirs(os.path.join(self.vault, "projects"))
        os.makedirs(self.data)
        self.sessions = os.path.join(self.data, "sessions")

    def hook(self, stdin, **extra):
        env = dict(HOME=self.home, CLAUDE_PLUGIN_ROOT=REPO, CLAUDE_PLUGIN_DATA=self.data,
                   CLAUDE_PLUGIN_OPTION_VAULT=self.vault)
        env.update(extra)
        return run([HOOK], stdin=stdin, env=clean_env(**env))

    def age(self, name, secs):
        p = os.path.join(self.sessions, name)
        t = time.time() - secs
        os.utime(p, (t, t))
        return p

    def test_files(self):
        self.assertTrue(os.access(HOOK, os.X_OK), "hook is executable")
        self.assertTrue(os.path.isfile(RULES), "rules.md exists")
        with open(RULES, encoding="utf-8") as f:
            self.assertNotIn("@@", f.read(), "rules.md has no @@")

    def test_normal(self):
        r = self.hook('{"session_id":"abc"}')
        self.assertEqual(r.rc, 0, "normal: exit 0")
        self.assertTrue(r.text.startswith('{"hookSpecificOutput":'), "normal: JSON shape")
        ctx = json.loads(r.text)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Vault: " + self.vault, ctx, "normal: vault line (with spaces)")
        self.assertIn("Method docs: " + REPO + "/method", ctx, "normal: method docs line")
        self.assertIn("Always-active rules", r.text, "normal: rules heading")
        self.assertNotIn("not set up", r.text, "normal: no not-set-up line")
        self.assertNotIn("Old sbm", r.text, "normal: no old-sbm line")
        self.assertTrue(os.path.isfile(os.path.join(self.sessions, "abc.start")), "marker written")
        j = json.loads(r.text)["hookSpecificOutput"]
        self.assertIn("Always-active rules", j["additionalContext"], "json: additionalContext has rules")
        self.assertIn("Vault: " + self.vault, j["additionalContext"], "json: vault path round-trips")
        self.assertEqual(j["hookEventName"], "SessionStart", "json: event name")

    def test_compact_resume(self):
        r = self.hook('{"session_id":"c","source":"compact"}')
        self.assertIn("Context was compacted", r.text)
        self.assertIn("If a plan was being run", r.text)
        self.assertIn("Otherwise carry on", r.text)
        self.assertIn("still running", r.text)
        self.assertIn("If you are a subagent", r.text)

    def test_no_resume_on_startup(self):
        for stdin in ('{"session_id":"s","source":"startup"}', '{"session_id":"s"}'):
            self.assertNotIn("Context was compacted", self.hook(stdin).text)

    def test_empty_vault(self):
        r = self.hook('{"session_id":"x"}', CLAUDE_PLUGIN_OPTION_VAULT="")
        self.assertEqual(r.rc, 0, "empty vault: exit 0")
        self.assertIn("run /second-brain:setup", r.text, "empty vault: setup hint")
        self.assertIn('Vault folder\\" is not set', r.text, "empty vault: points to /config")
        self.assertIn("/config", r.text, "empty vault: config guidance")
        self.assertNotIn("not set up", r.text, "empty vault: no not-set-up line")

    def test_vault_without_projects(self):
        r = self.hook("{}", CLAUDE_PLUGIN_OPTION_VAULT=os.path.join(self.box, "nope"))
        self.assertIn("run /second-brain:setup", r.text, "vault without projects/: setup hint")
        self.assertIn("Second brain not set up", r.text, "vault without projects/: not set up line")
        self.assertNotIn("is not set", r.text, "vault without projects/: no /config line")

    def test_old_sbm(self):
        ch = os.path.join(self.box, "ch")
        write(os.path.join(ch, ".second-brain", "config.json"))
        r = self.hook("{}", CLAUDE_HOME=ch)
        self.assertIn("Old sbm install detected", r.text, "old sbm config.json: warning")
        os.remove(os.path.join(ch, ".second-brain", "config.json"))
        write(os.path.join(ch, ".second-brain", "config"))
        r = self.hook("{}", CLAUDE_HOME=ch)
        self.assertIn("Old sbm install detected", r.text, "legacy sbm config: warning")

    def test_garbage_stdin(self):
        r = self.hook("not json {{{")
        self.assertEqual(r.rc, 0, "garbage stdin: exit 0")
        self.assertIn("Always-active rules", r.text, "garbage stdin: rules emitted")
        self.assertEqual(os.listdir(self.sessions) if os.path.isdir(self.sessions) else [], [],
                         "garbage stdin: no marker")

    def test_no_plugin_data(self):
        r = self.hook('{"session_id":"q"}', CLAUDE_PLUGIN_DATA="")
        self.assertEqual(r.rc, 0, "no plugin data: exit 0")
        self.assertIn("Always-active rules", r.text, "no plugin data: rules emitted")

    def test_no_plugin_root(self):
        r = run([HOOK], stdin="{}", env=clean_env(HOME=self.home, CLAUDE_PLUGIN_OPTION_VAULT=self.vault))
        ctx = json.loads(r.text)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Method docs: " + REPO + "/method", ctx, "no PLUGIN_ROOT: derived from script dir")
        self.assertIn("Always-active rules", r.text, "no PLUGIN_ROOT: rules emitted")

    def test_old_markers_cleaned(self):
        self.hook('{"session_id":"old1"}')
        self.age("old1.start", 20 * 365 * 86400)
        self.hook('{"session_id":"new1"}')
        self.assertFalse(os.path.isfile(os.path.join(self.sessions, "old1.start")), "old markers cleaned")
        self.assertTrue(os.path.isfile(os.path.join(self.sessions, "new1.start")), "new marker kept")

    def test_marker_mtime_kept(self):
        self.hook('{"session_id":"keep1"}')
        p = self.age("keep1.start", 2 * 3600)
        self.hook('{"session_id":"keep1"}')
        self.assertTrue(os.path.isfile(p), "marker mtime kept on re-run")
        self.assertGreaterEqual(time.time() - os.path.getmtime(p), 60 * 60, "marker mtime kept on re-run")

    def test_claude_config_dir(self):
        cfg = os.path.join(self.box, "cfg")
        write(os.path.join(cfg, ".second-brain", "config.json"))
        r = self.hook('{"session_id":"cfg1"}', CLAUDE_CONFIG_DIR=cfg)
        self.assertIn("Old sbm install detected", r.text, "CLAUDE_CONFIG_DIR: old sbm detected")

    def test_reminded_pruned(self):
        self.hook('{"session_id":"first"}')
        write(os.path.join(self.sessions, "old1.reminded"))
        write(os.path.join(self.sessions, "fresh1.reminded"))
        self.age("old1.reminded", 26 * 365 * 86400)
        self.hook('{"session_id":"prune1"}')
        self.assertFalse(os.path.exists(os.path.join(self.sessions, "old1.reminded")), "reminded pruning")
        self.assertTrue(os.path.exists(os.path.join(self.sessions, "fresh1.reminded")),
                        "old .reminded pruned, fresh kept")

    def test_current_sid_survives_prune(self):
        self.hook('{"session_id":"first"}')
        for n in ("cur1.start", "cur1.reminded", "other1.reminded"):
            write(os.path.join(self.sessions, n))
            self.age(n, 26 * 365 * 86400)
        self.hook('{"session_id":"cur1"}')
        self.assertTrue(os.path.exists(os.path.join(self.sessions, "cur1.start"))
                        and os.path.exists(os.path.join(self.sessions, "cur1.reminded")),
                        "current sid's old .start/.reminded survive prune")
        self.assertFalse(os.path.exists(os.path.join(self.sessions, "other1.reminded")),
                         "other sid's old .reminded still pruned")

    def test_non_utf8_stdin(self):
        r = run([HOOK], stdin=b"\xff\xfe", env=clean_env(
            HOME=self.home, CLAUDE_PLUGIN_ROOT=REPO, CLAUDE_PLUGIN_OPTION_VAULT=self.vault))
        self.assertEqual(r.rc, 0, "non-UTF-8 stdin: exit 0")
        self.assertEqual(r.err, "", "non-UTF-8 stdin: no stderr")

    def test_no_python(self):
        d = os.path.join(self.box, "nopy", "hooks")
        os.makedirs(d)
        shutil.copy(HOOK, os.path.join(d, "session-start"))
        write(os.path.join(d, "find-python"), 'SB_PY=""\nreturn 1\n')
        r = run([os.path.join(d, "session-start")], stdin="{}",
                env={"PATH": "/nonexistent", "HOME": self.home})
        self.assertEqual(r.rc, 0, "no Python: exit 0")
        self.assertEqual(r.text, WARNING, "no Python: warning JSON")


if __name__ == "__main__":
    unittest.main()
