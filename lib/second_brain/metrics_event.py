"""SessionStart / SubagentStop / Stop hook: append one telemetry line to the project's metrics/events.jsonl."""
import json
import os
import time

from second_brain import common


def main(argv):
    try:
        data = common.read_hook_input()
        cwd = common.hook_cwd(data)
        if not os.path.isfile(os.path.join(cwd, "CLAUDE.local.md")):
            return 0
        ctx = common.project_context_path(cwd)
        if not ctx:
            return 0
        projdir = os.path.dirname(ctx)
        sid = data.get("session_id")
        now = time.time()
        line = {
            "event": argv[0] if argv else "",
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
            "epoch": int(now),
            "session_id": sid if isinstance(sid, str) else "",
        }
        os.makedirs(os.path.join(projdir, "metrics"), exist_ok=True)
        with open(os.path.join(projdir, "metrics", "events.jsonl"), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n")
    except Exception:
        pass
    return 0
