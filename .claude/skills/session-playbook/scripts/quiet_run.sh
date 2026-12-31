#!/usr/bin/env bash
# Run a command, keep the full log in a file, print only a short summary.
# Usage: quiet_run.sh <logfile> <command...>
set -u
log="$1"; shift
mkdir -p "$(dirname "$log")"
start=$(date +%s)
"$@" >"$log" 2>&1; rc=$?
dur=$(( $(date +%s) - start ))
if [ $rc -eq 0 ]; then echo "PASS (${dur}s) - full log: $log"; tail -n 3 "$log"
else echo "FAIL rc=$rc (${dur}s) - full log: $log"; grep -nEi 'error|fail|assert|traceback' "$log" | tail -n 20; tail -n 15 "$log"; fi
exit $rc
