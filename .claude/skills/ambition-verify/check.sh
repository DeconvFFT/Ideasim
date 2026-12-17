#!/usr/bin/env bash
# ambition-verify setup check. Gap IDs (research/notes/GAP-LIST.md) in brackets.
#   check.sh                  confirm the setup is in place (PASS / WARN / FAIL lines)
#   check.sh --load           short form for the skill's load-time line; prints NOT_CONFIGURED when the block is missing; always exits 0 [G-357]
#   check.sh --ci             as the default, but fail closed: recommended pieces that are missing FAIL; "Verify: none yet" stays a WARN [G-125]
#   check.sh --run            also run the Verify command and save the log, exit code, commit and cloud flag [G-071] [G-072]
#   check.sh --run --baseline same, saved as the baseline before any change [G-048]
#   check.sh --diff [REF]     list files this branch (vs REF, default origin/HEAD) changes that are checks or rule files [G-116]
#   check.sh --is-frozen PATH print "frozen" or "not-frozen" for a repo path (used by the frozen-checks hook) [G-115]
#   check.sh --self           check the skill's own files: sizes, description length, templates [G-138] [G-135]
#   check.sh --doctor         also run `claude doctor` when the CLI is installed [G-260]
# Last line of the setup modes is "ambition-verify: PASS" or "ambition-verify: FAIL"; exit 0 on PASS, 1 on FAIL.
set -u
mode="${1:-}"
here="$(cd "$(dirname "$0")" && pwd)"

# Frozen paths: tests, lint and CI config, verify scripts, and every rule file [G-116].
FROZEN_RE='(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.[^/]*$|\.(test|spec)\.[^/]*$|(^|/)conftest\.py$|^\.github/|^\.claude/|^\.githooks/|^\.husky/|(^|/)(CLAUDE|AGENTS|REVIEW)\.md$|(^|/)CODEOWNERS$|(^|/)\.mcp\.json$|(^|/)\.pre-commit-config\.yaml$|(^|/)\.?eslint[^/]*$|(^|/)(ruff|clippy|rustfmt)\.toml$|(^|/)(pytest\.ini|tox\.ini|setup\.cfg)$|(^|/)(jest|vitest|playwright)\.config\.[^/]*$|(^|/)Makefile$|(^|/)(tools|scripts|bin)/(verify|check|smoke)[^/]*$'

if [ "$mode" = "--self" ]; then
  # Check the skill folder this script lives in, not a repo [G-138] [G-135] [G-141].
  cd "$here" || exit 1
  fail=0
  ok()  { echo "PASS $*"; }
  bad() { echo "FAIL $*"; fail=1; }
  n=$(wc -l < SKILL.md)
  if [ "$n" -lt 500 ]; then ok "SKILL.md is $n lines (limit 500)"; else bad "SKILL.md is $n lines (limit 500)"; fi
  for f in SKILL.md README.md TRACE.md reference/*.md templates/*.md templates/agents/*.md; do
    [ -f "$f" ] || continue
    c=$(wc -c < "$f")
    [ "$c" -lt 40000 ] || bad "$f is $c characters (limit 40,000)"
  done
  ok "every linked file is under 40,000 characters (unless listed above)"
  d=$(awk '/^---$/{n++; next} n==1 && /^(description|when_to_use):/{sub(/^[a-z_]+: */,""); printf "%s", $0}' SKILL.md | wc -c)
  if [ "$d" -le 1536 ]; then ok "description + when_to_use is $d characters (cap 1,536)"; else bad "description + when_to_use is $d characters (cap 1,536)"; fi
  for t in templates/verify-SKILL.md templates/REVIEW.md templates/NOTES.md templates/IMPOSSIBLE.md templates/pull_request_template.md \
           templates/steward-SKILL.md templates/patrol-routine.md templates/project-instructions.md templates/CLAUDE-block.md \
           templates/RELIABILITY.md templates/agents/disprover.md templates/claude/settings.json templates/claude/settings.optional.json \
           templates/hooks/frozen-checks.sh templates/hooks/verify-on-stop.sh templates/hooks/commit-msg \
           templates/hooks/compact-reinject.sh templates/hooks/skill-usage-log.sh evals/ambition-verify.md tests/test-check.sh tests/test-hooks.sh; do
    [ -f "$t" ] || bad "missing $t"
  done
  ok "templates, hooks, evals and tests present (unless listed above)"
  grep -q '^name: verify$' templates/verify-SKILL.md && ok "verify template is named exactly verify" || bad "verify template is not named exactly verify [G-051]"
  if grep -En '^[^#]*\bexit 1\b' templates/hooks/frozen-checks.sh templates/hooks/verify-on-stop.sh templates/hooks/compact-reinject.sh >/dev/null 2>&1; then
    bad "a Claude Code hook template uses exit 1, which does not block; use exit 2 [G-123]"
  else ok "hook templates block with exit 2 or JSON, never exit 1"; fi
  for s in check.sh templates/hooks/*.sh templates/hooks/commit-msg tests/*.sh; do bash -n "$s" || bad "syntax error in $s"; done
  ok "shell syntax checked"
  echo "ambition-verify self-check: $([ "$fail" = 0 ] && echo PASS || echo FAIL)"
  exit "$fail"
fi

root="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
cd "$root" || exit 1

# The Verify command: the CLAUDE.md line, or verify-command where CLAUDE.md has no room.
cmd=$(sed -n 's/^- Verify: `\([^`]*\)`.*/\1/p' CLAUDE.md 2>/dev/null | head -n 1)
vf=.claude/skills/ambition-verify/verify-command
[ -z "$cmd" ] && [ -f "$vf" ] && cmd=$(head -n 1 "$vf")
none=$(grep -c '^- Verify: none yet' CLAUDE.md 2>/dev/null)

# Scripts the Verify command names are frozen too.
verify_scripts() {
  for tok in $cmd; do
    tok=${tok#\(}; tok=${tok%\)}; tok=${tok%;}
    case "$tok" in */*|*.sh|*.py) [ -f "$tok" ] && echo "${tok#./}";; esac
  done
}
is_frozen() {
  p="${1#./}"
  case "$p" in /*) p="${p#"$root"/}";; esac
  if printf '%s\n' "$p" | grep -Eq "$FROZEN_RE"; then return 0; fi
  verify_scripts | grep -qxF "$p"
}

if [ "$mode" = "--is-frozen" ]; then
  [ -n "${2:-}" ] || { echo "usage: check.sh --is-frozen PATH" >&2; exit 2; }
  if is_frozen "$2"; then echo frozen; else echo not-frozen; fi
  exit 0
fi

fail=0
ci=0; [ "$mode" = "--ci" ] && ci=1
load=0; [ "$mode" = "--load" ] && load=1
ok()   { [ "$load" = 1 ] || echo "PASS $*"; }
bad()  { echo "FAIL $*"; fail=1; }
warn() { echo "WARN $*"; }
rec()  { if [ "$ci" = 1 ]; then bad "$*"; else warn "$*"; fi; }   # recommended piece: WARN locally, FAIL in CI [G-125]

if [ "$load" = 1 ] && ! grep -q 'ambition-verify' CLAUDE.md 2>/dev/null; then
  echo "NOT_CONFIGURED: CLAUDE.md has no ambition-verify block. Ask the owner for the repo's Verify command before planning, then add the block from templates/CLAUDE-block.md."
  exit 0
fi

if grep -q 'ambition-verify:begin' CLAUDE.md 2>/dev/null; then ok "CLAUDE.md has the ambition-verify block"
elif grep -q 'ambition-verify' CLAUDE.md 2>/dev/null; then ok "CLAUDE.md points to the ambition-verify skill (short form)"
else bad "CLAUDE.md lacks the ambition-verify block"; fi

# Claude Code reads AGENTS.md only when there is no CLAUDE.md, so with both, CLAUDE.md must import it [G-142].
if [ -f AGENTS.md ] && [ -f CLAUDE.md ]; then
  if grep -q '^@AGENTS.md' CLAUDE.md; then ok "CLAUDE.md imports AGENTS.md"
  else bad "AGENTS.md exists but CLAUDE.md does not import it (with a CLAUDE.md present, Claude Code reads only CLAUDE.md; add @AGENTS.md at the top)"; fi
fi

imp=""; for f in IMPOSSIBLE.md .claude/IMPOSSIBLE.md; do [ -f "$f" ] && { imp="$f"; break; }; done
if [ -n "$imp" ]; then ok "$imp present ($(grep -c '^### ' "$imp") entries)"
else bad "IMPOSSIBLE.md missing (root or .claude/)"; fi

pt=""; for f in .github/pull_request_template.md proposals/github/pull_request_template.md; do [ -f "$f" ] && { pt="$f"; break; }; done
if [ -n "$pt" ] && grep -q 'How to revert' "$pt"; then
  ok "PR template has How to revert ($pt)"
  miss=""
  for h in 'Not verified' 'How to stop' 'Limitations' 'Approach and trade-offs'; do grep -q "$h" "$pt" || miss="$miss, $h"; done
  [ -z "$miss" ] || rec "PR template is older than templates/pull_request_template.md; missing:${miss#,} [G-080] [G-330] [G-082] [G-113]"
else bad ".github/pull_request_template.md missing or lacks How to revert"; fi

if [ -n "$cmd" ]; then
  ok "verify command: $cmd"
  for tok in $cmd; do case "$tok" in tools/*|scripts/*|bin/*|./*) [ -e "${tok%;}" ] || warn "Verify names $tok, which does not exist";; esac; done
elif [ "${none:-0}" -gt 0 ]; then warn "no Verify command yet (CLAUDE.md says why); build one before feature work [G-375]"
else bad "CLAUDE.md names no Verify command"; fi
if [ "$load" = 1 ]; then [ -n "$cmd" ] && echo "Verify: $cmd" || echo "Verify: MISSING. Ask the owner for the Verify command before planning [G-357]."; fi

# The repo's verify skill, named exactly verify [G-051].
if grep -q '^name: verify$' .claude/skills/verify/SKILL.md 2>/dev/null; then ok "verify skill at .claude/skills/verify/SKILL.md"
else
  old=$(ls -d .claude/skills/verify-* 2>/dev/null | head -n 1)
  if [ -n "$old" ]; then rec "no .claude/skills/verify/SKILL.md named exactly verify; $old exists, rename it to verify [G-051]"
  else rec "no .claude/skills/verify/SKILL.md (start from templates/verify-SKILL.md) [G-051]"; fi
fi

[ -f REVIEW.md ] && ok "REVIEW.md at the root" || rec "no REVIEW.md at the root (templates/REVIEW.md) [G-088]"
if [ -f .claude/agents/disprover.md ]; then
  m=$(sed -n 's/^model: *//p' .claude/agents/disprover.md | head -n 1)
  case "$m" in claude-*) ok "disprover agent pins $m";; *) rec "disprover agent model is '${m:-unset}', not an exact model ID [G-382]";; esac
else rec "no .claude/agents/disprover.md (templates/agents/disprover.md) [G-109]"; fi
for a in .claude/agents/reviewer.md .claude/agents/judge.md; do
  [ -f "$a" ] || continue
  m=$(sed -n 's/^model: *//p' "$a" | head -n 1)
  case "$m" in claude-*) ;; *) warn "$a uses model '${m:-unset}', a family alias that can change verdicts with no PR; pin an exact model ID [G-382]";; esac
done

if grep -q '^# Compact instructions' CLAUDE.md 2>/dev/null; then ok "CLAUDE.md has Compact instructions"
else rec "CLAUDE.md has no '# Compact instructions' section [G-120]"; fi

# Hooks in .claude/settings.json: lint them, and make sure guards fail closed [G-260] [G-123] [G-262].
st=.claude/settings.json
if [ -f "$st" ]; then
  if command -v python3 >/dev/null 2>&1; then
    python3 -I -c 'import json,sys; json.load(open(sys.argv[1]))' "$st" 2>/dev/null || bad "$st is not valid JSON"
  fi
  if grep -Eq '"matcher"[[:space:]]*:[[:space:]]*\[' "$st"; then bad "$st has a matcher written as an array; use one string such as \"Write|Edit\" [G-260]"; fi
  if grep -Eo '"matcher"[[:space:]]*:[[:space:]]*"[^"]*"' "$st" | grep -Eq '"(bash|edit|write|read|multiedit|glob|grep|skill)([|"])'; then
    bad "$st has a lower-case tool name in a matcher; tool names are capitalised (Bash, Edit, Write) [G-260]"
  fi
  if grep -q '"command"' "$st" && ! grep -q '"hooks"' "$st"; then bad "$st has hook commands outside a \"hooks\" key [G-260]"; fi
  for s in $(grep -Eo '\.claude/hooks/[A-Za-z0-9._-]+' "$st" | sort -u); do
    [ -f "$s" ] || bad "$st runs $s, which does not exist"
  done
  if grep -q 'frozen-checks' "$st"; then
    grep -q '"onFailure"[[:space:]]*:[[:space:]]*"block"' "$st" && ok "frozen-checks hook is set to fail closed" \
      || rec "frozen-checks hook has no \"onFailure\": \"block\"; a broken hook would let edits through [G-262]"
  else rec "no frozen-checks PreToolUse hook in $st (templates/hooks/frozen-checks.sh) [G-115]"; fi
  if grep -q '"sandbox"' "$st" && grep -Eq '"enabled"[[:space:]]*:[[:space:]]*true' "$st" && ! grep -Eq '"failIfUnavailable"[[:space:]]*:[[:space:]]*true' "$st"; then
    warn "$st turns the sandbox on without failIfUnavailable: true; a failed start would leave Bash unsandboxed [G-263]"
  fi
  for hj in $(ls .claude/hooks/hooks.json "$HOME"/.claude/plugins/*/hooks/hooks.json 2>/dev/null); do
    for s in $(grep -Eo '\.claude/hooks/[A-Za-z0-9._-]+' "$st" | sort -u); do
      grep -q "$s" "$hj" && warn "$s is defined in both $st and $hj [G-260]"
    done
  done
else
  rec "no .claude/settings.json (templates/claude/settings.json) [G-115]"
fi
if ls .claude/hooks/*.sh >/dev/null 2>&1; then
  if grep -Eln '^[^#]*\bexit 1\b' .claude/hooks/*.sh 2>/dev/null | grep -q .; then
    warn "a script in .claude/hooks/ uses exit 1, which does not block in Claude Code; use exit 2 or deny JSON [G-123]: $(grep -Eln '^[^#]*\bexit 1\b' .claude/hooks/*.sh | tr '\n' ' ')"
  fi
fi

# Commit stamp gate [G-118].
hp=$(git config core.hooksPath 2>/dev/null || echo .git/hooks)
if grep -q 'Verified-by' "$hp/commit-msg" 2>/dev/null; then ok "commit-msg gate installed (mode: $(git config ambition-verify.gate 2>/dev/null || echo "${AMBITION_VERIFY_GATE:-observe}"))"
else warn "no commit-msg verification stamp gate (templates/hooks/commit-msg; start in observe mode) [G-118] [G-119]"; fi

if [ -f .gitignore ] && ! grep -q '\.claude/worktrees' .gitignore; then warn ".gitignore does not ignore .claude/worktrees/ [G-147]"; fi

# A personal copy of the skill, or a personal CLAUDE.md restating it, can override this repo's copy [G-258].
if [ -f "$HOME/.claude/skills/ambition-verify/SKILL.md" ] && [ -f .claude/skills/ambition-verify/SKILL.md ] \
   && ! cmp -s "$HOME/.claude/skills/ambition-verify/SKILL.md" .claude/skills/ambition-verify/SKILL.md; then
  warn "~/.claude/skills/ambition-verify differs from this repo's copy, and the personal skill wins [G-258]"
fi
grep -q 'ambition-verify' "$HOME/.claude/CLAUDE.md" 2>/dev/null && warn "~/.claude/CLAUDE.md also mentions ambition-verify; make sure it doesn't restate the block differently [G-258]"

if [ "$load" = 0 ] && [ "$ci" = 0 ]; then
  echo "NOTE this proves the files exist, not that a session loaded them; confirm with /context or /status [G-124]"
fi
if [ "$mode" = "--doctor" ]; then
  if command -v claude >/dev/null 2>&1; then
    if command -v timeout >/dev/null 2>&1; then timeout 60 claude doctor </dev/null; else claude doctor </dev/null; fi || warn "claude doctor reported a problem [G-260]"
  else warn "claude CLI not found; skipped claude doctor"; fi
fi

case "$mode" in
  --run)
    if [ -n "$cmd" ]; then
      repo=$(basename "$(dirname "$(cd "$(git rev-parse --git-common-dir 2>/dev/null || echo .git)" && pwd)")")
      ev="${TMPDIR:-/tmp}/ambition-verify/$repo/$(basename "$root")"; mkdir -p "$ev"   # one folder per worktree [G-071]
      kind=verify; [ "${2:-}" = "--baseline" ] && kind=baseline
      if [ -f "$ev/last.txt" ]; then echo "previous run: $(cat "$ev/last.txt")"; fi       # read the last result before re-running [G-071]
      log="$ev/$kind-$(date -u +%Y%m%dT%H%M%SZ).log"
      { echo "\$ $cmd"; echo "head: $(git rev-parse --short HEAD 2>/dev/null) branch: $(git branch --show-current 2>/dev/null)"
        echo "dirty files: $(git status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
        echo "cloud session: ${CLAUDE_CODE_REMOTE:-no}"; } >"$log"                         # [G-072]
      if [ -n "${AMBITION_VERIFY_TIMEOUT:-}" ] && command -v timeout >/dev/null 2>&1; then
        timeout "$AMBITION_VERIFY_TIMEOUT" bash -c "$cmd" >>"$log" 2>&1; rc=$?
      else bash -c "$cmd" >>"$log" 2>&1; rc=$?; fi
      echo "exit=$rc" >>"$log"
      tail -n 6 "$log" | sed 's/^/  | /'
      case "$rc" in
        0)   ok "$kind passed, evidence in $log"; res=PASS ;;
        124|137|143) bad "$kind gave no result (timed out or was killed, exit $rc); that counts as a fail [G-067]. Evidence in $log"; res=FAIL ;;
        *)   bad "$kind exited $rc, evidence in $log"; res=FAIL ;;
      esac
      echo "$res $kind exit=$rc head=$(git rev-parse --short HEAD 2>/dev/null) $(date -u +%Y-%m-%dT%H:%M:%SZ) $log" > "$ev/last.txt"
      echo "logs stay in $ev until the OS clears ${TMPDIR:-/tmp}; paste the tail into the PR now [G-071]"
    fi ;;
  --diff)
    ref="${2:-origin/HEAD}"
    if ! git rev-parse --verify -q "$ref" >/dev/null; then
      bad "cannot resolve $ref. If origin/HEAD is missing (single-branch or CI checkout): git fetch origin && git remote set-head origin --auto [G-320]"
    elif ! base=$(git merge-base "$ref" HEAD 2>/dev/null); then
      bad "cannot find a merge base with $ref; in a shallow clone run: git fetch --unshallow origin [G-320]"
    elif ! files=$(git diff --name-only "$base" HEAD 2>&1); then
      bad "git diff failed, so the list of edited checks is unknown, not empty [G-319]: $files"
    else
      edited=""
      while IFS= read -r f; do [ -n "$f" ] && is_frozen "$f" && edited="$edited$f
"; done <<EOF
$files
EOF
      if [ -n "$edited" ]; then
        echo "NOTE this branch edits checks or rule files; list them in the PR under 'Checks this PR edits' (rule files as dependency changes):"
        printf '%s' "$edited" | sed 's/^/  - /'
      else ok "this branch edits no checks or rule files"; fi
      weak=$(git diff "$base" HEAD -- '*settings*.json' 2>/dev/null | grep -E '^\+.*("disabled"|allowNestedUserNamespaces|allowAppleEvents|enableWeakerNestedSandbox|enableWeakerNetworkIsolation)' || true)
      [ -z "$weak" ] || bad "a committed settings file adds a weaker-isolation sandbox key [G-313]:
$weak"
    fi ;;
esac

if [ "$load" = 1 ]; then
  echo "ambition-verify: $([ "$fail" = 0 ] && echo PASS || echo FAIL) (load check)"
  exit 0
fi
echo "ambition-verify: $([ "$fail" = 0 ] && echo PASS || echo FAIL)"
exit "$fail"
