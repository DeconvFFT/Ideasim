<!-- ambition-verify:begin (the full method is the ambition-verify skill) -->
## Ambition and proof
- Verify: `<command>`. Run it before you change anything and before you call anything done; it starts the services it needs.
- Session-start check: `bash .claude/skills/ambition-verify/check.sh` (`--run` runs Verify and saves evidence, `--run --baseline` records the starting value, `--diff <base>` lists checks this branch edits).
- Set the bar before you build: the 10x version of the ask, a metric with its baseline, a guard metric, a kill date, and what must not change. Load the `ambition-verify` skill for the full method.
- Proof is a command that ran on the final commit, not a confident reply. A change never edits the test, check or rule file that judges it; if one must change, name it in the PR and land it on its own.
- Stop after 3 rounds without progress on the same problem and bring the owner the evidence.
- No skips, sleeps or retries to quiet a flaky test.
- Git: work on your own branch off the default branch, one draft PR per task. Never push to main, force-push, merge or edit CI without asking. An agent never merges its own PR.
- Worktree setup: `<one command>`. Each worktree uses its own PORT and database.
- A repeated correction becomes a check; a task the model can't do yet goes in `IMPOSSIBLE.md`. PRs fill in `.github/pull_request_template.md`.

# Compact instructions
When compacting, keep: the bar (ask, metric and baseline, guard metric, kill date, must not change), the Verify command and its last result, the round count for the 3-round stop, and open decisions. Then reread CLAUDE.md and NOTES.md.
<!-- ambition-verify:end -->
<!-- Template notes, delete when installing: this block goes in project-root CLAUDE.md, never a nested CLAUDE.md or a path-scoped rule [G-184]. Git policy line [G-153]. Worktree line [G-147] [G-148]. Verify line [G-064] [G-048]. Compact instructions [G-120]. Keep the whole CLAUDE.md under 200 lines of things Claude can't find by itself [G-185]. If the repo has AGENTS.md, put @AGENTS.md on the first line: Claude Code reads AGENTS.md only when there is no CLAUDE.md [G-142]. -->
