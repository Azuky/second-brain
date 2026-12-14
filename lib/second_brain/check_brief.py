"""SubagentStop hook: block a TASK BRIEF subagent's report that lacks verification evidence."""
import json
import os
import re

from second_brain import common

ROLE_USER = re.compile(r'"role"\s*:\s*"user"')
ROLE_ASSISTANT = re.compile(r'"role"\s*:\s*"assistant"')
TYPE_TEXT = re.compile(r'"type"\s*:\s*"text"')
TOOL_USE = re.compile(r'"type"\s*:\s*"tool_use"')
STR = r'"(?:\\.|[^"\\])*"'
CONTENT_STR = re.compile(r'"content"\s*:\s*(' + STR + ")")
TEXT_SPAN = re.compile(r'"text"\s*:\s*(' + STR + ")")
# Verification: `<command>` -> <literal result>, on one line (arrow "→" or "->")
VERIF = re.compile(r"Verification:[^\S\n]*`[^`\n]+`[^\S\n]*(?:→|->)[^\S\n]*\S")

BLOCK = ("Method brief rule: the subagent report must include a Verification line for each "
         "acceptance-criteria command, in EXACTLY this shape: `Verification: `<command>` -> "
         "<literal result>` (arrow may be \"->\" or \"→\"), plus a \"Criteria evidence\" section with "
         "one line per acceptance criterion. Run the brief's acceptance-criteria commands and re-emit "
         "the full report.")


def _unjson(literal):
    return json.loads(literal)


def _report(lines):
    """Text of the last assistant line carrying report text, or ''."""
    last = ""
    for ln in lines:
        if not ROLE_ASSISTANT.search(ln) or '"api-request-blob"' in ln:
            continue
        if TYPE_TEXT.search(ln):
            last = ln
        elif CONTENT_STR.search(ln) and not TOOL_USE.search(ln):
            last = ln
    if not last:
        return ""
    m = CONTENT_STR.search(last)
    if m:
        return _unjson(m.group(1))
    return "\n".join(t for t in (_unjson(s.group(1)) for s in TEXT_SPAN.finditer(last)) if t)


def main(argv):
    try:
        return _run()
    except Exception:
        return 0


def _run():
    data = common.read_hook_input()
    if not os.path.isfile(os.path.join(common.hook_cwd(data), "CLAUDE.local.md")):
        return 0
    if data.get("stop_hook_active") is True:
        return 0
    path = data.get("agent_transcript_path")
    if not isinstance(path, str) or not path or not os.path.isfile(path):
        return 0
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    first_user = next((ln for ln in lines if ROLE_USER.search(ln)), "")
    if "# TASK BRIEF" not in first_user:
        return 0
    report = _report(lines)
    if not report:
        return 0
    if VERIF.search(report) and "criteria evidence" in report.lower():
        return 0
    common.emit({"decision": "block", "reason": BLOCK})
    return 0
