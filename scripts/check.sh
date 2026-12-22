#!/usr/bin/env bash
# Gate for every commit: byte-compile, then the full test suite. Exit nonzero on any failure.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
"$PY" -m compileall -q src tests
if ! "$PY" -c 'import sys; sys.path.insert(0, "src"); from ideasim import ssr; import json; m = json.loads(ssr.DEFAULT_SCORER.read_text())["model"]; sys.exit(0 if ssr.local_model_dir(m) else 1)'; then
  echo "note: the scorer model is not on disk, so reports will use the unqualified hashing scorer and the" >&2
  echo "      scorer-qualification tests will fail. Fetch it once with: $PY scripts/fetch_models.py" >&2
fi
"$PY" -m pytest "$@"
