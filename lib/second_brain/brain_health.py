"""brain-health.sh <vault-path> — vault health check (0 LLM tokens).

Checks: frontmatter, broken wikilinks, orphan notes, long CONTEXT.md files, possible secrets.
Exit: 0 healthy · 1 issues · 2 usage error or missing vault.
"""
import os
import re
import sys

WIKILINK = re.compile(r"\[\[([^\]|#\n]+)")
SECRET = re.compile(
    r"AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9\-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"
    r"|(api[_-]?key|secret|token|password)[\"' ]*[:=][\"' ]*[A-Za-z0-9_\-]{16,}", re.I)
STRUCTURAL = ("/plans/", "/specs/", "/sessions/", "/graph/")


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().split("\n")


def walk_files(vault):
    for root, _dirs, files in os.walk(vault):
        for n in files:
            p = os.path.join(root, n)
            if os.path.isfile(p) and not os.path.islink(p):
                yield p


def main(argv):
    if not argv or not argv[0]:
        sys.stderr.write("Usage: brain-health.sh <vault-path>\n")
        return 2
    vault = argv[0]
    if not os.path.isdir(vault):
        print("ERROR: vault does not exist: %s" % vault)
        return 2

    skip = tuple(os.path.join(vault, d) + os.sep for d in ("method", ".obsidian", ".trash"))
    files = sorted(p for p in walk_files(vault) if p.endswith(".md") and not p.startswith(skip))
    # forward slashes on every OS, so the "/plans/"-style checks and the printed paths match
    rel = {p: os.path.relpath(p, vault).replace(os.sep, "/") for p in files}
    base = {p: os.path.basename(p)[:-3] for p in files}
    basenames = set(base.values())
    print("🧠 brain-health — %s" % vault)
    print("   Notes: %d" % len(files))

    fm, broken, orphans, long_, secrets = [], [], [], [], []
    targets = set()
    for p in files:
        lines = read_lines(p)
        if lines[0] != "---":
            fm.append("   ✗ no frontmatter: %s" % rel[p])
        else:
            head = []
            for ln in lines[1:]:
                if ln == "---":
                    break
                head.append(ln)
            if not any(ln.startswith("type:") for ln in head):
                fm.append("   ✗ no type: %s" % rel[p])
            if not any(ln.startswith("date:") for ln in head):
                fm.append("   ✗ no date: %s" % rel[p])
        found = set()
        for ln in lines:
            for m in WIKILINK.finditer(ln):
                t = m.group(1).rsplit("/", 1)[-1].rstrip()
                if t:
                    found.add(t)
        for t in sorted(found):
            targets.add(t)
            if t not in basenames:
                broken.append("   ✗ [[%s]] broken in: %s" % (t, rel[p]))

    for p in files:
        r = rel[p]
        if any(seg in r for seg in STRUCTURAL) or r.startswith("briefs/"):
            continue
        if base[p] in ("home", "hub", "CONTEXT", "README"):
            continue
        if base[p] not in targets:
            orphans.append("   ✗ orphan (no incoming links): %s" % r)

    for p in files:
        if os.path.basename(p) == "CONTEXT.md":
            with open(p, "rb") as f:
                n = f.read().count(b"\n")
            if n > 150:
                long_.append("   ✗ %d lines (archive, ~150 rule): %s" % (n, rel[p]))

    for p in sorted(q for q in walk_files(vault) if q.endswith(".md")):
        if any(SECRET.search(ln) for ln in read_lines(p)):
            secrets.append("   ⚠ possible secret in: %s (review by hand)"
                           % os.path.relpath(p, vault).replace(os.sep, "/"))

    issues = 0
    print()
    for title, items in (("Frontmatter", fm), ("Broken wikilinks", broken), ("Orphan notes", orphans),
                         ("Long CONTEXT.md", long_), ("Possible secrets", secrets)):
        if items:
            print("\n── %s: %d" % (title, len(items)))
            print("\n".join(items))
            issues += len(items)
        else:
            print("── %s: ✓" % title)
    print()
    if issues == 0:
        print("✅ Healthy vault (%d notes)" % len(files))
        return 0
    print("❌ %d issue(s) — fix before trusting the brain" % issues)
    return 1
