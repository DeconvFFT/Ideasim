#!/usr/bin/env bash
# Gate for every commit: byte-compile, then the full test suite. Exit nonzero on any failure.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
# Test this checkout's src, even when .venv's editable install points at another checkout's (a git worktree whose
# .venv links to the main one, C22). A PYTHONPATH the caller set is kept, after it.
export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
# Stop if ideasim still comes from anywhere else, such as a stray ideasim.py here, which -c and -m put first.
"$PY" -c 'import ideasim, pathlib, sys; f, src = pathlib.Path(ideasim.__file__).resolve(), pathlib.Path("src").resolve()
f.is_relative_to(src) or sys.exit(f"check.sh: ideasim imports from {f}, not from {src}; the gate would test that")'
"$PY" -m compileall -q src tests
if ! "$PY" -c 'import json, sys; from ideasim import ssr
m = json.loads(ssr.DEFAULT_SCORER.read_text())["model"]; sys.exit(0 if ssr.local_model_dir(m) else 1)'; then
  echo "note: the scorer model is not on disk, so reports will use the unqualified hashing scorer and the" >&2
  echo "      scorer-qualification tests will fail. Fetch it once with: $PY scripts/fetch_models.py" >&2
fi
"$PY" -m pytest "$@"
