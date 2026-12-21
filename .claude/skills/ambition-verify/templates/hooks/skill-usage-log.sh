#!/usr/bin/env bash
# PreToolUse hook with matcher "Skill" (local sessions): log which skills run, so undertriggering of ambition-verify
# shows up [G-127]. It only logs and always allows the call: a logging hook must never block work.
# The log lives outside the repo so it never dirties the working tree.
input=$(cat)
dir="${XDG_STATE_HOME:-$HOME/.local/state}/ambition-verify"
mkdir -p "$dir" 2>/dev/null || exit 0
# Log the tool input as given (it names the skill); field names can change between versions, so don't parse it.
skill=$(printf '%s' "$input" | tr '\n\t' '  ' | sed -n 's/.*"tool_input"[[:space:]]*:[[:space:]]*\({[^}]*}\).*/\1/p' | cut -c1-200)
printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$(basename "${CLAUDE_PROJECT_DIR:-$PWD}")" "${skill:-unknown}" >> "$dir/skill-usage.log"
exit 0
