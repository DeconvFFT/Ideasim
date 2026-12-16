<!-- session-playbook:begin (managed by session-setup; edit the skill, not this block) -->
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
