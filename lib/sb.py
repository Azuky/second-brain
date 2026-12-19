"""Entry dispatcher: sb.py <command> [args...] -> second_brain.<module>.main(argv) -> exit code."""
import importlib
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

COMMANDS = {
    "session-start": "session_start",
    "check-close": "check_close",
    "check-brief": "check_brief",
    "metrics-event": "metrics_event",
    "setup": "setup",
    "migrate-sbm": "migrate_sbm",
    "brain-health": "brain_health",
    "brain-metrics": "brain_metrics",
    "collect-metrics": "collect_metrics",
}


def main(argv):
    mod = COMMANDS.get(argv[0]) if argv else None
    if mod is None:
        sys.stderr.write("usage: sb.py <%s> [args...]\n" % "|".join(COMMANDS))
        return 2
    try:
        module = importlib.import_module("second_brain." + mod)
    except Exception:  # 7 = could not complete; 1 and 2 mean other things to callers
        traceback.print_exc()
        return 7
    return module.main(argv[1:])


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        _s.reconfigure(encoding="utf-8", newline="\n")
    sys.exit(main(sys.argv[1:]))
