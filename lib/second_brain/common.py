"""Shared helpers for the plugin hooks and scripts. Stdlib only, Python 3.9."""
import json
import os
import re
import sys
import time
from typing import Optional


def read_hook_input() -> dict:
    """Hook stdin as a JSON object; {} on empty, invalid, non-UTF-8 or non-object input."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def hook_cwd(data: dict) -> str:
    cwd = data.get("cwd")
    return cwd if isinstance(cwd, str) and cwd else os.getcwd()


def normalize_path(p: str, windows: Optional[bool] = None) -> str:
    """Expand a leading ~, turn MSYS /c/x into C:\\x when on Windows, strip one trailing slash."""
    if windows is None:
        windows = os.name == "nt"
    if p == "~" or p.startswith("~/"):
        p = (os.environ.get("HOME") or os.path.expanduser("~")) + p[1:]
    if windows:
        m = re.match(r"^/([A-Za-z])(/.*)?$", p)
        if m:
            p = m.group(1).upper() + ":" + (m.group(2) or "/").replace("/", "\\")
    if len(p) > 1 and p[-1] in "/\\" and not re.match(r"^[A-Za-z]:[\\/]$", p):
        p = p[:-1]
    return p


def absolute_path(p: str) -> str:
    """Absolute, lexically normalized (no realpath: the target may not exist)."""
    p = os.path.abspath(normalize_path(p))
    return "/" + p.lstrip("/") if p.startswith("//") else p


_QUOTED = re.compile(r"`([~/][^`]*/projects/[^`]*CONTEXT\.md)`")
_PLAIN = re.compile(r"[~/][^ `)]*/projects/[^ `)]*CONTEXT\.md")


def project_context_path(cwd: str) -> Optional[str]:
    """Vault CONTEXT.md named in <cwd>/CLAUDE.local.md: backticked paths first, then plain ones."""
    try:
        with open(os.path.join(cwd, "CLAUDE.local.md"), encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
    except OSError:
        return None
    cands = [m.group(1) for ln in lines for m in _QUOTED.finditer(ln)]
    cands += [m.group(0) for ln in lines for m in _PLAIN.finditer(ln)]
    for c in cands:
        c = normalize_path(c)
        if os.path.isfile(c):
            return c
    return None


def session_id(data: dict) -> Optional[str]:
    sid = data.get("session_id")
    if not isinstance(sid, str) or not sid or "/" in sid or "\\" in sid or ":" in sid or ".." in sid:
        return None
    return sid


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def modified_within_min(path: str, minutes: int) -> bool:
    try:
        return time.time() - os.path.getmtime(path) < minutes * 60
    except OSError:
        return False
