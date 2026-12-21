<!-- agent-skills:begin (Matt Pocock's skills, MIT, mattpocock/skills at 0cf239c, plus a coordinator agent) -->
## Agent skills
- Pick skills from `docs/agents/skills.md` (Matt Pocock's, pstack, this repo's). For skills the Skill tool won't run, read `.claude/skills/<name>/SKILL.md` and follow it. Stuck or unclear: follow its "When you are stuck or unclear" steps before asking.
- For any task with more than one step, or a vague ask, delegate to the `coordinator` agent (or follow `.claude/agents/coordinator.md` yourself). It keeps work on track to `docs/agents/north-star.md`.
- Issue tracker: local markdown in `.scratch/`. See `docs/agents/issue-tracker.md`.
- Triage labels: the five defaults. See `docs/agents/triage-labels.md`.
- Domain docs: single-context, `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
- Check the install: `bash docs/agents/check-skills.sh` ends with PASS.
<!-- agent-skills:end -->

<!-- session-playbook:begin (managed by session-setup; edit the skill, not this block) -->
## How to work here
- Owner: Saumya. A SessionStart hook injects the `session-playbook` core. Load the full skill before planning any build, research, hill climb, eval or formal work.
- Owner is sole author. Ask first (one batched question): PR, push or merge to main, installs, settings or CI, deletes, spend, anything public. The Bash guard enforces the parts a check can decide.
- Before work: restate the goal and problem in your own words plus a done-predicate that ends "proved empirically". Prototype instead of asking on reversible choices.
- Checks before prose: each correction becomes the highest check that would have caught it (architecture, types, lint, test). Run `ladder_audit.py` (in the skill) for the next gate.
- Done = the verify command passes and an artifact from the real user path is saved. The `verify-<app>` skill and its feature map say how to drive the app.
- Multi-stage pipelines are ICM workspaces (`icm_scaffold.py`). Live state: `notes/progress.md`, `notes/lessons.md`.
<!-- session-playbook:end -->

<!-- ambition-verify:begin (the full method is the ambition-verify skill) -->
## Ambition and proof
- Verify: `uv run --extra dev pytest -q`. Run it before you change anything and before you call anything done; it starts nothing, because the tests bring up their own loopback servers and temp folders. It includes the secret scan (tests/test_check_secrets.py).
- Session-start check: `bash .claude/skills/ambition-verify/check.sh` (`--run` runs Verify and saves evidence, `--run --baseline` records the starting value, `--diff <base>` lists checks this branch edits).
- Set the bar before you build: the 10x version of the ask, a metric with its baseline, a guard metric, a kill date, and what must not change. Load the `ambition-verify` skill for the full method.
- Proof is a command that ran on the final commit, not a confident reply. A change never edits the test, check or rule file that judges it; if one must change, name it in the PR and land it on its own.
- Stop after 3 rounds without progress on the same problem and bring the owner the evidence.
- No skips, sleeps or retries to quiet a flaky test.
- Git: work on your own branch off the default branch, one draft PR per task. Never push to main, force-push, merge or edit CI without asking. An agent never merges its own PR.
- Worktree setup: `uv sync --extra dev` (the worktree's own `.venv`). Each worktree uses its own `ideasim serve --port` (0 picks a free one), `--out` and `--memory` folders.
- A repeated correction becomes a check; a task the model can't do yet goes in `IMPOSSIBLE.md`. PRs fill in `.github/pull_request_template.md`.

# Compact instructions
When compacting, keep: the bar (ask, metric and baseline, guard metric, kill date, must not change), the Verify command and its last result, the round count for the 3-round stop, and open decisions. Then reread CLAUDE.md and NOTES.md.
<!-- ambition-verify:end -->

<!-- vocabulary-board:begin (from Olaf Bobryk's olafBobryk/skills, MIT, Dec 2026; the full method is the vocabulary-board skill) -->
- When a request about how something looks, moves or sounds is vague, or the user doesn't know what a part is called, load the `vocabulary-board` skill (.claude/skills/vocabulary-board/SKILL.md). It turns the task into an offline visual board of named parts plus a request for each. Save boards and glossaries in `docs/vocabulary/`. Codebase and domain terms go in a root GLOSSARY.md instead (the `domain-modeling` skill, if present).
- Verify the install: `node .claude/skills/vocabulary-board/scripts/check-board.mjs .claude/skills/vocabulary-board/examples/form-controls-board.html` ends with PASS.
<!-- vocabulary-board:end -->
<!-- pstack:begin (Lauren Tan's pstack, MIT, cursor/plugins at 21fd23b, copied unchanged into .claude/pstack/) -->
- For rigorous work (bug fix, feature, refactor, perf, investigation, design), read `.claude/pstack-overlay.md`, then follow pstack's `poteto-mode` (`.claude/pstack/skills/poteto-mode/SKILL.md`). The overlay's owner rules win over any pstack line.
- Verify the install: `(cd .claude/pstack && sha256sum -c --quiet ../pstack.sha256) && echo PASS` prints PASS.
<!-- pstack:end -->
