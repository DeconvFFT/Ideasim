#!/usr/bin/env bash
# PreToolUse guard for Write|Edit|MultiEdit|NotebookEdit|Bash: a change never edits the check that judges it [G-115] [G-116].
# Copy to .claude/hooks/frozen-checks.sh, chmod +x, and register it with "onFailure": "block" (templates/claude/settings.json).
# Fails closed: anything it can't parse or can't check is denied with exit 2. Never exit 1, which Claude Code treats
# as a non-blocking error and lets the tool run [G-123] [G-262].
# What is frozen comes from check.sh --is-frozen: the built-in set, the files that define the Verify command, and the
# repo's own globs in .claude/frozen-paths. This hook also checks that list itself, so an unreadable list blocks.
# Repos whose settings validator allows one script per event can call this from their dispatcher; the dispatcher
# must pass exit 2 and the stderr text through.
# The owner unfreezes for one session by starting Claude Code with AMBITION_VERIFY_UNFREEZE=1 in the environment.
# Text matching on Bash commands is a reminder, not a wall; CI and branch protection are the real block (tension T11).

deny() { echo "Blocked by ambition-verify frozen-checks: $*" >&2; exit 2; }

[ "${AMBITION_VERIFY_UNFREEZE:-}" = 1 ] && exit 0

input=$(cat) || deny "could not read the hook input"
[ -n "$input" ] || deny "empty hook input"

field() { # first string value of a JSON key, unescaped enough for paths and commands
  printf '%s' "$input" | tr '\n' ' ' | sed -n "s/.*\"$1\"[[:space:]]*:[[:space:]]*\"\(\([^\"\\\\]\|\\\\.\)*\)\".*/\1/p" | head -n 1 | sed 's/\\"/"/g; s/\\\\/\\/g'
}

tool=$(field tool_name)
[ -n "$tool" ] || deny "no tool_name in the hook input"
proj="${CLAUDE_PROJECT_DIR:-$(field cwd)}"
[ -n "$proj" ] || deny "no project directory"
chk="$proj/.claude/skills/ambition-verify/check.sh"
[ -f "$chk" ] || deny "$chk is missing, so frozen paths can't be checked; restore it or ask the owner to remove this hook"
list="$proj/.claude/frozen-paths"
if [ -e "$list" ] && { [ ! -f "$list" ] || [ ! -r "$list" ]; }; then
  deny "$list exists but can't be read, so frozen paths can't be checked; ask the owner to fix it"
fi

frozen() { # $1 = path; prints the repo path if frozen
  p="$1"; case "$p" in "$proj"/*) p="${p#"$proj"/}";; esac
  r=$(CLAUDE_PROJECT_DIR="$proj" bash "$chk" --is-frozen "$p" 2>/dev/null) || deny "check.sh --is-frozen failed for $p"
  case "$r" in frozen) echo "$p";; not-frozen) ;; *) deny "unexpected answer from check.sh --is-frozen for $p: $r";; esac
}

why="it is a test, check, CI file, verify script, rule file, the file that defines the Verify command, or listed in .claude/frozen-paths. If the change truly needs it, stop and ask the owner; the edit then goes in its own PR or under 'Checks this PR edits'."

# Write targets of a shell command, one per line: the file after > or >>, tee's files, the operands of
# sed -i / perl -i / rm / truncate / mv, the destination of cp / install / ln, and git checkout / restore / rm / mv paths.
# Reads (cat, pytest, grep, 2>&1) are not targets.
bash_targets() {
  printf '%s\n' "$1" \
  | sed -E 's/[0-9]*>&[0-9-]+//g; s/&>/ > /g; s/>>/ @APPEND@ /g; s/>/ > /g; s/@APPEND@/>>/g; s/(\|\||&&|[;|&()])/\n/g' \
  | awk '
    { n = 0
      for (i = 1; i <= NF; i++) { t = $i; gsub(/^["\047]|["\047]$/, "", t); w[++n] = t }
      for (i = 1; i < n; i++) if (w[i] == ">" || w[i] == ">>") print w[i+1]
      k = 1
      while (k <= n && (w[k] ~ /=/ || w[k] == "sudo" || w[k] == "env" || w[k] == "command")) k++
      cmd = w[k]; sub(/.*\//, "", cmd); inplace = 0
      for (i = k + 1; i <= n; i++) if (w[i] ~ /^-i/ || w[i] ~ /^--in-place/) inplace = 1
      if (cmd == "tee" || cmd == "rm" || cmd == "truncate" || cmd == "mv" || ((cmd == "sed" || cmd == "perl") && inplace))
        for (i = k + 1; i <= n; i++) { if (w[i] == ">" || w[i] == ">>") break; if (w[i] !~ /^-/) print w[i] }
      if (cmd == "cp" || cmd == "install" || cmd == "ln") {
        last = ""
        for (i = k + 1; i <= n; i++) { if (w[i] == ">" || w[i] == ">>") break; if (w[i] !~ /^-/) last = w[i] }
        if (last != "") print last
      }
      if (cmd == "git" && (w[k+1] == "checkout" || w[k+1] == "restore" || w[k+1] == "rm" || w[k+1] == "mv"))
        for (i = k + 2; i <= n; i++) if (w[i] !~ /^-/ && w[i] != "HEAD") print w[i]
      split("", w)
    }'
}

case "$tool" in
  Write|Edit|MultiEdit|NotebookEdit)
    path=$(field file_path); [ -n "$path" ] || path=$(field notebook_path)
    [ -n "$path" ] || deny "no file path in the $tool input"
    hit=$(frozen "$path") || exit 2
    [ -z "$hit" ] || deny "$hit is frozen during this task: $why"
    ;;
  Bash)
    c=$(field command)
    [ -n "$c" ] || deny "no command in the Bash input"
    targets=$(bash_targets "$c") || deny "could not parse the Bash command"
    while IFS= read -r tok; do
      [ -n "$tok" ] || continue
      hit=$(frozen "$tok") || exit 2
      [ -z "$hit" ] || deny "this command writes to $hit, which is frozen during this task: $why"
    done <<< "$targets"
    ;;
esac
exit 0
