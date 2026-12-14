#!/bin/bash
# tests/test-find-python.sh — tests for hooks/find-python (sourced Python finder).
# Fake interpreters are shell scripts in a sandbox. Bash 3.2 safe.
# Usage: bash tests/test-find-python.sh   (exit 0 = all pass)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
FIND="$REPO_ROOT/hooks/find-python"
BASH_BIN="${BASH:-/bin/bash}"

PASS_COUNT=0
FAIL_COUNT=0
pass() { PASS_COUNT=$((PASS_COUNT + 1)); echo "PASS: $1"; }
fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); echo "FAIL: $1"; }
check() { if [ "$2" = "$3" ]; then pass "$1"; else fail "$1 (expected [$2], got [$3])"; fi; }

SANDBOX="$(mktemp -d)"
trap 'rm -rf "$SANDBOX"' EXIT
BIN="$SANDBOX/bin"
mkdir -p "$BIN" "$SANDBOX/WindowsApps" "$SANDBOX/p1" "$SANDBOX/p2"
fake() { printf '#!/bin/sh\nexit %s\n' "$2" > "$1"; chmod +x "$1"; }
fake "$BIN/py312" 0
fake "$BIN/py38" 1
fake "$BIN/broken" 1
fake "$SANDBOX/WindowsApps/python3" 0

# run_find <env assignments...> -> prints "rc|SB_PY|SB_ROOT|output"; the finder runs in a
# fresh bash with the given environment and must print nothing itself.
run_find() {
  env "$@" "$BASH_BIN" -c '. "$0"; rc=$?; printf "%s|%s|%s" "$rc" "$SB_PY" "$SB_ROOT"' "$FIND" 2>&1
}

check "override wins" "0|$BIN/py312|$REPO_ROOT" "$(run_find PATH=/nonexistent SECOND_BRAIN_PYTHON="$BIN/py312")"
OUT="$(run_find PATH=/nonexistent SECOND_BRAIN_PYTHON="$BIN/py38")"
case "$OUT" in 0\|"$BIN/py38"*) fail "too-old override skipped ($OUT)";; *) pass "too-old override skipped";; esac
OUT="$(run_find PATH=/nonexistent SECOND_BRAIN_PYTHON="$BIN/broken")"
case "$OUT" in 0\|"$BIN/broken"*) fail "broken override skipped ($OUT)";; *) pass "broken override skipped";; esac

# PATH candidates: old/broken never picked (an absolute-path interpreter may still be found), good one is
fake "$SANDBOX/p1/python3" 1
OUT="$(run_find PATH="$SANDBOX/p1" HOME="$SANDBOX" LOCALAPPDATA="$SANDBOX/none")"
case "$OUT" in *"$SANDBOX/p1/python3"*) fail "old python3 on PATH skipped ($OUT)";; *) pass "old python3 on PATH skipped";; esac
fake "$SANDBOX/p2/python3" 0
check "good python3 on PATH" "0|$SANDBOX/p2/python3|$REPO_ROOT" "$(run_find PATH="$SANDBOX/p2")"

# Store alias skipped
OUT="$(run_find PATH="$SANDBOX/WindowsApps" LOCALAPPDATA="$SANDBOX/none")"
case "$OUT" in *WindowsApps*) fail "WindowsApps python3 skipped ($OUT)";; *) pass "WindowsApps python3 skipped";; esac

# nothing found: rc 1, SB_PY empty, nothing printed. Only meaningful where no absolute candidate works.
if [ -x /opt/homebrew/bin/python3 ] || [ -x /usr/local/bin/python3 ] || [ -x /usr/bin/python3 ]; then
  echo "NOTE: absolute interpreter present; skipping the 'no candidate' case"
else
  check "no candidate" "1||$REPO_ROOT" "$(run_find PATH=/nonexistent LOCALAPPDATA="$SANDBOX/none")"
fi

# Empty PATH still finds a real interpreter through the absolute list
HAVE_ABS=""
for c in /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do [ -x "$c" ] && HAVE_ABS=1; done
if [ -n "$HAVE_ABS" ] && { [ "${OSTYPE#darwin}" = "$OSTYPE" ] || /usr/bin/xcode-select -p >/dev/null 2>&1 || [ -x /opt/homebrew/bin/python3 ] || [ -x /usr/local/bin/python3 ]; }; then
  OUT="$(run_find PATH=/nonexistent LOCALAPPDATA="$SANDBOX/none")"
  case "$OUT" in 0\|/*) pass "empty PATH finds an absolute interpreter";; *) fail "empty PATH finds an absolute interpreter ($OUT)";; esac
else
  echo "NOTE: no usable absolute interpreter on this machine; skipping empty-PATH case"
fi

echo "Passed: $PASS_COUNT  Failed: $FAIL_COUNT"
[ "$FAIL_COUNT" -eq 0 ]
