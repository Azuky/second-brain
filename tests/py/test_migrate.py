"""Port of tests/test-migrate.sh: behavioral tests for scripts/migrate-sbm.

Fixtures are materialized from tests/fixtures/sbm-install (a frozen capture of a real
`sbm install --yes`) into a sandbox; the real ~/.claude and vault are never touched.
"""
import contextlib
import filecmp
import hashlib
import io
import json
import os
import re
import shutil
import unittest

from second_brain import common
from tests.py.helpers import FIXTURES, REPO, SandboxTest, clean_env, run, to_msys, write

MATERIALIZE = os.path.join(FIXTURES, "sbm-install", "materialize")
MIGRATE = os.path.join(REPO, "scripts", "migrate-sbm")
PYLINE = ("second-brain needs Python 3.9+ (macOS: xcode-select --install or brew install python; "
          "Windows: winget install Python.Python.3.13)")
SBM_RE = re.compile(r"check-close|check-brief|metrics-event")


def backed_up(bk, p):
    """Where --apply backs up absolute path p: <bk><p>, with the drive as a folder on Windows (C: -> C)."""
    drive, rest = os.path.splitdrive(p)
    return os.path.join(bk, drive.replace(":", ""), rest.lstrip("/\\")) if drive else bk + p


def tree_sum(d):
    out = []
    for root, _, files in os.walk(d):
        for f in files:
            p = os.path.join(root, f)
            with open(p, "rb") as fh:
                out.append((os.path.relpath(p, d), hashlib.sha256(fh.read()).hexdigest()))
    return sorted(out)


def read(p):
    with open(p, encoding="utf-8", newline="") as f:
        return f.read()


def load(p):
    return json.loads(read(p))


def dump(p, obj):
    write(p, json.dumps(obj, indent=2) + "\n")


def section(out, header):
    """Lines (stripped of the 2-space indent check left to caller) under a header until the next capitalised line."""
    res, on = [], False
    for ln in out.splitlines():
        if ln == header:
            on = True
        elif re.match(r"[A-Z]", ln):
            on = False
        elif on:
            res.append(ln)
    return res


class MigrateTest(SandboxTest):
    def setUp(self):
        super().setUp()
        self.env = dict(os.environ, HOME=self.home)

    def make_fx(self, n):
        """Frozen sbm install in box/<n>; sets self.ch, v, man, bk. Adds a user hook + keys and user text."""
        if not shutil.which("jq"):
            self.skipTest("jq not installed (needed by the materialize script)")
        base = os.path.join(self.box, n)
        self.base = base
        self.ch, self.v, self.bk = (os.path.join(base, x) for x in ("claude-home", "vault", "backup"))
        self.man = os.path.join(self.ch, ".second-brain", "manifest.json")
        os.makedirs(os.path.join(base, "home"))
        r = run([MATERIALIZE, to_msys(self.ch), to_msys(self.v)], env=self.env)
        self.assertEqual(r.rc, 0, "materialize (%s): %s" % (n, r.both[-300:]))
        sp = os.path.join(self.ch, "settings.json")
        s = load(sp)
        s["model"] = "opus"
        s["permissions"] = {"allow": ["Bash(ls)"]}
        s["hooks"]["Stop"] += [{"hooks": [{"type": "command", "command": "/usr/local/bin/my-stop-hook"}]}]
        s["hooks"]["Notification"] = [{"hooks": [{"type": "command", "command": "/usr/local/bin/notify"}]}]
        dump(sp, s)
        cp = os.path.join(self.ch, "CLAUDE.md")
        write(cp, "USER TOP TEXT\n\n" + read(cp) + "\nUSER BOTTOM TEXT\n")

    def mig(self, *args, env=None):
        r = run([MIGRATE] + list(args), env=env or self.env)
        return r.rc, r.both

    def removable(self):
        keys = [common.normalize_path(k) for k in load(self.man) if not k.endswith("#block")]
        method = os.path.normcase(os.path.join(self.v, "method")) + os.sep
        return [k for k in keys if not os.path.normcase(k).startswith(method)]

    def test_plan(self):
        self.make_fx("t1")
        before = tree_sum(os.path.join(self.box, "t1"))
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertEqual(rc, 0, "plan exits 0: " + out)
        ls = out.splitlines()
        paths = self.removable()
        self.assertGreater(len(paths), 5)
        for p in paths:
            self.assertIn("  " + p, ls, "not in plan: " + p)
        self.assertNotIn("#block", out, "#block listed in plan")
        self.assertNotIn(self.v + "/method/", out, "method/ file listed individually")
        self.assertIn("SETTINGS: remove 6 hook entries", ls)
        self.assertIn("CLAUDE.md: remove managed block", ls)
        self.assertIn("VAULT: rename method/ -> method.sbm-old/", ls)
        self.assertEqual(before, tree_sum(os.path.join(self.box, "t1")), "plan modified the tree")
        rc, _ = self.mig("--claude-home", self.ch, "--vault", self.v + "/", "--plan")
        self.assertEqual(rc, 0, "vault with trailing slash accepted")

    def test_keep_edited_and_new(self):
        self.make_fx("t2")
        with open(os.path.join(self.ch, "commands", "close.md"), "a") as f:
            f.write("my edit\n")
        write(os.path.join(self.ch, "commands", "start.md.new"), "pending\n")
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertIn("  " + os.path.join(self.ch, "commands", "close.md"), section(out, "KEEP (edited):"))
        self.assertIn("  " + os.path.join(self.ch, "commands", "start.md.new"), section(out, "KEEP (pending .new):"))
        self.assertNotIn("  " + os.path.join(self.ch, "commands", "close.md"), section(out, "REMOVE:"))
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.ch, "commands", "close.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.ch, "commands", "start.md.new")))

    def test_full_apply_and_second_apply(self):
        self.make_fx("t3")
        removed = self.removable()
        before_s = os.path.join(self.base, "settings.before")
        before_c = os.path.join(self.base, "claude.before")
        shutil.copy(os.path.join(self.ch, "settings.json"), before_s)
        shutil.copy(os.path.join(self.ch, "CLAUDE.md"), before_c)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 0, "apply exits 0: " + out)
        for p in removed:
            self.assertFalse(os.path.exists(p), "still there: " + p)
            self.assertTrue(os.path.isfile(backed_up(self.bk, p)), "no backup (mirroring absolute paths): " + p)
        self.assertTrue(filecmp.cmp(backed_up(self.bk, os.path.join(self.ch, "settings.json")), before_s, False),
                        "pre-edit settings.json backed up")
        self.assertTrue(filecmp.cmp(backed_up(self.bk, os.path.join(self.ch, "CLAUDE.md")), before_c, False),
                        "pre-edit CLAUDE.md backed up")
        s = load(os.path.join(self.ch, "settings.json"))
        self.assertEqual(s["model"], "opus")
        self.assertEqual(s["permissions"]["allow"][0], "Bash(ls)")
        self.assertEqual(s["hooks"]["Notification"][0]["hooks"][0]["command"], "/usr/local/bin/notify")
        self.assertEqual(len(s["hooks"]["Stop"]), 1)
        self.assertEqual(s["hooks"]["Stop"][0]["hooks"][0]["command"], "/usr/local/bin/my-stop-hook")
        self.assertIsNone(SBM_RE.search(read(os.path.join(self.ch, "settings.json"))), "sbm hooks left in settings")
        for ev in ("SessionStart", "PreCompact", "SubagentStop"):
            self.assertNotIn(ev, s["hooks"], "empty event arrays remain")
        md = read(os.path.join(self.ch, "CLAUDE.md"))
        self.assertIn("USER TOP TEXT", md)
        self.assertIn("USER BOTTOM TEXT", md)
        self.assertNotIn("SECOND BRAIN METHOD", md, "markers remain")
        self.assertEqual(md.rstrip("\n"), "USER TOP TEXT\n\nUSER BOTTOM TEXT", "blank line collapsed")
        self.assertFalse(os.path.exists(os.path.join(self.ch, ".second-brain")), ".second-brain left")
        self.assertTrue(os.path.isdir(os.path.join(self.v, "method.sbm-old")))
        self.assertFalse(os.path.exists(os.path.join(self.v, "method")), "vault rename")
        self.assertTrue(os.path.isdir(os.path.join(self.v, "projects")), "vault damaged")
        # second apply -> exit 1 nothing to migrate
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 1, out)
        self.assertIn("nothing to migrate", out.lower())

    def test_edited_block_kept(self):
        self.make_fx("t4")
        cp = os.path.join(self.ch, "CLAUDE.md")
        write(cp, re.sub(r"(?m)^# Personal working method", "# Personal working method (mine)", read(cp)))
        before = read(cp)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertIn("CLAUDE.md: block edited, keep", out.splitlines(), "edited block: " + out)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 0)
        self.assertEqual(read(cp), before, "edited CLAUDE.md modified")

    def test_corrupt_markers_kept(self):
        self.make_fx("t4b")
        cp = os.path.join(self.ch, "CLAUDE.md")
        with open(cp, "a") as f:
            f.write("<!-- BEGIN SECOND BRAIN METHOD -->\n")
        before = read(cp)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(read(cp), before)
        self.assertIn("CLAUDE.md: block edited, keep", out.splitlines(), "corrupt markers: " + out)

    def test_vault_mismatch(self):
        self.make_fx("t5")
        before = tree_sum(self.base)
        other = os.path.join(self.base, "other")
        os.makedirs(other)
        rc, out = self.mig("--claude-home", self.ch, "--vault", other, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 5, out)
        self.assertIn(self.v, out)
        self.assertIn(other, out)
        self.assertEqual(before, tree_sum(self.base), "mismatch wrote files")
        self.assertFalse(os.path.exists(self.bk))

    def write_bom(self, path, obj):
        with open(path, "w", encoding="utf-8-sig", newline="\n") as f:
            f.write(json.dumps(obj, indent=2) + "\n")

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "chmod 000 does not block reads here")
    def test_unexpected_oserror_exits_7(self):
        self.make_fx("t10")
        locked = self.removable()[0]
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o644)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertEqual(rc, 7, out)
        self.assertIn("error:", out)
        self.assertNotIn("Traceback", out)

    def test_bom_settings_and_config(self):
        self.make_fx("t11")
        sp = os.path.join(self.ch, "settings.json")
        self.write_bom(sp, load(sp))
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertEqual(rc, 0, out)
        self.assertIn("SETTINGS: remove 6 hook entries", out.splitlines())
        cp = os.path.join(self.ch, ".second-brain", "config.json")
        cfg = load(cp)
        cfg["vault"] = os.path.join(self.base, "elsewhere")
        self.write_bom(cp, cfg)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertEqual(rc, 5, "BOM config.json vault read: " + out)

    @unittest.skipIf(os.name == "nt", "symlinks need privileges on Windows")
    def test_symlinked_sbm_dir(self):
        self.make_fx("t12")
        link = os.path.join(self.ch, ".second-brain")
        real = os.path.join(self.base, "real-sbm")
        shutil.move(link, real)
        os.symlink(real, link)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.lexists(link), "symlink left")
        self.assertTrue(os.path.isfile(os.path.join(real, "manifest.json")), "link target touched")
        self.assertTrue(os.path.isfile(os.path.join(backed_up(self.bk, link), "manifest.json")), "no backup")

    @unittest.skipUnless(os.name == "nt", "drive letters are Windows-only")
    def test_vault_mismatch_drive_case(self):
        self.make_fx("t13")
        cp = os.path.join(self.ch, ".second-brain", "config.json")
        cfg = load(cp)
        cfg["vault"] = self.v[0].swapcase() + self.v[1:]
        dump(cp, cfg)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertEqual(rc, 0, out)

    def test_settings_untouched_when_dump_fails(self):
        from unittest import mock
        from second_brain import migrate_sbm
        self.make_fx("t14")
        sp = os.path.join(self.ch, "settings.json")
        before = read(sp)
        argv = ["--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk]
        with mock.patch.object(migrate_sbm.json, "dumps", side_effect=ValueError("boom")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            rc = migrate_sbm.main(argv)
        self.assertEqual(rc, 7)
        self.assertEqual(before, read(sp), "settings.json truncated")

    def test_no_python(self):
        self.make_fx("t6")
        nopy = os.path.join(self.base, "nopy")
        os.makedirs(os.path.join(nopy, "scripts"))
        shutil.copy(MIGRATE, os.path.join(nopy, "scripts", "migrate-sbm"))
        write(os.path.join(nopy, "hooks", "find-python"), 'SB_PY=""\nreturn 1\n')
        before = tree_sum(self.ch)
        r = run([os.path.join(nopy, "scripts", "migrate-sbm"), "--claude-home", self.ch, "--vault", self.v, "--plan"],
                env=clean_env(PATH="/nonexistent", HOME=self.home))
        self.assertEqual(r.rc, 9, "no Python -> exit 9: " + r.both)
        self.assertEqual(r.both, PYLINE, "no Python: install line")
        self.assertEqual(before, tree_sum(self.ch), "no-Python path writes nothing")

    def test_existing_method_sbm_old(self):
        self.make_fx("t8")
        write(os.path.join(self.v, "method.sbm-old", "marker"), "keep\n")
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        n = [d for d in os.listdir(self.v) if d.startswith("method.sbm-old-")]
        self.assertEqual((rc, len(n)), (0, 1), out)
        self.assertTrue(os.path.isfile(os.path.join(self.v, "method.sbm-old", "marker")))
        self.assertFalse(os.path.exists(os.path.join(self.v, "method")))

    def test_nothing_installed_and_usage(self):
        empty = os.path.join(self.box, "empty")
        os.makedirs(empty)
        rc, _ = self.mig("--claude-home", empty, "--vault", empty + "/v", "--plan")
        self.assertEqual(rc, 1, "no sbm install -> exit 1")
        rc, _ = self.mig("--claude-home", empty, "--vault", empty + "/v")
        self.assertEqual(rc, 2, "missing mode -> exit 2")
        self.make_fx("t9")
        rc, _ = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply")
        self.assertEqual(rc, 2, "--apply without --backup-dir -> exit 2")
        before = tree_sum(self.base)
        for bad in ("", "relative/dir", "${CLAUDE_PLUGIN_DATA}/migration-backup/x"):
            rc, _ = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", bad)
            self.assertEqual(rc, 2, "bad --backup-dir '%s' -> exit 2" % bad)
        self.assertEqual(before, tree_sum(self.base), "bad --backup-dir wrote files")

    def test_crlf_jq(self):
        """A jq that writes CRLF (native Windows jq.exe through a pipe) must not break the migration."""
        self.make_fx("t10")
        crbin = os.path.join(self.base, "crbin")
        write(os.path.join(crbin, "jq"),
              '#!/bin/bash\nreal="$(PATH="${PATH#*:}" command -v jq)"\n'
              'out="$("$real" "$@")"; rc=$?\n'
              '[ -n "$out" ] && printf \'%s\\n\' "$out" | awk \'{ printf "%s\\r\\n", $0 }\'\nexit $rc\n')
        os.chmod(os.path.join(crbin, "jq"), 0o755)
        env = dict(self.env, PATH=crbin + ":" + os.environ["PATH"])
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan", env=env)
        ls = out.splitlines()
        for f in ("agents/implementer.md agents/tester.md commands/close.md commands/gate.md commands/kickoff.md "
                  "commands/learn.md commands/new-project.md commands/start.md hooks/check-brief.sh "
                  "hooks/check-close.sh hooks/metrics-event.sh").split():
            self.assertIn("  " + os.path.join(self.ch, *f.split("/")), ls, "CRLF plan misses: " + f)
        self.assertIn("SETTINGS: remove 6 hook entries", ls)
        self.assertIn("CLAUDE.md: remove managed block", ls)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk, env=env)
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(os.path.join(self.ch, "commands", "close.md")))
        self.assertFalse(os.path.exists(os.path.join(self.ch, "hooks", "metrics-event.sh")))
        self.assertNotIn("SECOND BRAIN METHOD", read(os.path.join(self.ch, "CLAUDE.md")))
        self.assertNotIn("\r", read(os.path.join(self.ch, "settings.json")), "settings keep LF")

    def test_mixed_group(self):
        self.make_fx("t11")
        sp = os.path.join(self.ch, "settings.json")
        s = load(sp)
        s["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "/usr/local/bin/my-mixed-hook"})
        dump(sp, s)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertIn("SETTINGS: remove 6 hook entries", out.splitlines(), "mixed plan: " + out)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 0, out)
        s = load(sp)
        self.assertIn("/usr/local/bin/my-mixed-hook", [h["command"] for g in s["hooks"]["Stop"] for h in g["hooks"]])
        self.assertIsNone(SBM_RE.search(read(sp)))

    def test_non_object_entry(self):
        self.make_fx("t12")
        sp = os.path.join(self.ch, "settings.json")
        s = load(sp)
        s["hooks"]["Stop"] += ["weird", 42]
        dump(sp, s)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--plan")
        self.assertIn("SETTINGS: remove 6 hook entries", out.splitlines(), "non-object plan: " + out)
        rc, out = self.mig("--claude-home", self.ch, "--vault", self.v, "--apply", "--backup-dir", self.bk)
        self.assertEqual(rc, 0, out)
        stop = load(sp)["hooks"]["Stop"]
        self.assertIn("weird", stop)
        self.assertIn(42, stop)
        self.assertIsNone(SBM_RE.search(read(sp)))


if __name__ == "__main__":
    unittest.main()
