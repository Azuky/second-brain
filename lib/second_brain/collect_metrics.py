"""collect-metrics.sh <transcript.jsonl> [events.jsonl] [--task T] [--type T] [--estimate E]

Parses a Claude Code session transcript (JSONL) and an optional metrics-event hook file and prints
ONE compact JSON metrics object (METRICS.md schema). Missing pieces become null: partial data
beats no data. Exit: 0 · 1 could not compute · 2 usage error or transcript not found.
"""
import calendar
import json
import os
import re
import sys
import time

from second_brain.brain_metrics import absent, get, jround, n0, rank

USAGE = "Usage: collect-metrics.sh <transcript.jsonl> [events.jsonl] [--task T] [--type T] [--estimate E]"
PLAN_PATH = re.compile(r"[/\\]plans[/\\]")
FRACTION = re.compile(r"\.[0-9]+Z$")


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def toepoch(ts):
    return calendar.timegm(time.strptime(FRACTION.sub("Z", ts), "%Y-%m-%dT%H:%M:%SZ"))


def usage_of(line):
    return get(line, "message", "usage")


def tok_in(line):
    u = usage_of(line)
    return n0(u.get("input_tokens")) + n0(u.get("cache_creation_input_tokens"))


def tok_out(line):
    return n0(usage_of(line).get("output_tokens"))


def timestamps(lines):
    return [t for t in (get(ln, "timestamp") for ln in lines) if not absent(t) and t != ""]


def blocks(line):
    c = get(line, "message", "content")
    return [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []


def first_ts(lines, pred):
    for ln in lines:
        if any(pred(b) for b in blocks(ln)) and ln.get("timestamp") is not None:
            return ln["timestamp"]
    return None


def compute(lines, events, session_id, date, flags):
    assistant = [ln for ln in lines if ln.get("type") == "assistant" and usage_of(ln) is not None]
    parent = [ln for ln in assistant if ln.get("isSidechain") is not True]
    side = [ln for ln in assistant if ln.get("isSidechain") is True]
    parent_in, parent_out = sum(map(tok_in, parent)), sum(map(tok_out, parent))
    side_in, side_out = sum(map(tok_in, side)), sum(map(tok_out, side))
    cache_read = sum(n0(usage_of(ln).get("cache_read_input_tokens")) for ln in assistant)

    models = {}
    for ln in assistant:
        m = get(ln, "message", "model")
        models.setdefault(json.dumps(m), (m, []))[1].append(ln)
    by_model = {}
    for m, grp in sorted(models.values(), key=lambda g: rank(g[0])):
        by_model["unknown" if absent(m) else m] = {
            "in": sum(map(tok_in, grp)), "out": sum(map(tok_out, grp))}

    groups, cur = [], None
    for ln in lines:
        if ln.get("isSidechain") is True:
            cur = (cur or []) + [ln]
        else:
            if cur is not None:
                groups.append(cur)
            cur = None
    if cur is not None:
        groups.append(cur)
    subagents = []
    for g in groups:
        model = next((m for m in (get(ln, "message", "model") for ln in g) if not absent(m)), None)
        ts = timestamps(g)
        subagents.append({"role": None, "model": model,
                          "duration_s": toepoch(ts[-1]) - toepoch(ts[0]) if len(ts) >= 2 else 0})

    all_ts = timestamps(lines)
    t_start = toepoch(all_ts[0]) if all_ts else None
    t_end = toepoch(all_ts[-1]) if all_ts else None

    ev = [e for e in events if isinstance(e, dict) and e.get("session_id") == session_id]
    if ev:
        timed = [e for e in ev if is_num(e.get("epoch"))]  # an event without epoch must not null the span
        start = next((e["epoch"] for e in timed if e.get("event") == "session-start"), None)
        stops = [e["epoch"] for e in timed if e.get("event") == "stop"]
        end = stops[-1] if stops else (timed[-1]["epoch"] if timed else None)
    else:
        start, end = t_start, t_end
    total_min = jround((end - start) / 60) if start is not None and end is not None else None

    plan_ts = (first_ts(lines, lambda b: b.get("type") == "tool_use" and b.get("name") == "Write"
                        and PLAN_PATH.search(str(get(b, "input", "file_path") or "")))
               or first_ts(lines, lambda b: b.get("type") == "tool_use" and b.get("name") == "ExitPlanMode"))
    plan_min = (jround((toepoch(plan_ts) - start) / 60)
                if plan_ts is not None and start is not None else None)
    if plan_min is not None and total_min is not None:
        exec_min = total_min - plan_min
    else:
        exec_min = total_min

    return {
        "date": date,
        "session_id": session_id,
        "task": flags.get("task"),
        "type": flags.get("type"),
        "estimate": flags.get("estimate"),
        "duration": {"total_min": total_min, "plan_min": plan_min, "exec_min": exec_min},
        "subagents": subagents,
        "tokens": {
            "in": parent_in + side_in, "out": parent_out + side_out, "cache_read": cache_read,
            "by_model": by_model,
            "parent": {"in": parent_in, "out": parent_out},
            "subagents_total": {"in": side_in, "out": side_out},
        },
    }


def read_jsonl(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f.read().split("\n"):
            if line.strip():
                out.append(json.loads(line))
    return out


def main(argv):
    if not argv:
        sys.stderr.write(USAGE + "\n")
        return 2
    transcript, rest = argv[0], argv[1:]
    events_path = ""
    if rest and not rest[0].startswith("--"):
        events_path, rest = rest[0], rest[1:]
    flags = {}
    while rest:
        if rest[0] in ("--task", "--type", "--estimate") and len(rest) >= 2:
            flags[rest[0][2:]] = rest[1]
            rest = rest[2:]
        else:
            sys.stderr.write(USAGE + "\n")
            return 2
    if not os.path.isfile(transcript):
        sys.stderr.write("ERROR: transcript not found: %s\n" % transcript)
        return 2

    session_id = os.path.basename(transcript)
    if session_id.endswith(".jsonl") and session_id != ".jsonl":
        session_id = session_id[:-len(".jsonl")]
    try:
        lines = read_jsonl(transcript)
        if not all(isinstance(ln, dict) for ln in lines):
            raise ValueError("transcript line is not an object")
        events = read_jsonl(events_path) if events_path and os.path.isfile(events_path) else []
        result = compute(lines, events, session_id, time.strftime("%Y-%m-%d"), flags)
    except Exception:
        sys.stderr.write("ERROR: failed to compute metrics from transcript: %s\n" % transcript)
        return 1
    sys.stdout.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n")
    return 0
