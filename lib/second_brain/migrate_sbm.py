"""scripts/migrate-sbm — remove an old `sbm` install so the plugin replaces it.

  migrate-sbm --claude-home <path> --vault <path> --plan
  migrate-sbm --claude-home <path> --vault <path> --apply --backup-dir <dir>

--plan prints what --apply would do and writes nothing. --apply executes exactly that plan, backing
up every removed file and the pre-edit settings.json / CLAUDE.md under <dir> (mirroring absolute
paths), and deletes <claude-home>/.second-brain/ last.

Exit codes: 0 ok · 1 nothing to migrate · 2 usage error · 5 sbm's vault is not --vault ·
7 could not complete (a path could not be written; the message names it).
"""
import hashlib
import json
import os
import re
import shutil
import sys
import time

from second_brain import common

BEGIN = "<!-- BEGIN SECOND BRAIN METHOD -->"
END = "<!-- END SECOND BRAIN METHOD -->"
HOOK_RE = re.compile(r"hooks/(check-close|check-brief|metrics-event)")
USAGE = ("usage: migrate-sbm --claude-home <path> --vault <path> "
         "(--plan | --apply --backup-dir <dir>)")


class Exit(Exception):
    def __init__(self, code):
        self.code = code


def die(code, msg):
    sys.stderr.write(msg + "\n")
    raise Exit(code)


def fail_write(path):
    die(7, "error: could not write %s" % path)


def sha_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:  # -sig: Windows editors may add a BOM
        return json.load(f)


def is_sbm(h):
    if not isinstance(h, dict):
        return False
    cmd = h.get("command")
    if cmd is None:
        cmd = ""
    elif not isinstance(cmd, str):
        cmd = json.dumps(cmd, ensure_ascii=False, separators=(",", ":"))
    return bool(HOOK_RE.search(cmd))


def count_sbm_hooks(settings):
    """Number of sbm hook entries; raises ValueError when settings.json is unusable."""
    if not isinstance(settings, dict):
        raise ValueError("not an object")
    hooks = settings.get("hooks") or {}
    if not isinstance(hooks, dict):
        return 0
    n = 0
    for v in hooks.values():
        if not isinstance(v, list):
            continue
        for item in v:
            if isinstance(item, dict) and isinstance(item.get("hooks"), list):
                n += sum(1 for h in item["hooks"] if is_sbm(h))
    return n


def strip_sbm_hooks(settings):
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return settings
    new = {}
    for k, v in hooks.items():
        if not isinstance(v, list):
            new[k] = v
            continue
        kept = []
        for item in v:
            if isinstance(item, dict) and isinstance(item.get("hooks"), list):
                item = dict(item)
                item["hooks"] = [h for h in item["hooks"] if not is_sbm(h)]
                if not item["hooks"]:
                    continue
            kept.append(item)
        if kept:
            new[k] = kept
    if new:
        settings["hooks"] = new
    else:
        del settings["hooks"]
    return settings


def read_lines(path):
    """Lines of a file without their "\\n" (a "\\r" stays), bytes preserved via surrogateescape."""
    with open(path, "rb") as f:
        text = f.read().decode("utf-8", errors="surrogateescape")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def block_lines(lines):
    """(begin, end) 1-based when the file holds exactly one well-ordered pair of lone markers."""
    b = [i for i, ln in enumerate(lines, 1) if BEGIN in ln]
    e = [i for i, ln in enumerate(lines, 1) if END in ln]
    if len(b) != 1 or len(e) != 1 or e[0] <= b[0]:
        return None
    if lines[b[0] - 1] != BEGIN or lines[e[0] - 1] != END:
        return None
    return b[0], e[0]


def block_sha(lines, b, e):
    inner = "\n".join(lines[b:e - 1])
    return hashlib.sha256(inner.encode("utf-8", errors="surrogateescape")).hexdigest()


def remove_block(lines, b, e):
    total = len(lines)
    prev_blank = b > 1 and lines[b - 2] == ""
    next_blank = e < total and lines[e] == ""
    skip_prev = skip_next = False
    if prev_blank and next_blank:
        skip_next = True
    elif prev_blank and e == total:
        skip_prev = True
    elif b == 1 and next_blank:
        skip_next = True
    out = []
    for i, ln in enumerate(lines, 1):
        if b <= i <= e or (skip_prev and i == b - 1) or (skip_next and i == e + 1):
            continue
        out.append(ln)
    return out


def inside(path, folder):
    return os.path.normcase(path).startswith(os.path.normcase(folder) + os.sep)


def mirror(backup, path):
    drive, rest = os.path.splitdrive(path)
    return os.path.join(backup, drive.replace(":", ""), rest.lstrip("/\\"))


def backup_file(backup, path):
    dest = mirror(backup, path)
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(path, dest)
    except OSError:
        fail_write(dest)


def parse(argv):
    ch = vault = mode = backup = ""
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--claude-home", "--vault", "--backup-dir"):
            if i + 1 >= len(argv):
                die(2, USAGE)
            v = argv[i + 1]
            if a == "--claude-home":
                ch = v
            elif a == "--vault":
                vault = v
            else:
                backup = v
            i += 2
        elif a in ("--plan", "--apply"):
            mode = a[2:]
            i += 1
        else:
            die(2, USAGE)
    if not (ch and vault and mode) or (mode == "apply" and not backup):
        die(2, USAGE)
    if mode == "apply" and not (os.path.isabs(backup) or re.match(r"^[A-Za-z]:[\\/]", backup)
                                or backup.startswith("/")):
        die(2, "error: --backup-dir must be an absolute path (got: %s)" % backup)
    return ch, vault, mode, backup


def run(argv):
    ch_arg, vault_arg, mode, backup_arg = parse(argv)
    ch = common.absolute_path(ch_arg)
    vault = common.absolute_path(vault_arg)
    sbm_dir = os.path.join(ch, ".second-brain")
    manifest = os.path.join(sbm_dir, "manifest.json")
    config = os.path.join(sbm_dir, "config.json")
    if not os.path.isfile(config):
        config = os.path.join(sbm_dir, "config")

    if not (os.path.isfile(manifest) or os.path.isfile(os.path.join(sbm_dir, "config.json"))
            or os.path.isfile(os.path.join(sbm_dir, "config"))):
        print("nothing to migrate: no sbm install found in %s" % ch)
        return 1

    if os.path.isfile(config):
        try:
            cfg_vault = load_json(config).get("vault")
        except Exception:
            cfg_vault = None
        if cfg_vault and isinstance(cfg_vault, str):
            cfg_n = common.absolute_path(cfg_vault)
            if os.path.normcase(cfg_n) != os.path.normcase(vault):
                sys.stderr.write("vault mismatch: sbm used %s but --vault is %s\n" % (cfg_n, vault))
                die(5, 'Set "Vault folder" to %s and run /second-brain:setup again.' % cfg_n)

    # --- build the plan
    remove, keep_edited, keep_new = [], [], []
    claude_md, block_sha_rec = "", None
    if os.path.isfile(manifest):
        try:
            man = load_json(manifest)
            if not isinstance(man, dict):
                raise ValueError
        except Exception:
            die(7, "error: %s is not valid JSON" % manifest)
        method_dir = os.path.join(vault, "method")
        for key, val in man.items():
            rec_sha = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
            if not key:
                continue
            # sbm ran in Git Bash on Windows, so its keys may be MSYS paths (/c/Users/...)
            if key.endswith("#block"):
                claude_md, block_sha_rec = common.normalize_path(key[:-len("#block")]), rec_sha
                continue
            rec_path = common.normalize_path(key)
            if inside(rec_path, method_dir):
                continue
            if os.path.isfile(rec_path + ".new"):
                keep_new.append(rec_path + ".new")
            if not os.path.isfile(rec_path):
                continue
            (remove if sha_file(rec_path) == rec_sha else keep_edited).append(rec_path)
    claude_md = claude_md or os.path.join(ch, "CLAUDE.md")

    settings_path = os.path.join(ch, "settings.json")
    settings_n, settings_bad = 0, False
    if os.path.isfile(settings_path):
        try:
            settings_n = count_sbm_hooks(load_json(settings_path))
        except Exception:
            settings_bad = True

    claude_action, bl, el, md_lines = "", 0, 0, []
    if os.path.isfile(claude_md):
        md_lines = read_lines(claude_md)
        if any(BEGIN in ln or END in ln for ln in md_lines):
            claude_action = "keep"
            pair = block_lines(md_lines)
            if pair and block_sha_rec is not None:
                bl, el = pair
                if block_sha(md_lines, bl, el) == block_sha_rec:
                    claude_action = "remove"

    vault_to = ""
    if os.path.isdir(os.path.join(vault, "method")):
        vault_to = "method.sbm-old"
        if os.path.exists(os.path.join(vault, vault_to)):
            ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
            vault_to, i = "method.sbm-old-" + ts, 1
            while os.path.exists(os.path.join(vault, vault_to)):
                i += 1
                vault_to = "method.sbm-old-%s-%d" % (ts, i)

    # --- print the plan
    for header, items in (("REMOVE:", remove), ("KEEP (edited):", keep_edited),
                          ("KEEP (pending .new):", keep_new)):
        if items:
            print(header)
            for p in items:
                print("  " + p)
    if settings_bad:
        print("SETTINGS: unreadable, skip")
    elif settings_n > 0:
        print("SETTINGS: remove %d hook entries" % settings_n)
    if claude_action == "remove":
        print("CLAUDE.md: remove managed block")
    elif claude_action == "keep":
        print("CLAUDE.md: block edited, keep")
    if vault_to:
        print("VAULT: rename method/ -> %s/" % vault_to)
    if mode == "plan":
        return 0

    # --- apply
    backup = common.absolute_path(backup_arg)
    try:
        os.makedirs(backup, exist_ok=True)
    except OSError:
        fail_write(backup)

    for f in remove:
        backup_file(backup, f)
        try:
            os.remove(f)
        except OSError:
            fail_write(f)

    if not settings_bad and settings_n > 0:
        backup_file(backup, settings_path)
        try:
            text = json.dumps(strip_sbm_hooks(load_json(settings_path)), ensure_ascii=False, indent=2) + "\n"
            # in place, not via rename: settings.json may itself be a symlink
            with open(settings_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except Exception:
            fail_write(settings_path)

    if claude_action == "remove":
        backup_file(backup, claude_md)
        try:
            kept = remove_block(md_lines, bl, el)
            with open(claude_md, "wb") as f:
                f.write("".join(ln + "\n" for ln in kept).encode("utf-8", errors="surrogateescape"))
        except OSError:
            fail_write(claude_md)

    if vault_to:
        try:
            os.rename(os.path.join(vault, "method"), os.path.join(vault, vault_to))
        except OSError:
            fail_write(os.path.join(vault, vault_to))

    dest = mirror(backup, sbm_dir)
    try:
        shutil.copytree(sbm_dir, dest, symlinks=True, dirs_exist_ok=True)
    except (OSError, shutil.Error):
        fail_write(dest)
    try:
        if os.path.islink(sbm_dir):  # remove the link only; its target is outside claude-home
            os.remove(sbm_dir)
        else:
            shutil.rmtree(sbm_dir)
    except OSError:
        fail_write(sbm_dir)

    print("migrated: backup in %s" % backup)
    return 0


def main(argv):
    try:
        return run(argv)
    except Exit as e:
        return e.code
    except Exception as e:  # never exit 1: setup reads 1 as "nothing to migrate" and loops
        sys.stderr.write("error: %s\n" % e)
        return 7
