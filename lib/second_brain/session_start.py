"""SessionStart hook: inject the method rules plus a Paths block, and touch a per-session marker."""
import os
import time

from second_brain import common

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SEVEN_DAYS = 8 * 86400  # find -mtime +7: more than 7 whole days old


def _read_rules(root):
    try:
        with open(os.path.join(root, "method", "rules.md"), encoding="utf-8", errors="replace") as f:
            return f.read().rstrip("\n")
    except OSError:
        return ""


def _touch_marker(data):
    plugin_data = os.environ.get("CLAUDE_PLUGIN_DATA")
    sid = common.session_id(data)
    if not plugin_data or not sid:
        return
    sessions = os.path.join(plugin_data, "sessions")
    try:
        os.makedirs(sessions, exist_ok=True)
        marker = os.path.join(sessions, sid + ".start")
        # Create only if absent: after /compact the same session_id fires again.
        if not os.path.exists(marker):
            open(marker, "w").close()
        now = time.time()
        for name in os.listdir(sessions):
            if not name.endswith((".start", ".reminded")) or name in (sid + ".start", sid + ".reminded"):
                continue
            path = os.path.join(sessions, name)
            if os.path.isfile(path) and now - os.path.getmtime(path) >= SEVEN_DAYS:
                os.remove(path)
    except OSError:
        pass


def main(argv):
    try:
        data = common.read_hook_input()
        root = os.environ.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT
        vault = common.normalize_path(os.environ.get("CLAUDE_PLUGIN_OPTION_VAULT", ""))
        home = (os.environ.get("CLAUDE_HOME") or os.environ.get("CLAUDE_CONFIG_DIR")
                or os.path.join(os.environ.get("HOME", ""), ".claude"))
        home = common.normalize_path(home)

        ctx = "%s\n\n## Paths\n- Vault: %s\n- Method docs: %s" % (
            _read_rules(root), vault, root + "/method")
        if not vault:
            ctx += ('\n"Vault folder" is not set — set it in /config (edit and save; the default shown '
                    "is not saved), restart Claude Code, then run /second-brain:setup.")
        elif not os.path.isdir(os.path.join(vault, "projects")):
            ctx += "\nSecond brain not set up — run /second-brain:setup."
        sb = os.path.join(home, ".second-brain")
        if os.path.isfile(os.path.join(sb, "config.json")) or os.path.isfile(os.path.join(sb, "config")):
            ctx += ("\nOld sbm install detected — run /second-brain:setup to migrate "
                    "(rules and hooks may load twice until then).")

        if data.get("source") == "compact":
            ctx += ("\n\nContext was compacted. If you are a subagent, carry on with your own task only. "
                    "If a plan was being run, re-read the project's CONTEXT.md and the plan, and check `git log`. "
                    "If a task lead is still running, wait for its reply. Then continue with the next unchecked "
                    "task that isn't blocked, without waiting for the user. "
                    "Otherwise carry on with the user's last request.")

        _touch_marker(data)
        common.emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ctx}})
    except Exception:
        pass
    return 0
