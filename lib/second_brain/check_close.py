"""Stop / PreCompact hook: verify the vault's CONTEXT.md was updated during the session."""
import os

from second_brain import common


def _newer(a, b):
    return os.stat(a).st_mtime_ns > os.stat(b).st_mtime_ns


def main(argv):
    try:
        return _run(argv[0] if argv else "stop")
    except Exception:
        return 0


def _run(event):
    data = common.read_hook_input()
    cwd = common.hook_cwd(data)
    if not os.path.isfile(os.path.join(cwd, "CLAUDE.local.md")):
        return 0
    # Avoid a loop: if Stop already blocked once, don't block again.
    if event == "stop" and data.get("stop_hook_active") is True:
        return 0
    context = common.project_context_path(cwd)
    if not context:
        return 0

    marker = reminded = ""
    plugin_data = os.environ.get("CLAUDE_PLUGIN_DATA")
    sid = common.session_id(data)
    if plugin_data and sid:
        marker = os.path.join(plugin_data, "sessions", sid + ".start")
        reminded = os.path.join(plugin_data, "sessions", sid + ".reminded")
    if marker and os.path.isfile(marker):
        if _newer(context, marker):
            return 0
    elif common.modified_within_min(context, 30):
        return 0

    home = os.environ.get("HOME", "")
    rel = "~" + context[len(home):] if home and context.startswith(home + "/") else context

    if event == "stop":
        if reminded:
            if os.path.exists(reminded):
                return 0
            try:
                os.makedirs(os.path.dirname(reminded), exist_ok=True)
                open(reminded, "w").close()
            except OSError:
                pass
        common.emit({"decision": "block", "reason": (
            "Method close rule: the vault's CONTEXT.md (%s) was not updated in this session. "
            "If there was project work, run the /second-brain:close routine now: verification, "
            "CONTEXT.md, brain, then commit and push if green. If the session was read-only and "
            "there is nothing to close, say so explicitly and stop." % rel)})
    else:
        common.emit({
            "systemMessage": "⚠️ Compacting with CONTEXT.md not updated (%s) — run /second-brain:close "
                             "to persist the state before detail is lost." % rel,
            "hookSpecificOutput": {"hookEventName": "PreCompact", "additionalContext": (
                "The conversation is about to be compacted and the vault's CONTEXT.md (%s) was not "
                "updated in this session. Before continuing, persist the state per /second-brain:close: "
                "tasks, decisions, exact starting point for the next session." % rel)}})
    return 0
