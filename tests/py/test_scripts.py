"""Port of tests/test-scripts.sh: hooks/metrics-event and method/scripts/*."""
import calendar
import json
import os
import re
import shutil
import stat
import subprocess
import unittest

from tests.py.helpers import BASH, FIXTURES, REPO, SandboxTest, clean_env, run, write, to_msys

HOOK = os.path.join(REPO, "hooks", "metrics-event")
HEALTH = os.path.join(REPO, "method", "scripts", "brain-health.sh")
METRICS = os.path.join(REPO, "method", "scripts", "brain-metrics.sh")
COLLECT = os.path.join(REPO, "method", "scripts", "collect-metrics.sh")
PYLINE = ("second-brain needs Python 3.9+ (macOS: xcode-select --install or brew install python; "
          "Windows: winget install Python.Python.3.13)")
FM = "---\ntype: %s\ndate: 2026-01-01\n---\n%s\n"


def lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


class ScriptsTest(SandboxTest):
    def setUp(self):
        super().setUp()
        # PATH without jq: symlinks to the basic tools only
        self.nojq = os.path.join(self.box, "nojq-bin")
        os.makedirs(self.nojq)
        for t in "bash grep sed find date mkdir cat dirname head tr awk sort wc rm mktemp basename".split():
            p = shutil.which(t)
            if p:
                os.symlink(p, os.path.join(self.nojq, t))
        self.repo = os.path.join(self.box, "repo")
        self.proj = os.path.join(self.box, "vault", "projects", "p")
        os.makedirs(self.repo)
        os.makedirs(self.proj)
        write(os.path.join(self.proj, "CONTEXT.md"))
        write(os.path.join(self.repo, "CLAUDE.local.md"), "state: see %s/CONTEXT.md\n" % to_msys(self.proj))
        self.ev = os.path.join(self.proj, "metrics", "events.jsonl")
        self.inp = json.dumps({"session_id": "s1", "cwd": self.repo})
        # healthy vault with a space in its path
        self.h = os.path.join(self.box, "health vault")
        os.makedirs(os.path.join(self.h, "projects", "p"))
        write(os.path.join(self.h, "home.md"), FM % ("project", "see [[note]]"))
        write(os.path.join(self.h, "note.md"), FM % ("note", "back to [[home]]"))

    def hook(self, path, event, stdin, cwd=None):
        return run([HOOK, event], stdin=stdin, env=clean_env(PATH=path, HOME=self.home), cwd=cwd)

    def sh(self, script, *args):
        return run([script] + list(args))

    @unittest.skipIf(os.name == "nt", "no exec bit on Windows")
    def test_hook_is_executable(self):
        self.assertTrue(os.stat(HOOK).st_mode & stat.S_IXUSR)

    def test_metrics_event(self):
        r = self.hook(os.environ["PATH"], "stop", self.inp)
        self.assertEqual(r.rc, 0, "metrics-event: exit 0")
        self.assertEqual(r.text, "", "metrics-event: silent")
        evs = lines(self.ev)
        self.assertEqual(len(evs), 1, "metrics-event: one line")
        self.assertEqual(json.loads(evs[0])["event"], "stop")
        self.assertEqual(json.loads(evs[0])["session_id"], "s1")
        self.hook(os.environ["PATH"], "session-start", self.inp)
        self.assertEqual(len(lines(self.ev)), 2, "metrics-event: appends")

    def test_metrics_event_no_jq(self):
        r = self.hook(self.nojq, "stop", self.inp)
        self.assertEqual(r.rc, 0)
        self.assertEqual(r.text, "")
        evs = lines(self.ev)
        self.assertEqual(len(evs), 1)
        self.assertRegex(evs[0], r'^\{"event":"stop","ts":".*","epoch":.*,"session_id":"s1"\}$')

    def test_metrics_event_garbage(self):
        bare = os.path.join(self.box, "bare")
        os.makedirs(bare)
        for g in (b"", b"not json at all", b'{"cwd":', b"}{][", b"\x01\x02\xff", b"\xff\xfe"):
            r = self.hook(os.environ["PATH"], "stop", g, cwd=bare)
            self.assertEqual(r.rc, 0, "garbage %r: exit 0" % g)
            self.assertEqual(r.text, "", "garbage %r: silent" % g)
        self.assertFalse(os.path.exists(self.ev), "metrics-event garbage: no file")
        r = self.hook(os.environ["PATH"], "stop", json.dumps({"cwd": bare}))
        self.assertEqual(str(r.rc) + r.text, "0", "no CLAUDE.local.md: exit 0")
        r = self.hook(os.environ["PATH"], "stop", "", cwd=self.repo)
        self.assertEqual(r.rc, 0, "empty stdin falls back to PWD: exit 0")

    def test_metrics_event_spaced_vault(self):
        sp = os.path.join(self.box, "My Brain", "projects", "p")
        write(os.path.join(sp, "CONTEXT.md"))
        repo2 = os.path.join(self.box, "repo2")
        write(os.path.join(repo2, "CLAUDE.local.md"), "state: see `%s/CONTEXT.md`\n" % to_msys(sp))
        r = self.hook(os.environ["PATH"], "stop", json.dumps({"session_id": "s2", "cwd": repo2}))
        self.assertEqual(r.rc, 0)
        self.assertEqual(r.text, "")
        self.assertEqual(json.loads(lines(os.path.join(sp, "metrics", "events.jsonl"))[0])["event"], "stop")

    def test_brain_health(self):
        r = self.sh(HEALTH, self.h)
        self.assertEqual(r.rc, 0, "exit 0 on healthy vault")
        self.assertIn("🧠 brain-health — %s" % self.h, r.both)
        self.assertIn("Healthy vault (2 notes)", r.both)
        # specs/ is structural like plans/: an unlinked spec is not an orphan
        write(os.path.join(self.h, "projects", "p", "specs", "2026-01-01-x-design.md"), FM % ("spec", "no links in"))
        r = self.sh(HEALTH, self.h)
        self.assertEqual(r.rc, 0, "unlinked spec not an orphan (exit 0)")
        self.assertNotIn("orphan", r.both, "spec flagged as orphan")
        write(os.path.join(self.h, "bad.md"), "no frontmatter\n")
        r = self.sh(HEALTH, self.h)
        self.assertEqual(r.rc, 1, "exit 1 with issues")
        self.assertIn("no frontmatter: bad.md", r.both)
        r = self.sh(HEALTH)
        self.assertEqual(r.rc, 2, "no arg: exit 2")
        self.assertIn("Usage: brain-health.sh <vault-path>", r.both)
        r = self.sh(HEALTH, os.path.join(self.box, "nope"))
        self.assertEqual(r.rc, 2, "missing vault: exit 2")

    def test_brain_metrics_no_arg(self):
        r = self.sh(METRICS)
        self.assertEqual(r.rc, 2)
        self.assertIn("Usage: brain-metrics.sh <vault-path>", r.both)

    def test_no_python(self):
        nopy = os.path.join(self.box, "nopy")
        os.makedirs(os.path.join(nopy, "method", "scripts"))
        write(os.path.join(nopy, "hooks", "find-python"), 'SB_PY=""\nreturn 1\n')
        for n, want in (("brain-metrics.sh", 0), ("collect-metrics.sh", 0), ("brain-health.sh", 1)):
            dst = os.path.join(nopy, "method", "scripts", n)
            shutil.copy(os.path.join(REPO, "method", "scripts", n), dst)
            r = run([dst, self.h], env=clean_env(PATH="/nonexistent", HOME=self.home))
            self.assertEqual(r.rc, want, "%s no Python: exit %d" % (n, want))
            self.assertEqual(r.err.rstrip("\n"), PYLINE, "%s no Python: install line on stderr" % n)
            self.assertEqual(r.text, "", "%s no Python: stdout empty" % n)

    def test_glob_vault(self):
        g = os.path.join(self.box, "My [Brain] ñ" if os.name == "nt" else "My [Brain] *ñ")
        os.makedirs(os.path.join(g, "projects", "p", "metrics"))
        write(os.path.join(g, "home.md"), FM % ("project", "ok"))
        write(os.path.join(g, "method", "rules.md"), FM % ("note", "bad"))
        write(os.path.join(g, "projects", "p", "metrics", "metrics.jsonl"),
              '{"date":"2026-12-01","type":"fix","duration":{"total_min":7},"tokens":{"in":10,"out":5}}\n')
        r = self.sh(HEALTH, g)
        self.assertEqual(r.rc, 0, "brain-health glob vault: exit 0")
        self.assertIn("Healthy vault (1 notes)", r.both, "healthy, method/ excluded")
        r = self.sh(METRICS, g)
        self.assertEqual(r.rc, 0, "brain-metrics glob vault: exit 0")
        self.assertIn("Projects: 1   Tasks: 1", r.both)
        self.assertIn("- fix: 1 task(s), avg total 7min, avg tokens 15", r.both)
        self.assertIn("Report complete — no malformed lines", r.both)

    def test_metrics_and_collect(self):
        r = self.sh(METRICS, self.h)
        self.assertEqual(r.rc, 0, "brain-metrics, no data: exit 0")
        self.assertIn("close a task with /second-brain:close", r.both)
        r = self.sh(COLLECT, os.path.join(self.box, "missing.jsonl"))
        self.assertEqual(r.rc, 2, "collect-metrics missing transcript: exit 2")
        self.assertIn("ERROR: transcript not found", r.both)
        r = self.sh(COLLECT)
        self.assertEqual(r.rc, 2, "collect-metrics no arg: exit 2")
        self.assertIn("Usage: collect-metrics.sh", r.both)

        def pm(name):
            out = self.sh(COLLECT, os.path.join(FIXTURES, "transcripts", name)).out
            m = re.search(r'"duration":(\{[^}]*\})', out)
            return m.group(1) if m else ""

        self.assertEqual(pm("metrics-plan-file.jsonl"), '{"total_min":30,"plan_min":12,"exec_min":18}')
        self.assertEqual(pm("metrics-plan-windows.jsonl"), '{"total_min":30,"plan_min":12,"exec_min":18}')
        self.assertEqual(pm("metrics-plan-legacy.jsonl"), '{"total_min":30,"plan_min":7,"exec_min":23}')
        self.assertEqual(pm("metrics-design-only.jsonl"), '{"total_min":30,"plan_min":null,"exec_min":30}')

    def test_collect_stop_without_epoch(self):
        sid = "metrics-plan-file"
        e = calendar.timegm((2026, 11, 26, 10, 0, 0))  # the transcript's first timestamp
        ev = os.path.join(self.box, "events.jsonl")
        write(ev, "".join(json.dumps(x) + "\n" for x in (
            {"session_id": sid, "event": "session-start", "epoch": e},
            {"session_id": sid, "event": "stop", "epoch": e + 3600},
            {"session_id": sid, "event": "stop"})))
        out = self.sh(COLLECT, os.path.join(FIXTURES, "transcripts", sid + ".jsonl"), ev).out
        self.assertIn('"total_min":60', out, "a stop event without epoch nulled the duration")

    def test_brain_metrics_same_name_projects(self):
        v = os.path.join(self.box, "dup vault")
        for parent in ("a", "b"):
            write(os.path.join(v, "projects", parent, "x", "metrics", "metrics.jsonl"),
                  '{"date":"2026-12-01","type":"fix","duration":{"total_min":7},"tokens":{"in":10,"out":5}}\n')
        r = self.sh(METRICS, v)
        self.assertIn("Projects: 2   Tasks: 2", r.both)
        self.assertEqual(r.both.count("── Project:"), 2, r.both)
        self.assertIn("- fix: 2 task(s)", r.both, "overall")
        self.assertEqual(r.both.count("- fix: 1 task(s)"), 2, "one task per project: " + r.both)

    def test_no_placeholders(self):
        for d in ("method/scripts", "hooks"):
            for root, _, files in os.walk(os.path.join(REPO, d)):
                for f in files:
                    p = os.path.join(root, f)
                    with open(p, "rb") as fh:
                        self.assertNotIn(b"@@", fh.read(), "@@ placeholder in %s" % p)


if __name__ == "__main__":
    unittest.main()
