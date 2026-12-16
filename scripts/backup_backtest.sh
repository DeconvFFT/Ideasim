#!/usr/bin/env bash
# Copy private/backtest into a clone of the owner's private repository (DeconvFFT/ideasim-private), commit, push.
# It never deletes from the backup: a lost private/ (a reclaimed container) must not empty it.
# usage: bash scripts/backup_backtest.sh <clone of the private repository> [commit message]
set -euo pipefail
src="$(cd "$(dirname "$0")/.." && pwd)/private/backtest"
dest=${1:?usage: scripts/backup_backtest.sh <clone of the private repository> [commit message]}
msg=${2:-"Back up the backtest store"}
[ -d "$src" ] || { echo "backup: $src does not exist, nothing to back up" >&2; exit 1; }
git -C "$dest" rev-parse --git-dir >/dev/null
mkdir -p "$dest/backtest"
cp -a "$src/." "$dest/backtest/"
git -C "$dest" add backtest
if git -C "$dest" diff --cached --quiet; then
  echo "backup: nothing new"
  exit 0
fi
git -C "$dest" commit -q -m "$msg"
git -C "$dest" -c push.negotiate=true push -q origin HEAD:main
echo "backup: pushed $(git -C "$dest" rev-parse --short HEAD)"
