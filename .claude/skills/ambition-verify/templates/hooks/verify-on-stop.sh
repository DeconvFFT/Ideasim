#!/usr/bin/env bash
# Optional local Stop hook: run Verify when Claude tries to finish, and send it back on failure [G-117].
# Copy to .claude/hooks/verify-on-stop.sh and register it under "Stop" (templates/claude/settings.optional.json).
# Claude Code ends the turn after 8 consecutive Stop-hook continuations (CLAUDE_CODE_STOP_HOOK_BLOCK_CAP), so this
# hook blocks at most AMBITION_VERIFY_STOP_BLOCKS times in a row (default 3) and then lets Claude stop and report.
# It blocks with decision JSON on stdout and exit 0, not exit 2, because exit 2 on Stop turns non-blocking when
# stderr happens to contain "No such file" (as test output often does) [G-123].
input=$(cat)
proj="${CLAUDE_PROJECT_DIR:-$PWD}"
cd "$proj" || exit 0
chk=.claude/skills/ambition-verify/check.sh
[ -f "$chk" ] || { printf '{"decision":"block","reason":"%s"}\n' "Verify-on-stop hook: $chk is missing, so Verify could not run. Say so in your report instead of calling the work done."; exit 0; }
state="${TMPDIR:-/tmp}/ambition-verify/stop-blocks-$(printf '%s' "$proj" | cksum | cut -d' ' -f1)"
mkdir -p "$(dirname "$state")"
active=$(printf '%s' "$input" | grep -Eo '"stop_hook_active"[[:space:]]*:[[:space:]]*(true|false)' | grep -Eo '(true|false)$')
[ "$active" = true ] || echo 0 > "$state"
n=$(cat "$state" 2>/dev/null || echo 0)
# Nothing changed since the last passing run on this commit: let Claude stop.
head=$(git rev-parse --short HEAD 2>/dev/null)
last=$(cat "${TMPDIR:-/tmp}"/ambition-verify/*/"$(basename "$proj")"/last.txt 2>/dev/null | head -n 1)
if [ -z "$(git status --porcelain 2>/dev/null)" ] && printf '%s' "$last" | grep -q "^PASS .*head=$head "; then exit 0; fi
out=$(bash "$chk" --run 2>&1)
# Judge the Verify run itself, not the setup lines check.sh also prints.
if printf '%s\n' "$out" | grep -q '^PASS verify passed, evidence in'; then echo 0 > "$state"; exit 0; fi
if [ "$n" -ge "${AMBITION_VERIFY_STOP_BLOCKS:-3}" ]; then
  echo 0 > "$state"
  printf '{"systemMessage":"%s"}\n' "Verify still fails after ${n} tries; report the failure and the evidence to the owner instead of calling the work done."
  exit 0
fi
echo $((n + 1)) > "$state"
log=$(printf '%s\n' "$out" | sed -n 's/.*evidence in \(.*\.log\).*/\1/p' | tail -n 1 | sed 's/["\\]/_/g')
printf '{"decision":"block","reason":"%s"}\n' "Verify failed (check.sh --run). Read the log at ${log:-the path check.sh printed}, fix the cause, and finish only when Verify passes, or stop and report the failure with its evidence."
exit 0
