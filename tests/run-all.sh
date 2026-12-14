#!/bin/bash
# tests/run-all.sh — runs the whole unittest suite (tests/py) on the Python the plugin's own finder
# picks (override: SECOND_BRAIN_PYTHON=<path>). The suites drive the bash stubs through /bin/bash
# when it exists, so bash 3.2 stays covered. Exits non-zero on any failure. CI calls this.
# Usage: bash tests/run-all.sh
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR/.." || exit 1
# shellcheck source=../hooks/find-python
. hooks/find-python || { echo "run-all: no Python >= 3.9 found" >&2; exit 1; }
echo "run-all: python $("$SB_PY" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])') ($SB_PY)"
exec "$SB_PY" -I -m unittest discover -s tests/py -t . "$@"
