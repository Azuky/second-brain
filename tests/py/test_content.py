"""Content checks for the second-brain plugin: skills, agents, method docs, vault skeleton, hook refs."""
import glob
import os
import re
import shutil
import subprocess
import unittest

from tests.py.helpers import REPO, SandboxTest

SKILLS = "start close learn kickoff gate new-project setup".split()
NOMODEL = "kickoff new-project setup".split()


def rd(rel):
    """File text, or "" when missing (like grep on a missing file)."""
    try:
        with open(os.path.join(REPO, rel), encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def grep_r(pattern, targets, flags=0):
    """Recursive grep: list of 'path:line: text' for lines matching the regex."""
    rx = re.compile(pattern, flags)
    hits = []
    for t in targets:
        full = os.path.join(REPO, t)
        if os.path.isfile(full):
            paths = [full]
        else:
            paths = [os.path.join(d, n) for d, ds, ns in os.walk(full)
                     if "__pycache__" not in d for n in ns]
        for p in sorted(paths):
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        if rx.search(line.rstrip("\n")):
                            hits.append("%s:%d:%s" % (p, i, line.rstrip("\n")))
            except OSError:
                pass
    return hits


def lines_of(text, pattern, flags=0):
    rx = re.compile(pattern, flags)
    return [l for l in text.split("\n") if rx.search(l)]


def frontmatter(text, strict_first=True):
    """Lines between the leading '---' and the next '---' ("" when the file does not open with ---)."""
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return []
    out = []
    for l in lines[1:]:
        if l == "---":
            break
        out.append(l)
    return out


def fm_value(fm, key):
    for l in fm:
        m = re.match(r"^%s: *(.*)$" % key, l)
        if m:
            return m.group(1)
    return ""


class TestLayout(unittest.TestCase):
    def test_dirs_exist(self):
        for d in "skills agents method vault-skeleton hooks".split():
            with self.subTest(name="dir %s exists" % d):
                self.assertTrue(os.path.isdir(os.path.join(REPO, d)))

    def test_no_placeholders(self):
        self.assertEqual(grep_r("@@", "skills agents method vault-skeleton hooks".split()), [])

    def test_templates_free_of_plugin_root(self):
        bad = [p for p in glob.glob(os.path.join(REPO, "method", "*.template.md"))
               if "CLAUDE_PLUGIN_ROOT" in rd(os.path.relpath(p, REPO))]
        self.assertEqual(bad, [])

    def test_no_bare_slash_commands(self):
        hits = grep_r(r"(^|[^:a-z-])/(start|close|learn|kickoff|gate|new-project)\b",
                      ["skills", "agents", "method"])
        self.assertEqual(hits, [])

    def test_no_sbm_install_paths(self):
        hits = grep_r(r"~/\.claude/(commands|agents|hooks)|\./sbm", ["skills", "agents", "method"])
        self.assertEqual(hits, [])


class TestSkills(unittest.TestCase):
    def test_frontmatter(self):
        for s in SKILLS:
            path = "skills/%s/SKILL.md" % s
            with self.subTest(name=s):
                self.assertTrue(os.path.isfile(os.path.join(REPO, path)), "%s missing" % path)
                fm = frontmatter(rd(path))
                self.assertEqual(fm_value(fm, "name"), s, "%s: name matches folder" % s)
                self.assertTrue(fm_value(fm, "description"), "%s: description set" % s)
                has = "disable-model-invocation: true" in fm
                self.assertEqual(has, s in NOMODEL, "%s: disable-model-invocation" % s)

    def test_no_unexpected_skills(self):
        for f in sorted(glob.glob(os.path.join(REPO, "skills", "*", "SKILL.md"))):
            s = os.path.basename(os.path.dirname(f))
            with self.subTest(name=s):
                self.assertIn(s, SKILLS, "unexpected skill %s" % s)


class TestAgents(unittest.TestCase):
    def test_agents_named(self):
        for a in "implementer tester task-lead reviewer-code reviewer-security reviewer-ui reviewer-ux".split():
            with self.subTest(name="agent %s" % a):
                f = "agents/%s.md" % a
                self.assertTrue(os.path.isfile(os.path.join(REPO, f)))
                self.assertIn("name: %s" % a, rd(f).split("\n"))

    def test_subagent_type_prefixed(self):
        hits = [h for h in grep_r("subagent_type", ["skills", "agents", "method"])
                if re.search("implementer|tester|reviewer-", h) and "second-brain:" not in h]
        self.assertEqual(hits, [])

    def test_gate_reviewers(self):
        for a, m in [("reviewer-code", "sonnet"), ("reviewer-security", "opus"),
                     ("reviewer-ui", "sonnet"), ("reviewer-ux", "sonnet")]:
            f = "agents/%s.md" % a
            text = rd(f)
            fm = frontmatter(text)
            with self.subTest(name=a):
                for k in ("description", "tools", "model"):
                    self.assertTrue(any(l.startswith(k + ": ") for l in fm), "%s: %s missing" % (a, k))
                self.assertIn("model: %s" % m, fm, "%s: model not %s" % (a, m))
                tools = [l for l in fm if l.startswith("tools:")]
                self.assertFalse(any(re.search(r"(^|[ ,:])(Edit|Write|NotebookEdit)([ ,]|$)", l) for l in tools),
                                 "%s: has write tools" % a)
                for s in ("VERDICT: PASS", "COVERAGE:", "# REVIEW BRIEF"):
                    self.assertIn(s, text, "%s: missing '%s'" % (a, s))

    def test_reviewer_security_own_steps(self):
        text = rd("agents/reviewer-security.md")
        self.assertIn("tools: Read, Grep, Glob, Bash, Agent", frontmatter(text))
        for s in ("/security-review", "git diff origin/HEAD"):
            self.assertNotIn(s, text)
        for s in ("general-purpose", "sonnet", "(unfiltered)", "retried once", "at most 10",
                  "Previous findings", "COVERAGE: code + filter"):
            self.assertIn(s, text)
        self.assertRegex(text, r"confidence.*\b8\b")

    def test_reviewers_never_run_tests_and_check_platform_text(self):
        for a in ("reviewer-code", "reviewer-security"):
            with self.subTest(name=a):
                self.assertIn("Never run the repo's test or lint commands", rd("agents/%s.md" % a))
        text = rd("agents/reviewer-code.md")
        for s in ("line endings", "byte-order marks", "encodings"):
            self.assertIn(s, text)

    def test_ui_ux_reviewers(self):
        for a, s in [("reviewer-ui", "no visible change"), ("reviewer-ux", "no user-facing change")]:
            text = rd("agents/%s.md" % a).lower()
            for t in ("code only", "new_page", s):
                with self.subTest(name="%s: %s" % (a, t)):
                    self.assertIn(t.lower(), text)

    def test_untracked_and_pageid(self):
        for a in "reviewer-code reviewer-security reviewer-ui reviewer-ux".split():
            with self.subTest(name="%s: reads untracked files" % a):
                self.assertIn("Untracked:", rd("agents/%s.md" % a))
        for a in ("reviewer-ui", "reviewer-ux"):
            with self.subTest(name="%s: targets its own pageId" % a):
                self.assertIn("pageId", rd("agents/%s.md" % a))

    def test_reviewer_code_own_steps(self):
        text = rd("agents/reviewer-code.md")
        self.assertIn("tools: Read, Grep, Glob, Bash", frontmatter(text))
        for s in ("/code-review", "git diff origin/HEAD"):
            self.assertNotIn(s, text)
        for s in ("`quick`", "`standard`", "`deep`", "Depth:", "From `standard` up", "second look", "important",
                  "pre_existing", "nit", "Previous findings", "COVERAGE: code — <depth>, <model>",
                  "everything `Task:`", "every file type and the deleted lines included", "open every changed"):
            self.assertIn(s, text)
        for s in ("Effort:", "`xhigh`", "From `medium` up"):
            self.assertNotIn(s, text)

    def test_workers_current_standards(self):
        both = ("## Safe commands", "Code graph (Graphify)", "`.env.example`", "make clean",
                "Never weaken, skip or special-case", "the brief deliberately changes")
        only = {"implementer": ("in full", "callers", "Smallest change", "Reuse the repo's",
                                "keeps its error handling"),
                "tester": ("fails for the expected reason", "relevant to the task")}
        for a in ("implementer", "tester"):
            text = rd("agents/%s.md" % a)
            for s in both + only[a]:
                with self.subTest(name="%s: '%s'" % (a, s)):
                    self.assertIn(s, text)

    def test_task_lead(self):
        text = rd("agents/task-lead.md")
        fm = frontmatter(text)
        for s in ("model: opus", "effort: medium", "tools: Read, Edit, Write, Bash, Glob, Grep, Skill, Agent"):
            self.assertIn(s, fm)
        for s in ("# LEAD BRIEF", "# TASK BRIEF", "task mode", "second-brain:implementer", "second-brain:tester",
                  "DONE <commit>", "BLOCKED —", "FAILED —", "wip/<plan>-task-<n>", "Never push", "by explicit",
                  "`.env.example`", "make clean", "Off limits", "no runtime surface", "git stash push",
                  "DONE none —", "device check skipped", "never `0 defects`"):
            with self.subTest(name="task-lead: '%s'" % s):
                self.assertIn(s, text)

    def test_multi_agent_no_copy(self):
        text = rd("method/MULTI-AGENT.md")
        self.assertNotIn("## Definition example", text)
        self.assertIn("agents/implementer.md", text)


class TestGate(unittest.TestCase):
    def setUp(self):
        self.g = rd("skills/gate/SKILL.md")

    def test_gate_content(self):
        for s in ["second-brain:reviewer-code", "second-brain:reviewer-security", "second-brain:reviewer-ui",
                  "second-brain:reviewer-ux", "# REVIEW BRIEF", "Visible", "did not complete", "CLAUDE.local.md",
                  "gate with screens", "GATE: READY", "review-checklist.md"]:
            with self.subTest(name="gate: has '%s'" % s):
                self.assertIn(s, self.g)

    def test_gate_untracked_in_brief(self):
        self.assertTrue("git ls-files --others --exclude-standard" in self.g and "Untracked:" in self.g)

    def test_gate_screens_sequential(self):
        self.assertIn("one after the other", self.g.lower())

    def test_gate_code_review_flags(self):
        flags = ("[--code-review-model sonnet|opus] [--code-review-depth quick|standard|deep] "
                 "[--code-review-effort low|medium|high|xhigh]")
        self.assertIn("argument-hint: " + flags, frontmatter(self.g))
        for s in ("usage: /second-brain:gate " + flags, "Depth: <quick|standard|deep>", "`model`", "`effort`",
                  "no value", "given twice", "`max`", "lines a person wrote", "`xhigh` only when `--code-review-effort xhigh`",
                  "Sensitive doesn't change this row",
                  "**sonnet** only at `low` effort", "the fix diff only", "hold for the whole run", "git stash create",
                  "Code reviewer: <model>, <depth>, <effort>", "(unfiltered)", "picked",
                  "`pre_existing` and `nit` findings go to the verdict notes", "Plain words"):
            self.assertIn(s, self.g)
        for s in ("Effort: <", "~12", "**opus** from `medium` up", "| Sensitive | `deep`", "on a Sensitive diff"):
            self.assertNotIn(s, self.g)
        for s in ("built-in command failed", "built-in commands review"):
            self.assertNotIn(s, self.g)

    def test_gate_modes(self):
        for s in ("task mode", "phase mode since <base>", "Plans run one task mode gate per task",
                  "**No code reviewer**", "always, except in task mode",
                  "`git diff <base> HEAD`", "changed or untracked before the run",
                  "login, session or payments", "once, on the whole phase", "a Sensitive fix",
                  "Sensitive or touches\n  payments"):
            self.assertIn(s, self.g)
        self.assertNotIn("each task already", self.g)
        self.assertNotIn("never per subagent", self.g)

    def test_gate_security_via_reviewer(self):
        self.assertIsNone(re.search("Sensitive.*additionally", self.g), "parent still runs /security-review")


class TestMethodDocs(unittest.TestCase):
    def test_task_lead_docs(self):
        rules = rd("method/rules.md")
        self.assertIn("second-brain:task-lead", rules)
        self.assertLessEqual(len(rules.encode("utf-8")), 5000)
        self.assertIn("close once, at the end", rules)
        self.assertIn("or stopping (plans: once, at the end)", rules)
        self.assertIn("phase mode since <base>", rules)
        self.assertIn("No superpowers reviewers", rules)
        self.assertIn("run through task leads", rd("skills/close/SKILL.md"))
        self.assertNotIn("Wait for my confirmation", rd("skills/start/SKILL.md"))
        self.assertNotIn("waits for confirmation", rd("method/README.md"))
        self.assertIn("main reads no code", rules)
        self.assertIn("are their own plan tasks", rules)
        self.assertIn("Device checks", rd("skills/kickoff/SKILL.md"))
        self.assertIn("task-lead", rd("method/MODEL-ROUTING.md"))
        self.assertIn("Device check", rd("method/MODEL-ROUTING.md"))
        for s in ("# LEAD BRIEF", "one at a time", "phase mode", "claude -p", "Second miss",
                  "write its base commit in CONTEXT.md", "reviewed once per plan",
                  "commits each task after its READY", "login, session or payments",
                  "model: sonnet", "DONE none —", "opens no source files", "device check skipped", "until the phase mode gate"):
            self.assertIn(s, rd("method/MULTI-AGENT.md"))
        self.assertNotIn("security when Sensitive", rd("method/MULTI-AGENT.md"))

    def test_docs_no_builtin_in_gate(self):
        self.assertNotIn("run the native `/code-review`", rd("method/MULTI-AGENT.md"))
        self.assertNotIn("run by `second-brain:reviewer-", rd("method/SKILLS-REGISTRY.md"))

    def test_method_docs_nonempty(self):
        names = ("BRAIN CLAUDE-LOCAL.template CONTEXT.template GRAPHIFY METRICS MODEL-ROUTING MULTI-AGENT "
                 "PROJECT-BRIEF.template README REVIEW-CHECKLIST.template SKILLS-REGISTRY TASK-BRIEF.template").split()
        for m in names:
            with self.subTest(name="method/%s.md" % m):
                self.assertTrue(rd("method/%s.md" % m))
        with self.subTest(name="method/rules.md"):
            self.assertTrue(rd("method/rules.md"))

    def test_skeleton_home(self):
        self.assertTrue(rd("vault-skeleton/home.md"))

    def test_close_telemetry_always_runs(self):
        t = rd("skills/close/SKILL.md")
        self.assertIn("CLAUDE_PLUGIN_ROOT}/method/scripts/collect-metrics.sh", t)
        self.assertNotIn("jq", t)


class TestHookRefs(unittest.TestCase):
    def test_hooks_json_scripts_exist_and_executable(self):
        refs = sorted(set(re.findall(r'run-hook\.cmd\\" ([a-z-]*)', rd("hooks/hooks.json"))))
        self.assertTrue(refs, "hooks.json: no script references found")
        for r in refs:
            with self.subTest(name="hook script %s" % r):
                p = os.path.join(REPO, "hooks", r)
                self.assertTrue(os.path.isfile(p) and os.access(p, os.X_OK))


class TestPlanFlow(unittest.TestCase):
    def setUp(self):
        self.rules = rd("method/rules.md")

    def test_no_plan_mode(self):
        hits = grep_r(r"plan mode|plan-mode",
                      ["method/rules.md", "skills", "method/PROJECT-BRIEF.template.md", "method/MULTI-AGENT.md"], re.I)
        self.assertEqual(hits, [])
        self.assertIsNone(re.search(r"Enter \**plan mode", rd("method/README.md"), re.I),
                          "README tells to enter plan mode")

    def test_rules_keys(self):
        for k in ["superpowers:brainstorming", "superpowers:writing-plans", "specs/<YYYY-MM-DD>", "docs/superpowers/",
                  "quick → `haiku`", "medium → `sonnet`", "very thorough → `opus`", "EnterPlanMode",
                  "standing instruction", "open-ended", "separate brief"]:
            with self.subTest(name="rules.md has %s" % k):
                self.assertIn(k, self.rules)

    def test_override_covers_implementer(self):
        lines = self.rules.split("\n")
        ok = any("second-brain:implementer" in "\n".join(lines[i:i + 5])
                 for i, l in enumerate(lines) if "standing instruction" in l)
        self.assertTrue(ok, "override covers Explore only")

    def test_known_file_lookup(self):
        self.assertIn("a known file or symbol stays inline", self.rules)

    def test_specs_and_writing_plans(self):
        self.assertIn("superpowers:writing-plans", rd("skills/kickoff/SKILL.md"))
        self.assertIn("specs/", rd("skills/new-project/SKILL.md"))
        self.assertIn("specs/", rd("method/BRAIN.md"))


class TestAutonomy(unittest.TestCase):
    def test_no_approval_gates(self):
        hits = grep_r(r"leav(e|es|ing) (the|a) commit message|without (my |your )?(explicit )?(approval|confirmation)"
                      r"|requires? (my )?(explicit )?approval|always with approval|with my OK|git only with your OK",
                      ["method", "skills", "agents", "hooks", "README.md"], re.I)
        self.assertEqual(hits, [])

    def test_rules_phrases(self):
        rules = rd("method/rules.md")
        for s in ("Act, then report", "Still ask first", "delivery: ask", "force-push", "merging a PR/MR"):
            with self.subTest(name="rules: %s" % s):
                self.assertIn(s, rules)

    def test_hub_template_delivery(self):
        self.assertIn("delivery: ask", rd("method/BRAIN.md"))

    def test_deny_list(self):
        files = ["skills/new-project/SKILL.md", "method/README.md"]
        for f in files:
            t = rd(f)
            with self.subTest(name=f):
                self.assertIsNone(re.search(r'`ask`:|"ask": \[', t), "%s still writes an ask list" % f)
                self.assertTrue("Read(//**/*.pem)" in t and "Read(**/" not in t, "%s: deny list not the new // set" % f)
                n = len(lines_of(t, r"(Read|Edit)\(//\*\*/"))
                self.assertEqual(n, 24, "%s: %d deny lines (want 24)" % (f, n))
        self.assertTrue(any("Edit(//**/secrets.*/**)" in rd(f) for f in files), "deny list lacks Edit secrets entry")


class TestManifestValidate(SandboxTest):
    def test_strict_validate(self):
        if not shutil.which("claude"):
            self.skipTest("claude not found; strict validation not run")
        exp = os.path.join(self.box, "export")
        os.makedirs(exp)
        paths = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                               cwd=REPO, capture_output=True).stdout.decode("utf-8", "replace").split("\n")
        for p in paths:
            if not p or p == "CLAUDE.local.md" or p.startswith(".idea/"):
                continue
            src = os.path.join(REPO, p)
            if not os.path.exists(src):
                continue
            os.makedirs(os.path.join(exp, os.path.dirname(p)), exist_ok=True)
            shutil.copy2(src, os.path.join(exp, p))
        cp = subprocess.run(["claude", "plugin", "validate", "--strict", "."], cwd=exp,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = cp.stdout.decode("utf-8", "replace")
        # ICON_MISSING is tolerated on purpose: the user decided (2026-10-25) to ship
        # the plugin without an icon for now. This is not a temporary gap.
        rest = [l for l in out.split("\n")
                if re.search(r"warn|error|✘|✗|fail", l, re.I) and "ICON_MISSING" not in l
                and not re.search(r"Validating|passed with|0 error", l, re.I)]
        self.assertTrue(cp.returncode == 0 or ("ICON_MISSING" in out and not rest), "strict validate: %s" % out)


if __name__ == "__main__":
    unittest.main()
