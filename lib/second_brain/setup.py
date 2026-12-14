"""scripts/setup — scaffold or adopt the user's second-brain vault.

Usage: setup --vault <path> --plugin-root <path> [--claude-home <path>] [--confirm-foreign]
Exit: 0 done (prints created | adopted | already set up) · 2 usage error (also ~user/... vault, or
filesystem root) · 8 --vault empty or an unexpanded ${...} placeholder · 3 foreign non-empty folder ·
4 old sbm install found (prints "migrate") · 1 a path could not be written.
"""
import os
import shutil
import subprocess
import sys
import time

from second_brain import common

BEGIN_MARK = "<!-- BEGIN SECOND BRAIN METHOD -->"
END_MARK = "<!-- END SECOND BRAIN METHOD -->"
USAGE = "usage: setup --vault <path> --plugin-root <path> [--claude-home <path>] [--confirm-foreign]"


class Exit(Exception):
    def __init__(self, code):
        self.code = code


def die(code, msg):
    sys.stderr.write(msg + "\n")
    raise Exit(code)


def write_fail(path):
    die(1, "error: could not write %s" % path)


def has_visible_entries(d):
    try:
        return any(not n.startswith(".") and os.path.exists(os.path.join(d, n)) for n in os.listdir(d))
    except OSError:
        return False


def looks_foreign(vault):
    return (os.path.isdir(vault) and has_visible_entries(vault)
            and not os.path.isdir(os.path.join(vault, "method"))
            and not os.path.isdir(os.path.join(vault, "projects")))


def has_handcopied_rules(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return False
    inside = False
    for line in lines:
        if BEGIN_MARK in line:
            inside = True
        elif END_MARK in line:
            inside = False
        elif line.startswith("## Always-active rules") and not inside:
            return True
    return False


def ensure_dir(path, state):
    if os.path.isdir(path):
        return
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        write_fail(path)
    if not os.path.isdir(path):
        write_fail(path)
    state["wrote"] = True


def write_new(path, data, state):
    try:
        with open(path, "wb") as f:
            f.write(data)
    except OSError:
        write_fail(path)
    state["wrote"] = True


def scaffold_vault(vault, home_src, state):
    ensure_dir(vault, state)
    for d in ("projects", "learning/til", "learning/concept", "patterns", "briefs", "00-index"):
        ensure_dir(os.path.join(vault, d), state)
    gi = os.path.join(vault, ".gitignore")
    if not os.path.exists(gi):
        write_new(gi, b".DS_Store\n.trash/\n.obsidian/workspace*\n.obsidian/cache\n", state)
    home = os.path.join(vault, "00-index", "home.md")
    if not os.path.exists(home):
        with open(home_src, "rb") as f:
            body = f.read()
        head = "---\ntype: moc\ndate: %s\ntags: [meta]\n---\n" % time.strftime("%Y-%m-%d")
        write_new(home, head.encode("utf-8") + body, state)
    if not os.path.isdir(os.path.join(vault, ".git")) and shutil.which("git"):
        r = subprocess.run(["git", "-C", vault, "init", "-q"], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0:
            state["wrote"] = True


def run(argv):
    vault, vault_seen, plugin_root, claude_home, confirm = "", False, "", "", False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--vault", "--plugin-root", "--claude-home"):
            if i + 1 >= len(argv):
                die(2, USAGE)
            v = argv[i + 1]
            if a == "--vault":
                vault, vault_seen = v, True
            elif a == "--plugin-root":
                plugin_root = v
            else:
                claude_home = v
            i += 2
        elif a == "--confirm-foreign":
            confirm = True
            i += 1
        else:
            die(2, USAGE)
    if vault_seen and (vault == "" or vault.startswith("${")):
        die(8, 'vault folder not configured: set "Vault folder" in /config (edit and save it — the default '
               "shown there is not saved), then run /second-brain:setup again")
    if vault.startswith("~") and vault != "~" and not vault.startswith("~/"):
        die(2, "unsupported vault path %s: use an absolute path or ~/..." % vault)
    if not vault or not plugin_root:
        die(2, USAGE)

    home_dir = common.normalize_path(claude_home or os.path.join(os.environ.get("HOME", ""), ".claude"))
    plugin_root = common.normalize_path(plugin_root)
    vault = common.absolute_path(vault)
    if os.path.dirname(vault) == vault:
        die(2, "refusing to use the filesystem root as a vault")

    sbm = os.path.join(home_dir, ".second-brain")
    if os.path.exists(os.path.join(sbm, "config.json")) or os.path.exists(os.path.join(sbm, "config")):
        print("migrate")
        return 4

    home_src = os.path.join(plugin_root, "vault-skeleton", "home.md")
    if not os.path.isfile(home_src):
        die(2, "missing %s (bad --plugin-root?)" % home_src)

    full = True
    if os.path.isdir(vault) and has_visible_entries(vault):
        full = False
        if looks_foreign(vault):
            if not confirm:
                sys.stderr.write("The folder %s has files but no projects/ or method/ folder, so it does not "
                                 "look like a second-brain vault.\n" % vault)
                die(3, "Nothing was written. Re-run with --confirm-foreign to add the vault structure "
                       "alongside the existing files.")
            full = True

    if has_handcopied_rules(os.path.join(home_dir, "CLAUDE.md")):
        print("note: your CLAUDE.md has its own copy of the method rules; delete it so they don't load twice.")

    state = {"wrote": False}
    scaffold_vault(vault, home_src, state)
    print("created" if full else "adopted" if state["wrote"] else "already set up")
    return 0


def main(argv):
    try:
        return run(argv)
    except Exit as e:
        return e.code
