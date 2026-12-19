"""brain-metrics.sh <vault-path> — rollup of task metrics across all projects (0 LLM tokens).

Aggregates each project's metrics/metrics.jsonl into a report: duration and tokens by task type,
estimate vs actual, parent vs subagent token split, month over month. Malformed lines are skipped
and counted. Exit: 0 · 2 usage error or missing vault.
"""
import json
import math
import os
import sys


def jround(x):
    """C round(): half away from zero."""
    return int(math.copysign(math.floor(abs(x) + 0.5), x))


def num(x):
    """Render like jq: integral floats print without a fraction."""
    return int(x) if isinstance(x, float) and x == int(x) else x


def tostr(v):
    return v if isinstance(v, str) else json.dumps(num(v), ensure_ascii=False, separators=(",", ":"))


def rank(v):
    """jq's sort order: null < false < true < numbers < strings < arrays < objects."""
    if v is None:
        return (0, 0)
    if v is False:
        return (1, 0)
    if v is True:
        return (2, 0)
    if isinstance(v, (int, float)):
        return (3, v)
    if isinstance(v, str):
        return (4, v)
    return (5, json.dumps(v, sort_keys=True))


def get(d, *path):
    for k in path:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def absent(v):
    """jq's `//` treats only null and false as absent (0 and "" are values)."""
    return v is None or v is False


def n0(v):
    return 0 if absent(v) else v


def tok(item, *path):
    return n0(get(item, "tokens", *path, "in")) + n0(get(item, "tokens", *path, "out"))


def avg1(items, f):
    vals = [v for v in map(f, items) if v is not None]
    if not vals:
        return None
    return num(jround(sum(vals) / len(vals) * 10) / 10)


def group_by(items, key):
    groups = {}
    for it in items:
        k = key(it)
        groups.setdefault(json.dumps(k, sort_keys=True), (k, []))[1].append(it)
    return [g[1] for g in sorted(groups.values(), key=lambda g: rank(g[0]))]


def report(items):
    n = len(items)
    if n == 0:
        return "   (no tasks recorded yet)"
    na = lambda v: "n/a" if absent(v) else v
    by_type = [{"type": n0_or(get(g[0], "type"), "unknown"), "count": len(g),
                "avg_total": avg1(g, lambda i: get(i, "duration", "total_min")),
                "avg_tokens": avg1(g, lambda i: tok(i))}
               for g in group_by(items, lambda i: get(i, "type"))]
    by_type.sort(key=lambda t: rank(t["type"]))
    with_est = [i for i in items if get(i, "estimate") is not None]
    parent = sum(tok(i, "parent") for i in items)
    side = sum(tok(i, "subagents_total") for i in items)
    total = parent + side
    by_month = [{"month": month_of(g[0]), "tasks": len(g), "tokens": sum(tok(i) for i in g)}
                for g in group_by(items, month_of)]
    by_month.sort(key=lambda m: rank(m["month"]))
    pct = lambda v: jround(v * 100 / total) if total > 0 else 0

    out = ["   Tasks: %s" % n, "", "   By type:"]
    out += ["     - %s: %s task(s), avg total %smin, avg tokens %s" % (
        tostr(t["type"]), t["count"], tostr(na(t["avg_total"])), tostr(na(t["avg_tokens"]))) for t in by_type]
    out += ["", "   Estimate vs actual:"]
    if with_est:
        out += ["     - %s: %s → %smin" % (
            tostr(n0_or(get(i, "task"), "?")), tostr(get(i, "estimate")),
            tostr(na(get(i, "duration", "total_min")))) for i in with_est]
    else:
        out.append("     (no estimates recorded)")
    out += ["", "   Parent vs subagents tokens:",
            "     - parent: %s (%s%%)" % (tostr(parent), pct(parent)),
            "     - subagents: %s (%s%%)" % (tostr(side), pct(side)),
            "", "   Month over month:"]
    out += ["     - %s: %s task(s), %s tokens" % (tostr(m["month"]), m["tasks"], tostr(m["tokens"]))
            for m in by_month]
    return "\n".join(out)


def n0_or(v, default):
    return default if absent(v) else v


def month_of(item):
    d = get(item, "date")
    return n0_or(d[0:7] if isinstance(d, str) else None, "unknown")


def find_files(vault):
    prefix = os.path.join(vault, "projects") + os.sep
    found = []
    for root, _dirs, files in os.walk(vault):
        if "metrics.jsonl" in files and os.path.basename(root) == "metrics":
            p = os.path.join(root, "metrics.jsonl")
            rest = p[len(prefix):] if p.startswith(prefix) else ""
            if os.path.isfile(p) and not os.path.islink(p) and rest.count(os.sep) >= 2:
                found.append(p)
    return sorted(found)


def main(argv):
    if not argv or not argv[0]:
        sys.stderr.write("Usage: brain-metrics.sh <vault-path>\n")
        return 2
    vault = argv[0]
    if not os.path.isdir(vault):
        print("ERROR: vault does not exist: %s" % vault)
        return 2
    print("🧠 brain-metrics — %s" % vault)
    files = find_files(vault)
    if not files:
        print("   No metrics yet — close a task with /second-brain:close to start recording.")
        return 0

    malformed, allitems, projects = 0, [], {}
    for f in files:
        # path under projects/ (a/x, b/x), not the folder name: two "x" folders must not merge
        proj = os.path.relpath(os.path.dirname(os.path.dirname(f)), os.path.join(vault, "projects"))
        items = projects[proj] = []
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh.read().split("\n"):
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    obj = None
                if isinstance(obj, dict):
                    items.append(obj)
                    allitems.append(obj)
                else:
                    malformed += 1
    print("   Projects: %d   Tasks: %d" % (len(files), len(allitems)))
    print()
    print("── Overall ──────────────────────────────────────────")
    print(report(allitems))
    for proj in sorted(projects):
        print()
        print("── Project: %s ───────────────────────────────────" % proj)
        print(report(projects[proj]))
    print()
    if malformed:
        print("⚠️  %d malformed line(s) skipped" % malformed)
    else:
        print("✅ Report complete — no malformed lines")
    return 0
