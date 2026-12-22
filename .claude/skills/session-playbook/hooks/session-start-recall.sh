#!/usr/bin/env bash
# SessionStart hook: re-inject the playbook core plus this repo's live notes.
# Each part is capped so the whole stays under ~9.5 KB (stable prefix first, volatile last).
set -u
SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="${CLAUDE_PROJECT_DIR:-$PWD}"
cap() { head -c "$1"; }

{
echo "## Session playbook (always on). Full skill: $SKILL_DIR/SKILL.md"
# Core = sections 0-3 of SKILL.md (owner rules, intent, inverse pyramid, verification).
awk '/^## 0\./{p=1} /^## 4\./{p=0} p' "$SKILL_DIR/SKILL.md" | cap 5200
echo
echo "Methods on demand (read when the task needs one): verification, correct, prose-audit, determinism-ladder, formal-verification, research, hill-climb, swarm, icm, routines, context-and-tokens -> $SKILL_DIR/reference/<name>.md"

for f in notes/owner-rules.md notes/lessons.md; do
  if [ -f "$ROOT/$f" ]; then
    echo; echo "## $f (head)"; head -n 40 "$ROOT/$f" | cap 1500
  fi
done
if [ -f "$ROOT/notes/progress.md" ]; then
  echo; echo "## notes/progress.md (last entries)"; tail -n 25 "$ROOT/notes/progress.md" | cap 1500
fi
} | head -c 9400   # hard cap on the whole injection
exit 0
