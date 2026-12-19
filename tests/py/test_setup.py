"""Port of tests/test-setup.sh: behavioral tests for scripts/setup (vault scaffold / adopt)."""
import hashlib
import os
import shutil
import stat
import subprocess
import sys
import unittest

from tests.py.helpers import FIXTURES, REPO, SandboxTest, clean_env, run, write

SETUP = os.path.join(REPO, "scripts", "setup")
MATERIALIZE = os.path.join(FIXTURES, "sbm-install", "materialize")
PYLINE = ("second-brain needs Python 3.9+ (macOS: xcode-select --install or brew install python; "
          "Windows: winget install Python.Python.3.13)")


def tree_sum(d):
    """path -> sha256 of every file (skipping .git), sorted."""
    out = []
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x != ".git"]
        for f in files:
            p = os.path.join(root, f)
            with open(p, "rb") as fh:
                out.append((os.path.relpath(p, d), hashlib.sha256(fh.read()).hexdigest()))
    return sorted(out)


def sums(base, *rels):
    out = []
    for r in rels:
        with open(os.path.join(base, r), "rb") as fh:
            out.append(hashlib.sha256(fh.read()).hexdigest())
    return out


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


class SetupTest(SandboxTest):
    def setUp(self):
        super().setUp()
        self.ch = os.path.join(self.box, "claude-home")  # empty fixture claude home
        os.makedirs(self.ch)

    def setup(self, *args, cwd=None, **env):
        r = run([SETUP, "--plugin-root", REPO] + list(args), env=clean_env(HOME=self.home, **env), cwd=cwd)
        return r.rc, r.both

    def p(self, *a):
        return os.path.join(self.box, *a)

    def test_scaffold_and_rerun(self):
        v = self.p("v1")
        rc, out = self.setup("--vault", v, "--claude-home", self.ch)
        self.assertEqual((rc, out), (0, "created"), "missing vault -> created (exit 0)")
        self.assertTrue(os.path.isdir(os.path.join(v, ".git")), "git init done")
        for d in "projects learning/til learning/concept patterns briefs 00-index".split():
            self.assertTrue(os.path.isdir(os.path.join(v, d)), "dir %s missing" % d)
        self.assertIn(".obsidian/cache", read(os.path.join(v, ".gitignore")).splitlines(), ".gitignore written")
        home_md = read(os.path.join(v, "00-index", "home.md"))
        self.assertEqual(home_md.splitlines()[0], "---")
        self.assertIn("\ntype: moc", "\n" + home_md)
        self.assertIn("\n# Home", "\n" + home_md)
        # 2. second run -> already set up
        before = tree_sum(v)
        rc, out = self.setup("--vault", v, "--claude-home", self.ch)
        self.assertEqual((rc, out), (0, "already set up"), "second run -> already set up")
        self.assertEqual(before, tree_sum(v), "second run changes nothing")

    def test_dotfiles_only_dir(self):
        v = self.p("v2")
        write(os.path.join(v, ".DS_Store"))
        self.assertEqual(self.setup("--vault", v, "--claude-home", self.ch), (0, "created"))

    def test_adopt(self):
        v = self.p("v3")
        write(os.path.join(v, "projects", "x", "CONTEXT.md"), "keep me\n")
        write(os.path.join(v, ".gitignore"), "mine\n")
        files = ("projects/x/CONTEXT.md", ".gitignore")
        before = sums(v, *files)
        self.assertEqual(self.setup("--vault", v, "--claude-home", self.ch), (0, "adopted"))
        self.assertEqual(before, sums(v, *files), "existing files byte-identical")
        self.assertTrue(os.path.isfile(os.path.join(v, "00-index", "home.md")) and os.path.isdir(os.path.join(v, ".git")),
                        "adopt filled missing skeleton")

    def test_foreign_and_confirm(self):
        v = self.p("v4")
        write(os.path.join(v, "notes.md"), "note\n")
        rc, out = self.setup("--vault", v, "--claude-home", self.ch)
        self.assertEqual(rc, 3, "foreign dir -> exit 3")
        self.assertEqual(os.listdir(v), ["notes.md"], "foreign: nothing written")
        self.assertTrue(any(w in out for w in ("notes", "foreign", "--confirm-foreign")), out)
        before = sums(v, "notes.md")
        rc, out = self.setup("--vault", v, "--claude-home", self.ch, "--confirm-foreign")
        self.assertEqual((rc, out), (0, "created"), "--confirm-foreign -> created")
        self.assertEqual(before, sums(v, "notes.md"))
        self.assertTrue(os.path.isdir(os.path.join(v, "projects")), "created alongside existing files")

    def test_path_with_spaces(self):
        v = self.p("my brain", "vault dir")
        self.assertEqual(self.setup("--vault", v, "--claude-home", self.ch), (0, "created"))
        self.assertTrue(os.path.isfile(os.path.join(v, "00-index", "home.md")))

    def test_sbm_install_marker(self):
        ch2 = self.p("ch-sbm")
        write(os.path.join(ch2, ".second-brain", "config.json"))
        v = self.p("v5")
        self.assertEqual(self.setup("--vault", v, "--claude-home", ch2), (4, "migrate"))
        self.assertFalse(os.path.exists(v), "nothing written")
        ch2l = self.p("ch-sbm-legacy")
        write(os.path.join(ch2l, ".second-brain", "config"))
        self.assertEqual(self.setup("--vault", self.p("v5l"), "--claude-home", ch2l), (4, "migrate"))
        self.assertFalse(os.path.exists(self.p("v5l")))
        # frozen real sbm install materialized in the sandbox -> exit 4
        ch2r = self.p("ch-sbm-real")
        r = run([MATERIALIZE, ch2r, self.p("v5r")], env=dict(os.environ, HOME=self.home))
        self.assertEqual(r.rc, 0, "materialize sbm fixture failed: " + r.both[-300:])
        self.assertEqual(self.setup("--vault", self.p("v5r"), "--claude-home", ch2r), (4, "migrate"),
                         "real sbm install -> exit 4")

    def test_hand_copied_rules_note(self):
        ch3 = self.p("ch-rules")
        write(os.path.join(ch3, "CLAUDE.md"), "# mine\n## Always-active rules\n- x\n")
        before = sums(ch3, "CLAUDE.md")
        rc, out = self.setup("--vault", self.p("v6"), "--claude-home", ch3)
        self.assertIn("note: your CLAUDE.md has its own copy of the method rules; delete it so they don't load twice.", out)
        self.assertEqual(before, sums(ch3, "CLAUDE.md"), "CLAUDE.md unchanged")

    def test_separator_is_not_a_line_start(self):
        ch5 = self.p("ch-sep")
        write(os.path.join(ch5, "CLAUDE.md"), "intro\u2028## Always-active rules\n")
        rc, out = self.setup("--vault", self.p("v8"), "--claude-home", ch5)
        self.assertNotIn("note:", out, "U+2028 made a heading line start")

    def test_heading_inside_markers(self):
        ch4 = self.p("ch-inside")
        write(os.path.join(ch4, "CLAUDE.md"),
              "<!-- BEGIN SECOND BRAIN METHOD -->\n## Always-active rules\n<!-- END SECOND BRAIN METHOD -->\n")
        rc, out = self.setup("--vault", self.p("v7"), "--claude-home", ch4)
        self.assertNotIn("note:", out, "note printed for managed block")

    def test_usage_errors(self):
        r = run([SETUP, "--plugin-root", REPO], env=clean_env(HOME=self.home))
        self.assertEqual(r.rc, 2, "missing --vault -> exit 2")
        rc, _ = self.setup("--vault", self.p("v8"), "--bogus")
        self.assertEqual(rc, 2, "unknown flag -> exit 2")
        self.assertFalse(os.path.exists(self.p("v8")))

    def test_unwritable_parent(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("running as root ignores permissions")
        if sys.platform.startswith(("win", "cygwin", "msys")):
            self.skipTest("chmod a-w does not make an NTFS directory read-only")
        ro = self.p("readonly")
        os.makedirs(ro)
        os.chmod(ro, 0o555)
        self.addCleanup(os.chmod, ro, 0o755)
        rc, out = self.setup("--vault", os.path.join(ro, "vault"), "--claude-home", self.ch)
        for w in ("created", "adopted", "already set up"):
            self.assertNotIn(w, out, "unwritable: printed success word")
        self.assertNotEqual(rc, 0, "unwritable: exit non-zero")
        self.assertIn(os.path.join(ro, "vault"), out, "unwritable: error names the path")

    def test_vault_not_configured(self):
        nocfg = self.p("nocfg")
        os.makedirs(nocfg)
        rc, out = self.setup("--vault", "", "--claude-home", self.ch)
        self.assertEqual(rc, 8, "empty --vault -> exit 8")
        self.assertRegex(out, r"/config.*edit and save")
        # Git Bash started from a native process brace-expands its arguments ({x} -> x) unless noglob
        rc, out = self.setup("--vault", "${user_config.vault}", "--claude-home", self.ch, cwd=self.box,
                             MSYS="noglob" if os.name == "nt" else None)
        self.assertEqual(rc, 8, "literal placeholder --vault -> exit 8")
        self.assertIn("/config", out)
        self.assertEqual(os.listdir(nocfg), [], "exit 8: nothing created")
        self.assertFalse(os.path.exists(os.path.join(self.box, "${user_config.vault}")))
        rc, _ = self.setup("--claude-home", self.ch)
        self.assertEqual(rc, 2, "missing --vault flag -> still exit 2")
        rc, _ = self.setup("--bogus", "--vault", self.p("x"), "--claude-home", self.ch)
        self.assertEqual(rc, 2, "unknown flag -> still exit 2")

    def test_tilde_user_refused(self):
        tilde = self.p("tilde")
        os.makedirs(tilde)
        rc, out = self.setup("--vault", "~bob/brain", "--claude-home", self.ch, cwd=tilde)
        self.assertEqual(rc, 2, "~user vault -> exit 2")
        self.assertIn("unsupported vault path", out)
        self.assertEqual(os.listdir(tilde), [], "~user: nothing created")
        self.assertFalse(os.path.exists(os.path.join(self.home, "..", "~bob")))

    def test_no_python(self):
        nopy = self.p("nopy")
        os.makedirs(os.path.join(nopy, "scripts"))
        shutil.copy(SETUP, os.path.join(nopy, "scripts", "setup"))
        write(os.path.join(nopy, "hooks", "find-python"), 'SB_PY=""\nreturn 1\n')
        r = run([os.path.join(nopy, "scripts", "setup"), "--plugin-root", REPO, "--vault", self.p("vnopy"),
                 "--claude-home", self.ch], env=clean_env(PATH="/nonexistent", HOME=self.home))
        self.assertEqual(r.rc, 9, "no Python -> exit 9")
        self.assertFalse(os.path.exists(self.p("vnopy")), "nothing written")
        self.assertEqual(r.both, PYLINE, "no Python: install line")


if __name__ == "__main__":
    unittest.main()
