#!/usr/bin/env bash
# SessionStart hook with matcher "compact" (local sessions): after compaction, put the bar and the rules back in
# context [G-120]. SessionStart stdout is added to Claude's context. Copy to .claude/hooks/compact-reinject.sh.
cd "${CLAUDE_PROJECT_DIR:-$PWD}" 2>/dev/null || exit 0
echo "After compaction, ambition-verify rules still apply (re-injected by .claude/hooks/compact-reinject.sh):"
sed -n '/ambition-verify:begin/,/ambition-verify:end/p' CLAUDE.md 2>/dev/null | grep -v '^<!--'
for f in NOTES.md docs/*-notes.md; do
  [ -f "$f" ] || continue
  echo "--- $f (Goal and Status) ---"
  sed -n '/^## Goal/,/^## Decisions/p' "$f" | grep -v '^<!--' | head -n 40
done
echo "Reread CLAUDE.md and NOTES.md before you continue. Rounds without progress still count toward the 3-round stop."
exit 0
