#!/bin/bash
# brain-metrics.sh — rollup of task metrics across all projects (0 LLM tokens).
# Stub: finds Python and runs lib/second_brain/brain_metrics.py (usage and exit codes are documented there).
# Without Python 3.9+ it prints the install line on stderr and exits 0. Bash 3.2 safe.
_s="${BASH_SOURCE[0]:-$0}"
# directory of this file; native Windows paths use backslashes, so split on the last / or \
_d="${_s%/*}"; _e="${_s%\\*}"
[ "$_d" = "$_s" ] && _d="$_e"
[ "$_e" != "$_s" ] && [ "${#_e}" -gt "${#_d}" ] && _d="$_e"
[ "$_d" = "$_s" ] && _d=.
if ! . "$_d/../../hooks/find-python" 2>/dev/null; then
  echo "second-brain needs Python 3.9+ (macOS: xcode-select --install or brew install python; Windows: winget install Python.Python.3.13)" >&2
  exit 0
fi
exec "$SB_PY" -I "$SB_ROOT/lib/sb.py" brain-metrics "$@"
