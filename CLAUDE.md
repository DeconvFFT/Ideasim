<!-- agent-skills:begin (Matt Pocock's skills, MIT, mattpocock/skills at 0cf239c, plus a coordinator agent) -->
## Agent skills
- Pick skills from `docs/agents/skills.md` (Matt Pocock's, pstack, this repo's). For skills the Skill tool won't run, read `.claude/skills/<name>/SKILL.md` and follow it. Stuck or unclear: follow its "When you are stuck or unclear" steps before asking.
- For any task with more than one step, or a vague ask, delegate to the `coordinator` agent (or follow `.claude/agents/coordinator.md` yourself). It keeps work on track to `docs/agents/north-star.md`.
- Issue tracker: local markdown in `.scratch/`. See `docs/agents/issue-tracker.md`.
- Triage labels: the five defaults. See `docs/agents/triage-labels.md`.
- Domain docs: single-context, `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.
- Before you hand over any work, follow `.claude/skills/self-check/SKILL.md`: one look for a small fix, the Verify command for code, a fresh reviewer for anything people will see.
- Check the install: `bash docs/agents/check-skills.sh` ends with PASS.
<!-- agent-skills:end -->

<!-- session-playbook:begin (managed by session-setup; edit the skill, not this block) -->
## Never again: building before researching
On December 22, 2026 the owner rejected three demos in a row: a new film, a 3D town and a web page. None started from proper research on what real firms do, and the owner was never shown the idea before it was built. The owner marked this as negative behaviour. For anything creative, visual, product or vague (a demo, video, page, name, feature idea), in this order:
1. **Research first, with a swarm.** Send parallel research agents to find what real firms do for this exact thing and what ideas exist. Open the real examples (watch the video, use the product). If they can't be opened, say so and fix that first.
2. **Bring 2 or 3 ideas before building.** Say each in a line or two, name the real example it comes from, and recommend one. Build nothing until the owner picks. This beats "prototype instead of asking" and "never block on the owner".
3. **Build only what was picked.** Don't change the kind of thing (video, page, game) without asking.
4. **One "this isn't it" means stop.** Write back what the owner wanted next to what you built, then go back to step 1. Never answer a rejection with another new concept.
## How to work here
- Owner: Saumya. A SessionStart hook injects the `session-playbook` core. Load the full skill before planning any build, research, hill climb, eval or formal work.
- Owner is sole author. Ask first (one batched question): PR, push or merge to main, installs, settings or CI, deletes, spend, anything public. The Bash guard enforces the parts a check can decide.
- Before work: restate the goal and problem in your own words plus a done-predicate that ends "proved empirically". Prototype instead of asking on reversible choices.
- Checks before prose: each correction becomes the highest check that would have caught it (architecture, types, lint, test). Run `ladder_audit.py` (in the skill) for the next gate.
- Done = the verify command passes and an artifact from the real user path is saved. The `verify-<app>` skill and its feature map say how to drive the app.
- Multi-stage pipelines are ICM workspaces (`icm_scaffold.py`). Live state: `notes/progress.md`, `notes/lessons.md`.
<!-- session-playbook:end -->

<!-- ambition-verify:begin (from Addy Osmani's and Felix Rieseberg's posts, Dec 2026; the full method is the ambition-verify skill) -->
## Ambition and proof
- Verify: `bash scripts/check.sh`. Run it before you call anything done. It byte-compiles, then runs the full suite in .venv. Not uv run --extra dev, which syncs .venv to pyproject and uninstalls the scorer's torch stack.
- Session-start check: `bash .claude/skills/ambition-verify/check.sh` (add `--run` to run Verify and save evidence, `--diff <base>` to list checks this branch edits).
- Set the bar before you build: the 10x version of the ask, the metric that shows it, a kill date, and what must not change. For a big ask, divide the estimate by 30 and sort what's in the way into real constraints, inherited habits and missing checks. Load the `ambition-verify` skill for the full method.
- Before acting, ask what a top expert would do and what the rawest source is, then do that.
- Proof is a command that ran, not a confident reply. A change never edits the test or check that judges it; if one must change, name it in the PR and land it on its own.
- After 3 failed rounds on the same problem (fixes or reviews), stop and bring the owner the evidence.
- No skips, sleeps or retries to quiet a flaky test: fix the cause, or delete the test and say why.
- A miss becomes a check: when a bug gets through or the owner corrects the same thing twice, add the test, lint or script that would have caught it. A task the model can't do yet goes in `IMPOSSIBLE.md` with the prompt and the failing check, to rerun on the next model.
- PRs fill in `.github/pull_request_template.md` (Testing, Verified by, Risk, How to revert). After compaction, reread this file before you continue.
<!-- ambition-verify:end -->

<!-- vocabulary-board:begin (from Olaf Bobryk's olafBobryk/skills, MIT, Dec 2026; the full method is the vocabulary-board skill) -->
- When a request about how something looks, moves or sounds is vague, or the user doesn't know what a part is called, load the `vocabulary-board` skill (.claude/skills/vocabulary-board/SKILL.md). It turns the task into an offline visual board of named parts plus a request for each. Save boards and glossaries in `docs/vocabulary/`. Codebase and domain terms go in a root GLOSSARY.md instead (the `domain-modeling` skill, if present).
- Verify the install: `node .claude/skills/vocabulary-board/scripts/check-board.mjs .claude/skills/vocabulary-board/examples/form-controls-board.html` ends with PASS.
<!-- vocabulary-board:end -->
<!-- pstack:begin (Lauren Tan's pstack, MIT, cursor/plugins at 21fd23b, copied unchanged into .claude/pstack/) -->
- For rigorous work (bug fix, feature, refactor, perf, investigation, design), read `.claude/pstack-overlay.md`, then follow pstack's `poteto-mode` (`.claude/pstack/skills/poteto-mode/SKILL.md`). The overlay's owner rules win over any pstack line.
- Verify the install: `(cd .claude/pstack && sha256sum -c --quiet ../pstack.sha256) && echo PASS` prints PASS.
<!-- pstack:end -->
