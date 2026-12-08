#!/usr/bin/env bash
# Gate for every commit: byte-compile, then the full test suite. Exit nonzero on any failure.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
"$PY" -m compileall -q src tests
"$PY" -m pytest "$@"
