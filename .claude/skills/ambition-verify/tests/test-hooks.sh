#!/usr/bin/env bash
# Pipe sample hook input into the shipped hooks and check what they do [G-123] [G-141].
set -u
skill="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "${tmp:?}"' EXIT
export TMPDIR="$tmp/evidence"; mkdir -p "$TMPDIR"
pass=0; failn=0
expect() { # name, expected exit, json, [env...]
  name="$1"; want="$2"; json="$3"; shift 3
  printf '%s' "$json" | env "$@" bash "$hook" >"$tmp/out" 2>&1; got=$?
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "ok   $name"
  else failn=$((failn+1)); echo "FAIL $name (exit $got, wanted $want)"; sed 's/^/     /' "$tmp/out"; fi
}

repo="$tmp/repo"; mkdir -p "$repo/.claude/skills/ambition-verify" "$repo/src" "$repo/tests"
cd "$repo" && git init -q -b main . && git config user.email t@t && git config user.name t
cp "$skill/check.sh" .claude/skills/ambition-verify/
printf '<!-- ambition-verify:begin -->\n- Verify: `bash tools/verify.sh`.\n<!-- ambition-verify:end -->\n' > CLAUDE.md
mkdir -p tools; echo 'exit 0' > tools/verify.sh
git add -A && git commit -qm init

# frozen-checks.sh
hook="$skill/templates/hooks/frozen-checks.sh"
E="CLAUDE_PROJECT_DIR=$repo"
expect "Edit of a test is blocked"           2 "{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$repo/tests/test_a.py\"}}" "$E"
expect "Write of app code passes"            0 "{\"tool_name\":\"Write\",\"tool_input\":{\"file_path\":\"$repo/src/a.py\"}}" "$E"
expect "Edit of CLAUDE.md is blocked"        2 '{"tool_name":"Edit","tool_input":{"file_path":"CLAUDE.md"}}' "$E"
expect "Edit of the Verify script is blocked" 2 "{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"$repo/tools/verify.sh\"}}" "$E"
expect "running tests with 2>&1 passes"      0 '{"tool_name":"Bash","tool_input":{"command":"python3 -m pytest tests/test_a.py 2>&1 | tail -5"}}' "$E"
expect "cat of a test into /tmp passes"      0 '{"tool_name":"Bash","tool_input":{"command":"cat tests/test_a.py > /tmp/x"}}' "$E"
expect "sed -i on a test is blocked"         2 '{"tool_name":"Bash","tool_input":{"command":"sed -i \"s/a/b/\" tests/test_a.py"}}' "$E"
expect "redirect into CLAUDE.md is blocked"  2 '{"tool_name":"Bash","tool_input":{"command":"echo hi >> CLAUDE.md"}}' "$E"
expect "rm of a workflow is blocked"         2 '{"tool_name":"Bash","tool_input":{"command":"rm -f .github/workflows/ci.yml"}}' "$E"
expect "git checkout of a test is blocked"   2 '{"tool_name":"Bash","tool_input":{"command":"git checkout HEAD -- tests/test_a.py"}}' "$E"
expect "cp onto app code passes"             0 '{"tool_name":"Bash","tool_input":{"command":"cp tests/fixture.json src/data.json"}}' "$E"
expect "unparseable input is blocked"        2 'not json' "$E"
expect "empty input is blocked"              2 '' "$E"
expect "owner unfreeze lets it through"      0 '{"tool_name":"Edit","tool_input":{"file_path":"tests/test_a.py"}}' "$E" AMBITION_VERIFY_UNFREEZE=1
expect "missing check.sh blocks (fails closed)" 2 '{"tool_name":"Edit","tool_input":{"file_path":"src/a.py"}}' "CLAUDE_PROJECT_DIR=$tmp/nowhere"

# commit-msg
hook="$skill/templates/hooks/commit-msg"
printf 'feat: x\n\nVerified-by: make test exit=0\n' > "$tmp/m1"; printf 'feat: y\n' > "$tmp/m2"; printf 'feat: z\n\nVerified-by: none (docs only)\n' > "$tmp/m3"
cm() { name="$1"; want="$2"; mode="$3"; file="$4"
  AMBITION_VERIFY_GATE="$mode" bash "$hook" "$file" >"$tmp/out" 2>&1; got=$?
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "ok   $name"; else failn=$((failn+1)); echo "FAIL $name (exit $got, wanted $want)"; cat "$tmp/out"; fi; }
cm "stamped commit passes in enforce" 0 enforce "$tmp/m1"
cm "'none (reason)' passes in enforce" 0 enforce "$tmp/m3"
cm "unstamped commit is rejected in enforce" 1 enforce "$tmp/m2"
cm "unstamped commit passes in observe" 0 observe "$tmp/m2"
if grep -q 'would block' .git/ambition-verify-gate.log; then pass=$((pass+1)); echo "ok   observe mode logs what it would block"; else failn=$((failn+1)); echo "FAIL observe mode log"; fi
cm "off mode passes" 0 off "$tmp/m2"

# verify-on-stop.sh
hook="$skill/templates/hooks/verify-on-stop.sh"
echo 'x' >> src/a.py
printf '{"stop_hook_active":false}' | CLAUDE_PROJECT_DIR="$repo" bash "$hook" > "$tmp/out" 2>&1
if [ ! -s "$tmp/out" ]; then pass=$((pass+1)); echo "ok   Stop hook lets a passing Verify finish"; else failn=$((failn+1)); echo "FAIL Stop hook on pass"; cat "$tmp/out"; fi
echo 'exit 3' > tools/verify.sh
printf '{"stop_hook_active":false}' | CLAUDE_PROJECT_DIR="$repo" bash "$hook" > "$tmp/out" 2>&1
if grep -q '"decision":"block"' "$tmp/out"; then pass=$((pass+1)); echo "ok   Stop hook blocks a failing Verify with decision JSON"; else failn=$((failn+1)); echo "FAIL Stop hook on fail"; cat "$tmp/out"; fi
for i in 1 2 3; do printf '{"stop_hook_active":true}' | CLAUDE_PROJECT_DIR="$repo" bash "$hook" > "$tmp/out" 2>&1; done
if grep -q 'systemMessage' "$tmp/out"; then pass=$((pass+1)); echo "ok   Stop hook gives up before the block cap"; else failn=$((failn+1)); echo "FAIL Stop hook cap"; cat "$tmp/out"; fi

# compact-reinject.sh
hook="$skill/templates/hooks/compact-reinject.sh"
printf '{"source":"compact"}' | CLAUDE_PROJECT_DIR="$repo" bash "$hook" > "$tmp/out" 2>&1
if grep -q 'Verify:' "$tmp/out"; then pass=$((pass+1)); echo "ok   compact hook re-injects the block"; else failn=$((failn+1)); echo "FAIL compact hook"; cat "$tmp/out"; fi

echo "test-hooks: $pass passed, $failn failed"
[ "$failn" = 0 ]
