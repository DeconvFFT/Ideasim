#!/usr/bin/env bash
# SessionStart hook with matcher "compact" (local sessions): after compaction, put the bar and the rules back in
# context [G-120]. SessionStart stdout is added to Claude's context. Copy to .claude/hooks/compact-reinject.sh.
# Prints the CLAUDE.md ambition-verify block. A repo with only a short pointer in CLAUDE.md (for example one with a
# size cap) gets .claude/skills/ambition-verify/repo-block.md if present, else the Verify command (CLAUDE.md line or
# verify-command file), the core rules and the CLAUDE.md "# Compact instructions" section. Then pointers to
# IMPOSSIBLE.md and NOTES.md.
cd "${CLAUDE_PROJECT_DIR:-$PWD}" 2>/dev/null || exit 0
skill=.claude/skills/ambition-verify
echo "After compaction, ambition-verify rules still apply (re-injected by .claude/hooks/compact-reinject.sh):"
block=$(sed -n '/ambition-verify:begin/,/ambition-verify:end/p' CLAUDE.md 2>/dev/null | grep -v '^<!--')
if [ -n "$block" ]; then
  printf '%s\n' "$block"
elif [ -f "$skill/repo-block.md" ]; then
  grep -v '^<!--' "$skill/repo-block.md"
else
  v=$(sed -n 's/^- Verify: `\([^`]*\)`.*/\1/p' CLAUDE.md 2>/dev/null | head -n 1)
  [ -z "$v" ] && [ -f "$skill/verify-command" ] && v=$(head -n 1 "$skill/verify-command")
  echo "- Verify: \`${v:-not set; ask the owner before you plan}\`. Run it before you change anything and before you call anything done (bash $skill/check.sh --run)."
  echo "- A change never edits the test, check or rule file that judges it. Stop after 3 rounds without progress and bring the owner the evidence."
  echo "- Load the ambition-verify skill for the full method."
  awk '/^# Compact instructions/{f=1; print; next} f && /^#{1,2} /{exit} f' CLAUDE.md 2>/dev/null
fi
for f in IMPOSSIBLE.md .claude/IMPOSSIBLE.md; do
  [ -f "$f" ] && { echo "- Tasks the model can't do yet: $f."; break; }
done
notes=0
for f in NOTES.md docs/*-notes.md; do
  [ -f "$f" ] || continue
  notes=1
  echo "--- $f (Goal and Status) ---"
  sed -n '/^## Goal/,/^## Decisions/p' "$f" | grep -v '^<!--' | head -n 40
done
[ "$notes" = 1 ] || echo "- No NOTES.md yet; on a long task, start one from $skill/templates/NOTES.md."
echo "Reread CLAUDE.md and NOTES.md before you continue. Rounds without progress still count toward the 3-round stop."
exit 0
