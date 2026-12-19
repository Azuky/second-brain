"""Port of tests/test-check-brief.sh: hooks/check-brief (SubagentStop)."""
import json
import os
import re
import time
import unittest

from tests.py.helpers import FIXTURES, REPO, SandboxTest, clean_env, run, write

HOOK = os.path.join(REPO, "hooks", "check-brief")
FX = os.path.join(FIXTURES, "transcripts")
BLOCK = '"decision":"block"'


def sub1(text, old, new):
    """Like `sed 's/old/new/'`: first occurrence on each line."""
    return "\n".join(l.replace(old, new, 1) for l in text.split("\n"))


def fx(name):
    with open(os.path.join(FX, name), encoding="utf-8", newline="") as f:
        return f.read()


class CheckBriefTest(SandboxTest):
    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.box, "repo")
        self.bare = os.path.join(self.box, "bare")
        os.makedirs(self.bare)
        write(os.path.join(self.repo, "CLAUDE.local.md"), "see ~/vault/projects/p/CONTEXT.md\n")

    def hook(self, stdin, cwd=None):
        return run([HOOK], stdin=stdin, cwd=cwd, env=clean_env(HOME=self.home))

    def in_for(self, path, extra=""):
        base = json.dumps({"session_id": "s1", "cwd": self.repo, "agent_transcript_path": path})
        return base[:-1] + extra + "}"

    def tmp(self, name, text):
        return write(os.path.join(self.box, name), text)

    def judge(self, path, extra=""):
        return self.hook(self.in_for(path, extra))

    def test_executable(self):
        self.assertTrue(os.access(HOOK, os.X_OK), "hook is executable")

    def test_ok(self):
        r = self.judge(os.path.join(FX, "brief-ok.jsonl"))
        self.assertEqual(r.rc, 0, "ok: exit 0")
        self.assertEqual(r.text, "", "ok: no output")

    def test_missing_evidence(self):
        r = self.judge(os.path.join(FX, "brief-missing-evidence.jsonl"))
        self.assertEqual(r.rc, 0, "missing evidence: exit 0")
        self.assertIn(BLOCK, r.text, "missing evidence: block")
        self.assertIn("Method brief rule: the subagent report must include a Verification line", r.text,
                      "missing evidence: reason text")
        self.assertIn('Verification: `<command>` -> <literal result>', r.text,
                      "missing evidence: escaped backticks kept")
        self.assertIn("re-emit the full report.", r.text, "missing evidence: reask text")
        self.assertNotIn("/close", r.text, "no sbm command names")
        self.assertNotIn("/start", r.text, "no sbm command names")
        j = json.loads(r.text)
        self.assertEqual(j["decision"], "block", "missing evidence: json parses")
        self.assertIn("Criteria evidence", j["reason"], "missing evidence: json reason")

    def test_unicode_line_separator_in_report(self):
        # JSON allows a raw U+2028 inside a string; it must not split the transcript line.
        text = fx("brief-missing-evidence.jsonl")
        lines = text.split("\n")
        i = max(n for n, l in enumerate(lines) if '"type":"text"' in l and "api-request-blob" not in l)
        lines[i] = re.sub(r'("text"\s*:\s*")', "\\1x\u2028y ", lines[i], count=1)
        self.assertIn("\u2028", lines[i], "separator inserted")
        r = self.judge(self.tmp("sep.jsonl", "\n".join(lines)))
        self.assertIn(BLOCK, r.text, "report with U+2028 still judged")

    def test_no_brief(self):
        r = self.judge(os.path.join(FX, "no-brief.jsonl"))
        self.assertEqual(r.text, "", "no brief: no output")

    def test_last_is_tool_use(self):
        r = self.judge(os.path.join(FX, "brief-last-is-tool-use.jsonl"))
        self.assertEqual(r.text, "", "last is tool_use: judged on text line")

    def test_content_string(self):
        r = self.judge(os.path.join(FX, "brief-content-string.jsonl"))
        self.assertEqual(r.text, "", "content string: handled")
        p = self.tmp("str-bad.jsonl", sub1(fx("brief-content-string.jsonl"), "Criteria evidence", "Notes"))
        self.assertIn(BLOCK, self.judge(p).text, "content string missing evidence: block")

    def test_ascii_arrow_and_spaced_colons(self):
        p = self.tmp("ascii.jsonl", sub1(fx("brief-ok.jsonl"), "\\u2192", "->"))
        self.assertEqual(self.judge(p).text, "", "ascii arrow: ok")

        def spaced(s):
            for k in ("role", "type", "text"):
                s = s.replace('"%s":"' % k, '"%s": "' % k)
            return s
        p = self.tmp("spaced.jsonl", spaced(fx("brief-ok.jsonl")))
        self.assertEqual(self.judge(p).text, "", "spaced colons: ok")
        p = self.tmp("spaced-bad.jsonl", spaced(fx("brief-missing-evidence.jsonl")))
        self.assertIn(BLOCK, self.judge(p).text, "spaced colons: block")

    def test_arrow_without_result(self):
        p = self.tmp("noresult.jsonl", sub1(fx("brief-ok.jsonl"), " 3 passed, 0 failed", ""))
        self.assertIn(BLOCK, self.judge(p).text, "arrow without result: block")

    def test_stop_hook_active(self):
        r = self.judge(os.path.join(FX, "brief-missing-evidence.jsonl"), ',"stop_hook_active":true')
        self.assertEqual(r.text, "", "stop_hook_active: no output")

    def test_no_transcript_path(self):
        r = self.hook(json.dumps({"cwd": self.repo}))
        self.assertEqual(r.rc, 0, "no transcript path: exit 0")
        self.assertEqual(r.text, "", "no transcript path: no output")

    def test_missing_file(self):
        r = self.judge(os.path.join(self.box, "nope.jsonl"))
        self.assertEqual(r.rc, 0, "missing file: exit 0")
        self.assertEqual(r.text, "", "missing file: no output")

    def test_no_claude_local(self):
        r = self.hook(json.dumps({"cwd": self.bare,
                                  "agent_transcript_path": os.path.join(FX, "brief-missing-evidence.jsonl")}))
        self.assertEqual(r.text, "", "no CLAUDE.local.md: no output")

    def test_garbage(self):
        r = self.hook("not json {{{", cwd=self.bare)
        self.assertEqual(r.rc, 0, "garbage: exit 0")
        self.assertEqual(r.text, "", "garbage: no output")
        r = self.hook(b"\xff\xfe garbage", cwd=self.repo)
        self.assertEqual(r.rc, 0, "garbage in method repo: exit 0")
        self.assertEqual(r.text, "", "garbage in method repo: no output")
        self.assertEqual(self.hook("").rc, 0, "empty stdin: exit 0")

    def test_large_transcript(self):
        lines = fx("brief-ok.jsonl").split("\n")
        big = "\n".join([lines[0]] + (lines[1:3] * 2250) + [lines[4]]) + "\n"
        p = self.tmp("big.jsonl", big)
        t0 = time.time()
        r = self.judge(p)
        dt = time.time() - t0
        self.assertEqual(r.text, "", "large transcript: ok, no output")
        self.assertLessEqual(dt, 5, "large transcript: under 5s")

    def test_crlf(self):
        def crlf(name):
            return re.sub(r"\n", "\r\n", fx(name))
        p = self.tmp("crlf.jsonl", crlf("brief-missing-evidence.jsonl"))
        self.assertIn(BLOCK, self.judge(p).text, "CRLF transcript: block")
        p = self.tmp("crlf.jsonl", crlf("brief-ok.jsonl"))
        self.assertEqual(self.judge(p).text, "", "CRLF transcript: ok, no output")

    @unittest.skipUnless(os.path.exists("/bin/bash"), "no /bin/bash")
    def test_bin_bash(self):
        env = clean_env(HOME=self.home)  # helpers.BASH is /bin/bash here
        r = run([HOOK],
                stdin=self.in_for(os.path.join(FX, "brief-missing-evidence.jsonl")), env=env)
        self.assertIn(BLOCK, r.text, "/bin/bash: block")
        r = run([HOOK], stdin=self.in_for(os.path.join(FX, "brief-ok.jsonl")), env=env)
        self.assertEqual(r.text, "", "/bin/bash: ok")


if __name__ == "__main__":
    unittest.main()
