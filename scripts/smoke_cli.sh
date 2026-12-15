#!/usr/bin/env bash
# User-path smoke for M4 (backtest, web UI) and M5 (dream) on the mock backend: each command as the owner would
# type it, its output and its exit code against the expected one. It works in a throwaway folder on a copy of the
# fixture set, so the committed set's sealed ledger is never touched. Only the Claude calls are mocked.
# Usage: scripts/smoke_cli.sh [WORKDIR] > transcript.txt   Exit 0 only if every step exits as expected.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
W=${1:-$(mktemp -d)}
mkdir -p "$W" && cd "$W" || exit 2
[ -z "$(ls -A .)" ] || { echo "$W is not empty" >&2; exit 2; }
PY="$ROOT/.venv/bin/python"
fail=0

step() {  # step EXPECTED_RC args...
  local want=$1; shift
  echo "\$ ideasim $*"
  PYTHONPATH="$ROOT/src" "$PY" -c 'import sys; from ideasim.cli import main; sys.exit(main(sys.argv[1:]))' "$@" 2>&1 \
    | grep -v 'Loading weights'
  local rc=${PIPESTATUS[0]}
  echo "rc=$rc (expected $want)"; echo
  [ "$rc" = "$want" ] || fail=1
}

echo "# M4: backtest on a copy of fixtures/backtest/synthetic-v1"
cp -r "$ROOT/fixtures/backtest/synthetic-v1" set
step 0 backtest split set
step 0 backtest probe set --backend mock --out out
step 0 backtest evaluate set --split dev --backend mock --out out
step 0 backtest evaluate set --split test --backend mock --out out
step 1 backtest gate out/backtest/set-test --set set      # synthetic outcomes can never open M6: 1 = closed
step 5 backtest evaluate set --split test --backend mock --out out   # the sealed test is scored once
step 0 backtest selfcheck --n-pos 7 --n-neg 5 --worlds 200 --fpr-worlds 200 --seed 1

echo "# M5: memory, two runs, a dream pass, review"
printf '# Market notes\nPocket Bookkeeper (fixture) market notes, b2b saas smb finance: freelancers dread bookkeeping.\n' > seed.md
step 0 ingest --memory mem seed.md
step 0 run "$ROOT/fixtures/ideas/pocket-bookkeeper.md" --backend mock --memory mem --seed 1 --out runs
step 0 run "$ROOT/fixtures/ideas/pocket-bookkeeper.md" --backend mock --memory mem --seed 2 --out runs
step 0 dream --memory mem --backend mock --now 2026-12-15T00:00:00Z --out runs
step 0 proposals --memory mem
id=$(PYTHONPATH="$ROOT/src" "$PY" -c 'import sys; from ideasim.cli import main; sys.exit(main(sys.argv[1:]))' \
       proposals --memory mem 2>/dev/null | awk '/\[waiting\]/{print $1; exit}')
if [ -n "$id" ]; then step 0 approve --memory mem --now 2026-12-15T00:05:00Z "$id"; else echo "no waiting proposal"; fail=1; fi
step 0 proposals --memory mem --status applied

echo "# M4: read-only web UI on 127.0.0.1 over the runs above (token read from the file, never printed)"
PYTHONPATH="$ROOT/src" "$PY" - "$W/runs" <<'EOF' || fail=1
import sys, threading, urllib.request, urllib.error
from pathlib import Path
from ideasim import web
out = Path(sys.argv[1])
ready = threading.Event(); box = {}
def on_ready(srv): box["srv"] = srv; ready.set()
t = threading.Thread(target=web.serve, args=(out,), kwargs={"port": 0, "on_ready": on_ready}, daemon=True); t.start()
ready.wait(30); srv = box["srv"]; port = srv.server_address[1]
token = (out / web.TOKEN_FILE).read_text().strip()
def get(headers):
    req = urllib.request.Request(f"http://127.0.0.1:{port}/", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, b""
ok_code, body = get({"Authorization": f"Bearer {token}"})
bad_code, _ = get({})
print(f"GET / with the token: {ok_code}, {len(body)} bytes, lists a run: {b'run-' in body}")
print(f"GET / without it: {bad_code}")
srv.shutdown()
sys.exit(0 if ok_code == 200 and b"run-" in body and bad_code == 401 else 1)
EOF
echo "rc=$? (expected 0)"; echo

echo "# result: $([ $fail = 0 ] && echo 'every step exited as expected' || echo 'a step did not exit as expected')"
exit $fail
