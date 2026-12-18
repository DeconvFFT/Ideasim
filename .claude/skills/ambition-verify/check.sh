#!/usr/bin/env bash
# ambition-verify session-start check.
#   check.sh            confirm the setup is in place (prints PASS/FAIL lines)
#   check.sh --run      also run the repo's Verify command and save its output with the exit code
#                       (outside the repo, in ${TMPDIR:-/tmp}/ambition-verify/<repo>/, so the repo's own scanners never see it)
#   check.sh --diff REF list files in this branch (vs REF) that are checks: tests, CI, lint config, verify scripts
# Last line is always "ambition-verify: PASS" or "ambition-verify: FAIL". Exit 0 on PASS, 1 on FAIL.
set -u
root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$root" || exit 1
fail=0
ok()  { echo "PASS $*"; }
bad() { echo "FAIL $*"; fail=1; }

if grep -q 'ambition-verify:begin' CLAUDE.md 2>/dev/null; then ok "CLAUDE.md has the ambition-verify block"
elif grep -q 'ambition-verify' CLAUDE.md 2>/dev/null; then ok "CLAUDE.md points to the ambition-verify skill (short form)"
else bad "CLAUDE.md lacks the ambition-verify block"; fi

if [ -f AGENTS.md ]; then
  if grep -q '^@AGENTS.md' CLAUDE.md 2>/dev/null; then ok "CLAUDE.md imports AGENTS.md"
  else bad "AGENTS.md exists but CLAUDE.md does not import it (Claude Code does not read AGENTS.md by itself)"; fi
fi

imp=""; for f in IMPOSSIBLE.md .claude/IMPOSSIBLE.md; do [ -f "$f" ] && { imp="$f"; break; }; done
if [ -n "$imp" ]; then ok "$imp present ($(grep -c '^### ' "$imp") entries)"
else bad "IMPOSSIBLE.md missing (root or .claude/)"; fi

if grep -q 'How to revert' .github/pull_request_template.md 2>/dev/null; then ok "PR template has Testing, Risk and How to revert"
elif grep -q 'How to revert' proposals/github/pull_request_template.md 2>/dev/null; then ok "PR template proposed in proposals/github/ (not applied yet)"
else bad ".github/pull_request_template.md missing or lacks How to revert"; fi

cmd=$(sed -n 's/^- Verify: `\(.*\)`.*/\1/p' CLAUDE.md 2>/dev/null | head -n 1)
vf=.claude/skills/ambition-verify/verify-command   # used where CLAUDE.md has no room for a Verify line
[ -z "$cmd" ] && [ -f "$vf" ] && cmd=$(head -n 1 "$vf")
none=$(grep -c '^- Verify: none yet' CLAUDE.md 2>/dev/null)
if [ -n "$cmd" ]; then ok "verify command: $cmd"
elif [ "${none:-0}" -gt 0 ]; then ok "no verify command yet (CLAUDE.md says why)"
else bad "CLAUDE.md names no Verify command"; fi

case "${1:-}" in
  --run)
    if [ -n "$cmd" ]; then
      ev="${TMPDIR:-/tmp}/ambition-verify/$(basename "$root")"; mkdir -p "$ev"
      log="$ev/verify-$(date -u +%Y%m%dT%H%M%SZ).log"
      { echo "\$ $cmd"; echo "head: $(git rev-parse --short HEAD 2>/dev/null)"; } >"$log"
      bash -c "$cmd" >>"$log" 2>&1; rc=$?
      echo "exit=$rc" >>"$log"
      tail -n 4 "$log" | sed 's/^/  | /'
      if [ "$rc" = 0 ]; then ok "verify passed, evidence in $log"; else bad "verify exited $rc, evidence in $log"; fi
    fi ;;
  --diff)
    ref="${2:-origin/HEAD}"
    base=$(git merge-base "$ref" HEAD 2>/dev/null) || { bad "cannot find merge base with $ref"; base=""; }
    if [ -n "$base" ]; then
      edited=$(git diff --name-only "$base" HEAD | grep -E '(^|/)(tests?|__tests__|spec)/|(_test|\.test|\.spec|test_)[^/]*$|^\.github/|(^|/)(verify|check)[^/]*$|eslint|ruff|pytest\.ini|jest\.config|clippy|Makefile$|\.claude/(settings|skills/ambition-verify)' || true)
      if [ -n "$edited" ]; then echo "NOTE this branch edits checks; name them in the PR under 'Checks this PR edits':"; echo "$edited" | sed 's/^/  - /'
      else ok "this branch edits no checks"; fi
    fi ;;
esac

echo "ambition-verify: $([ "$fail" = 0 ] && echo PASS || echo FAIL)"
exit "$fail"
