#!/usr/bin/env bash
# Tests for check.sh with pass and fail fixtures [G-141]. Run: bash tests/test-check.sh (from the skill folder or anywhere).
# Needs only bash, git and coreutils. Builds throwaway repos under a temp dir and deletes them at the end.
set -u
skill="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"; trap 'rm -rf "${tmp:?}"' EXIT
export TMPDIR="$tmp/evidence"; mkdir -p "$TMPDIR"
export HOME="$tmp/home"; mkdir -p "$HOME"
unset CLAUDE_PROJECT_DIR
pass=0; failn=0
t() { # name, expected exit, command...
  name="$1"; want="$2"; shift 2
  out=$("$@" 2>&1); got=$?
  if [ "$got" = "$want" ]; then pass=$((pass+1)); echo "ok   $name"
  else failn=$((failn+1)); echo "FAIL $name (exit $got, wanted $want)"; printf '%s\n' "$out" | sed 's/^/     /'; fi
}
has() { # name, pattern, command...
  name="$1"; pat="$2"; shift 2
  out=$("$@" 2>&1)
  if printf '%s' "$out" | grep -Eq "$pat"; then pass=$((pass+1)); echo "ok   $name"
  else failn=$((failn+1)); echo "FAIL $name (no /$pat/)"; printf '%s\n' "$out" | sed 's/^/     /'; fi
}

mkrepo() { # $1 = dir, $2 = verify command
  d="$1"; mkdir -p "$d"; cd "$d" || exit 1
  git init -q -b main . && git config user.email t@t && git config user.name t
  mkdir -p .claude/skills/ambition-verify .claude/skills/verify .claude/agents .claude/hooks .github src tests
  cp "$skill/check.sh" .claude/skills/ambition-verify/check.sh
  v=$(printf '%s' "$2" | sed 's/[&|\\]/\\&/g')
  sed "s|<command>|$v|" "$skill/templates/CLAUDE-block.md" | sed '/Template notes/d' > CLAUDE.md
  cp "$skill/templates/IMPOSSIBLE.md" IMPOSSIBLE.md
  cp "$skill/templates/pull_request_template.md" .github/pull_request_template.md
  cp "$skill/templates/REVIEW.md" REVIEW.md
  cp "$skill/templates/verify-SKILL.md" .claude/skills/verify/SKILL.md
  sed 's/^model: .*/model: claude-opus-5-5/' "$skill/templates/agents/disprover.md" > .claude/agents/disprover.md
  cp "$skill/templates/claude/settings.json" .claude/settings.json
  cp "$skill/templates/hooks/frozen-checks.sh" "$skill/templates/hooks/compact-reinject.sh" .claude/hooks/
  cp "$skill/templates/hooks/commit-msg" .git/hooks/commit-msg
  cp "$skill/templates/frozen-paths" .claude/frozen-paths
  printf '.claude/worktrees/\n' > .gitignore
  echo 'print(1)' > src/app.py; echo 'def test_x(): pass' > tests/test_x.py
  git add -A && git commit -qm init --no-verify
}

# 1. Full setup passes, and --ci passes too.
mkrepo "$tmp/good" "true"
t "full setup passes" 0 bash .claude/skills/ambition-verify/check.sh
t "full setup passes in --ci" 0 bash .claude/skills/ambition-verify/check.sh --ci
has "load mode prints the Verify command" '^Verify: true' bash .claude/skills/ambition-verify/check.sh --load
sed -i 's/^- Verify: `true`/- Verify: `true` (then see `NOTES.md`)/' CLAUDE.md
has "a second backtick span on the Verify line is not part of the command" '^Verify: true$' bash .claude/skills/ambition-verify/check.sh --load

# 2. --run saves evidence, records the cloud flag and a summary; --baseline names the log.
t "--run passes on a passing Verify" 0 bash .claude/skills/ambition-verify/check.sh --run
has "--run log records the cloud flag" 'cloud session: yes' sh -c 'CLAUDE_CODE_REMOTE=yes bash .claude/skills/ambition-verify/check.sh --run >/dev/null; cat "$(ls -t "$TMPDIR"/ambition-verify/good/good/verify-*.log | head -n 1)"'
has "--run reads the last result first" 'previous run: PASS' bash .claude/skills/ambition-verify/check.sh --run
has "--run --baseline writes a baseline log" 'baseline passed' bash .claude/skills/ambition-verify/check.sh --run --baseline

# 3. Frozen paths.
has "tests/ is frozen" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen tests/test_x.py
has "CLAUDE.md is frozen" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen CLAUDE.md
has ".claude/ is frozen" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen .claude/settings.json
has "src/ is not frozen" '^not-frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen src/app.py
has "latest_news.py is not frozen" '^not-frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen src/latest_news.py
for f in crates/server/src/tests.rs pkg/x_test.go src/a.spec.ts src/a.test.js spec/foo_spec.rb; do
  has "$f is frozen" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen "$f"
done
has "a file that only names tests is not frozen" '^not-frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen src/testsuite.rs
# The repo's own list in .claude/frozen-paths.
printf '# guard files\ntools/hooks/*.sh\nSCORECARD.md   # the scorecard\nengine/\n\n# src/app.py\n' > .claude/frozen-paths
has "a listed glob is frozen" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen tools/hooks/guard.sh
has "a listed file is frozen (trailing comment ignored)" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen SCORECARD.md
has "a listed folder is frozen" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen engine/gates.py
has "a commented-out line freezes nothing" '^not-frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen src/app.py
has "the setup check counts the listed paths" 'frozen-paths lists 3 extra' bash .claude/skills/ambition-verify/check.sh
rm .claude/frozen-paths
has "a missing list is a WARN" 'WARN no \.claude/frozen-paths' bash .claude/skills/ambition-verify/check.sh
t "a missing list doesn't fail --ci" 0 bash .claude/skills/ambition-verify/check.sh --ci
mkdir .claude/frozen-paths
t "an unreadable list makes --is-frozen exit 2 (fails closed)" 2 bash .claude/skills/ambition-verify/check.sh --is-frozen src/app.py
t "an unreadable list fails the setup check" 1 bash .claude/skills/ambition-verify/check.sh
rmdir .claude/frozen-paths; cp "$skill/templates/frozen-paths" .claude/frozen-paths
# Files that define the Verify command.
fz() { # name, verify command, path, expected answer
  mkrepo "$tmp/def-$(printf '%s' "$1" | tr -cd 'a-z0-9')" "$2"
  printf '[project]\nname = "x"\n' > pyproject.toml
  has "$1" "^$4\$" bash .claude/skills/ambition-verify/check.sh --is-frozen "$3"
}
fz "npm run freezes package.json" "npm run verify" package.json frozen
fz "pnpm test freezes package.json" "pnpm test" package.json frozen
fz "cd web && npm test freezes web/package.json" "cd web && npm test" web/package.json frozen
fz "npm --prefix web freezes web/package.json" "npm --prefix web run verify" web/package.json frozen
fz "make test freezes the Makefile" "make test && make lint" Makefile frozen
fz "make -C api freezes api/Makefile" "make -C api test" api/Makefile frozen
fz "just check freezes the justfile" "just check" justfile frozen
fz "uv run freezes pyproject.toml" "uv run --extra dev pytest -q" pyproject.toml frozen
fz "a plain Verify leaves package.json editable" "bash tools/verify.sh" package.json not-frozen
fz "pytest without pytest config leaves pyproject.toml editable" "python3 -m pytest -q" pyproject.toml not-frozen
printf '[tool.pytest.ini_options]\naddopts = "-q"\n' >> pyproject.toml
has "pytest with [tool.pytest] config freezes pyproject.toml" '^frozen$' bash .claude/skills/ambition-verify/check.sh --is-frozen pyproject.toml
has "the setup check names the frozen definer" 'define the Verify command are frozen: pyproject.toml' bash .claude/skills/ambition-verify/check.sh
cd "$tmp/good" || exit 1

# 4. --diff lists edited checks and fails on a broken diff or weaker sandbox key.
git checkout -qb feature; echo 'def test_y(): pass' >> tests/test_x.py; echo x >> src/app.py; git commit -qam edit --no-verify
has "--diff lists an edited test" '  - tests/test_x.py' bash .claude/skills/ambition-verify/check.sh --diff main
t "--diff fails on an unknown ref" 1 bash .claude/skills/ambition-verify/check.sh --diff no-such-ref
has "--diff names the origin/HEAD fix" 'set-head origin --auto' bash .claude/skills/ambition-verify/check.sh --diff
printf '{"sandbox":{"enableWeakerNetworkIsolation":true}}\n' > .claude/settings.local.json; git add -f .claude/settings.local.json; git commit -qm weak --no-verify
t "--diff fails on a weaker-isolation key" 1 bash .claude/skills/ambition-verify/check.sh --diff main
echo 'def test_z(): pass' >> tests/test_x.py
has "--diff says it reads commits only when the tree is dirty" 'reads commits only: 1 uncommitted' bash .claude/skills/ambition-verify/check.sh --diff main
git checkout -q -- tests/test_x.py
mkdir .claude/frozen-paths.d && rm -f .claude/frozen-paths && mv .claude/frozen-paths.d .claude/frozen-paths
t "--diff fails when the list can't be read" 1 bash .claude/skills/ambition-verify/check.sh --diff HEAD~1
rmdir .claude/frozen-paths; git checkout -q -- .claude/frozen-paths
git checkout -q main

# 5. Failing Verify, and a Verify that gives no result.
mkrepo "$tmp/redverify" "false"
t "--run fails on a failing Verify" 1 bash .claude/skills/ambition-verify/check.sh --run
mkrepo "$tmp/slow" "sleep 5"
has "a timed-out Verify counts as a fail" 'gave no result' env AMBITION_VERIFY_TIMEOUT=1 bash .claude/skills/ambition-verify/check.sh --run

# 6. Missing pieces fail.
mkrepo "$tmp/noblock" "true"; printf '# nothing\n' > CLAUDE.md
t "no CLAUDE.md block fails" 1 bash .claude/skills/ambition-verify/check.sh
has "load mode says NOT_CONFIGURED" 'NOT_CONFIGURED' bash .claude/skills/ambition-verify/check.sh --load
t "load mode never fails" 0 bash .claude/skills/ambition-verify/check.sh --load
mkrepo "$tmp/agents" "true"; echo '# agents' > AGENTS.md
has "AGENTS.md without import fails with the right reason" 'reads only CLAUDE.md' bash .claude/skills/ambition-verify/check.sh
mkrepo "$tmp/noimp" "true"; rm IMPOSSIBLE.md
t "missing IMPOSSIBLE.md fails" 1 bash .claude/skills/ambition-verify/check.sh
mkrepo "$tmp/noverifyskill" "true"; rm -r .claude/skills/verify; mkdir -p .claude/skills/verify-app
t "missing verify skill only warns locally" 0 bash .claude/skills/ambition-verify/check.sh
t "missing verify skill fails in --ci" 1 bash .claude/skills/ambition-verify/check.sh --ci
has "old verify-<app> name gets a rename hint" 'Rename the one that drives the app' bash .claude/skills/ambition-verify/check.sh
mkrepo "$tmp/myapp" "true"; rm -r .claude/skills/verify; mkdir -p .claude/skills/verify-and-stop .claude/skills/verify-myapp
has "rename hint lists every verify-* skill" 'Found: verify-and-stop verify-myapp\.' bash .claude/skills/ambition-verify/check.sh
has "rename hint names the skill that matches the repo, not the first one" 'verify-myapp matches the repo name' bash .claude/skills/ambition-verify/check.sh
rm -r .claude/skills/verify-myapp
has "with no name match, the hint doesn't guess" "Found: verify-and-stop\. Rename the one that drives the app to verify; check.sh can't tell" bash .claude/skills/ambition-verify/check.sh
mkrepo "$tmp/nonever" "true"; sed -i 's/^- Verify: .*/- Verify: none yet (no suite)./' CLAUDE.md
t "Verify: none yet is a WARN, even in --ci" 0 bash .claude/skills/ambition-verify/check.sh --ci
mkrepo "$tmp/badmatcher" "true"; sed -i 's/"matcher": "compact"/"matcher": ["compact"]/' .claude/settings.json
t "a matcher written as an array fails" 1 bash .claude/skills/ambition-verify/check.sh
mkrepo "$tmp/dispatch" "true"
python3 -I - <<'PY'
import json; p = ".claude/settings.json"; s = json.load(open(p))
s["hooks"]["PreToolUse"][0]["hooks"][0]["command"] = 'bash "$CLAUDE_PROJECT_DIR"/.claude/hooks/pre-tool.sh'
json.dump(s, open(p, "w"), indent=2)
PY
printf '#!/usr/bin/env bash\nin=$(cat)\nprintf "%%s" "$in" | bash "$CLAUDE_PROJECT_DIR"/.claude/hooks/frozen-checks.sh || exit 2\n' > .claude/hooks/pre-tool.sh
t "frozen-checks chained through one dispatcher passes in --ci" 0 bash .claude/skills/ambition-verify/check.sh --ci
has "the dispatcher is named" 'runs through the dispatcher \.claude/hooks/pre-tool\.sh' bash .claude/skills/ambition-verify/check.sh
printf '#!/usr/bin/env bash\nexit 0\n' > .claude/hooks/pre-tool.sh
t "a dispatcher that never calls frozen-checks fails in --ci" 1 bash .claude/skills/ambition-verify/check.sh --ci
mkrepo "$tmp/lowercase" "true"; sed -i 's/Write|Edit|MultiEdit|NotebookEdit|Bash/bash/' .claude/settings.json
t "a lower-case tool name in a matcher fails" 1 bash .claude/skills/ambition-verify/check.sh
mkrepo "$tmp/alias" "true"; sed -i 's/^model: .*/model: opus/' .claude/agents/disprover.md
t "a disprover on a family alias fails in --ci" 1 bash .claude/skills/ambition-verify/check.sh --ci
mkrepo "$tmp/collide" "true"; mkdir -p "$HOME/.claude/skills/ambition-verify"; echo different > "$HOME/.claude/skills/ambition-verify/SKILL.md"
cp "$skill/SKILL.md" .claude/skills/ambition-verify/SKILL.md
has "a differing personal copy warns" 'personal skill wins' bash .claude/skills/ambition-verify/check.sh
rm -rf "$HOME/.claude"

# 7. The skill's own files, and a broken copy of them.
t "check.sh --self passes on the skill folder" 0 bash "$skill/check.sh" --self
cp -r "$skill" "$tmp/badskill"; yes 'filler line' | head -n 600 >> "$tmp/badskill/SKILL.md"
t "check.sh --self fails on a 700-line SKILL.md" 1 bash "$tmp/badskill/check.sh" --self
cp -r "$skill" "$tmp/badhook"; echo 'exit 1' >> "$tmp/badhook/templates/hooks/frozen-checks.sh"
t "check.sh --self fails on a hook template that exits 1" 1 bash "$tmp/badhook/check.sh" --self
cp -r "$skill" "$tmp/badmodel"; printf '\nModel ID: <the model that wrote this>\n' >> "$tmp/badmodel/templates/pull_request_template.md"
t "check.sh --self fails when the PR template requires a model name" 1 bash "$tmp/badmodel/check.sh" --self
cp -r "$skill" "$tmp/badtrailer"; printf 'echo "Co-Authored-By: a model" >> "$1"\n' >> "$tmp/badtrailer/templates/hooks/commit-msg"
t "check.sh --self fails when the commit hook adds an AI trailer" 1 bash "$tmp/badtrailer/check.sh" --self
if python3 -c 'import pytest' 2>/dev/null; then
  mkdir -p "$tmp/scan/scripts" "$tmp/scan/tests"; cp "$skill/templates/check_secrets.py" "$tmp/scan/scripts/"; cp "$skill/templates/test_check_secrets.py" "$tmp/scan/tests/"
  t "the secret-scan template passes its own tests" 0 sh -c "cd '$tmp/scan' && git init -q . && python3 -m pytest -q -p no:cacheprovider tests/test_check_secrets.py"
else echo "skip secret-scan template tests (no pytest)"; fi
mkrepo "$tmp/repohook" "true"; printf '#!/bin/sh\nexit 1\n' > .claude/hooks/bad.sh
has "a repo hook that exits 1 is flagged" 'uses exit 1' bash .claude/skills/ambition-verify/check.sh

echo "test-check: $pass passed, $failn failed"
[ "$failn" = 0 ]
