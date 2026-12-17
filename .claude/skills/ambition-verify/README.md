# ambition-verify

A repo skill that makes Claude sessions aim higher and prove their work by default. It turns Addy Osmani's Dec 2026 posts on ambition and verification, Felix Rieseberg's posts, Boris Cherny's Lean/TLA+ thread and the Claude Code docs they link into rules, templates, hooks and a setup check. Every instruction traces to a gap in the Dec 17 research (research/notes/GAP-LIST.md); TRACE.md maps each gap ID to the line that applies it.

## What's here

- `SKILL.md`: the method in ten short sections, with hard rules marked. Detail lives in `reference/`.
- `reference/`: ambition (ladder, full FIG 17 planning prompt, walls, backlog sort), verification (baseline, evidence, stronger checks, flaky tests), review, rules and hooks, sessions, measurement, safety, and skill upkeep.
- `check.sh`: the setup check. `--run` runs Verify and keeps the log outside the repo, `--run --baseline` records the starting value, `--diff <base>` lists checks and rule files a branch edits, `--ci` fails closed, `--load` is the short form the skill runs when it loads, `--self` checks the skill folder itself.
- `templates/`: the PR template, IMPOSSIBLE.md, NOTES.md, REVIEW.md, RELIABILITY.md, the verify skill, the steward skill, patrol routines, project instructions, the CLAUDE.md block, the disprover agent, `.claude/settings.json` (recommended and optional), five hooks, `frozen-paths` (the repo's own frozen list) and a stdlib secret scan with its tests (`check_secrets.py`, `test_check_secrets.py`).
- `tests/`: `test-check.sh` (pass and fail fixtures for check.sh) and `test-hooks.sh` (sample JSON piped into each hook). Both must pass before a change ships [G-141].
- `evals/ambition-verify.md`: trigger prompts with a held-out split, and a with/without-skill comparison [G-134] [G-135].

## Add it to a repo

Change one repo first, watch a few sessions, then roll out to the rest (tension T17) [G-140].

1. Copy `SKILL.md`, `check.sh`, `reference/`, `templates/`, `tests/` and `evals/` to `.claude/skills/ambition-verify/`, and run `chmod +x` on `check.sh`.
2. Copy `templates/IMPOSSIBLE.md` to the repo root, `templates/pull_request_template.md` to `.github/`, `templates/REVIEW.md` to the root, and `templates/agents/disprover.md` to `.claude/agents/` with an exact model ID.
3. Write `.claude/skills/verify/SKILL.md` from `templates/verify-SKILL.md`. The folder and name are exactly `verify`; rename an existing `verify-<app>` skill [G-051].
4. Add `templates/CLAUDE-block.md` to the end of project-root CLAUDE.md with the repo's real Verify command [G-184]. Read the rest of CLAUDE.md for instructions that clash with the skill and resolve them [G-144]. If the repo has AGENTS.md, keep `@AGENTS.md` on the first line of CLAUDE.md: Claude Code reads AGENTS.md by itself only when no CLAUDE.md exists, so with both files the import is what brings AGENTS.md in [G-142].
5. Merge `templates/claude/settings.json` into `.claude/settings.json`, and copy `templates/hooks/frozen-checks.sh` and `compact-reinject.sh` to `.claude/hooks/` [G-115] [G-120]. If the repo's settings validator allows only one script per event, chain frozen-checks through the existing dispatcher (reference/rules-and-hooks.md, "Merging the settings template"). Copy `templates/frozen-paths` to `.claude/frozen-paths` and list the repo's own guard files in it. If the repo has no secret scan, add `templates/check_secrets.py` and its test to the Verify command [G-207]. The optional hooks are in `templates/claude/settings.optional.json` (Verify on Stop [G-117], a formatter on PostToolUse where the repo has one [G-121], the skill-use log [G-127], a notification [G-196]).
6. Install the commit stamp: copy `templates/hooks/commit-msg` to `.git/hooks/` in observe mode (`git config ambition-verify.gate observe`) [G-118] [G-119].
7. Run `bash .claude/skills/ambition-verify/check.sh`. The last line must read `ambition-verify: PASS`. Then run `/doctor` and `/doctor prompt-audit` to rightsize CLAUDE.md [G-143], and confirm in a session that CLAUDE.md, the skill and settings loaded (`/context`, `/status`), since check.sh only proves the files exist [G-124]. Keep CLAUDE.md under 200 lines of things Claude can't find by itself [G-185].

Don't put `check.sh --run` in a SessionStart hook: command hooks are cancelled at their timeout (600 seconds by default), and a full Verify can take longer [G-122].

## Cloud sessions

Repository hooks load in single-repository cloud sessions; multi-repo Project threads skip repo hooks and can skip skills [G-128]. So commit the config under `.claude/`, enable the skill on the account, and keep the must-follow rules in CLAUDE.md too [G-157]. Give every repo used from the cloud a setup script (under about 5 minutes) or a SessionStart hook gated on `CLAUDE_CODE_REMOTE` that makes Verify runnable there, and confirm once that Verify runs in a cloud session [G-065].

Unattended runs (`claude -p` loops, routines, cloud threads): a run that ends with text but no Verify output is a report, not done. Send at most two or three automatic continuations naming the open items, then bring the evidence to the owner; never mark done while a command or subagent it started is still running [G-266].

## Hooks that fail closed

A hook that errors is skipped and the action runs [G-262]. Checklist for any hook that guards a rule [G-123]:

- Command type, deterministic, script under `.claude/hooks/`, reads `cwd` and paths from the JSON input.
- Block with exit 2 or deny JSON, never exit 1. Set `"onFailure": "block"` on PreToolUse guards.
- Deny when the input can't be parsed; write deny text Claude can act on.
- Cover Bash rewrites and skill shell commands, not only Edit and Write.
- Test by piping sample JSON into the script (`tests/test-hooks.sh`). If a hook shows in `/hooks` but doesn't fire, run `claude --debug`.
- Keep the real block in CI or branch protection; text matching is a reminder.

## Protect main (owner steps in GitHub settings)

For every repo [G-199]: a branch rule on the default branch that the agent's identity can't bypass, required status checks (including `check.sh --ci`), a required human approval, require conversation resolution so an unanswered review thread blocks the merge [G-239], and dismiss stale approvals when new commits land, so an approval covers one commit [G-367]. Put always-a-person paths (auth, billing, CI, release workflows, installers) in CODEOWNERS [G-093]. Merge only on green.

## Machine setup (once per machine, in user settings)

- Lock out bypassPermissions for unattended or receiving sessions with `permissions.disableBypassPermissionsMode: "disable"` [G-203].
- Use the standard sandbox profile from reference/safety.md, with `sandbox.failIfUnavailable: true`, and prove it with the two-command probe; `/status` must not show "Sandbox not running" [G-208] [G-263].
- Before installing a mod or plugin, run `claude plugin validate`, read its hooks and calls, and confirm the security-default guard is loaded [G-209].
- Optional for long tasks: the built-in "You should know" mod (v2.1.287 or later) runs a tool-less side agent that flags a trade-off Claude chose without saying so, or a result that may be off; each check costs several thousand tokens [G-309].
- In CI or single-branch checkouts, `origin/HEAD` may be missing: `git fetch origin && git remote set-head origin --auto`, and `git fetch --unshallow origin` when a merge base needs history [G-320].

## Later: one plugin instead of 12 copies

Ship ambition-verify (its SessionStart check, the verify skill, the disprover agent and the templates) as a plugin in a private marketplace, validated with `claude plugin validate` [G-139]. Until then, `research/REPO-PLAN.md` lists where each repo keeps its copy and how to sync it.

## Where it's installed (Dec 16, 2026)

aiengineerhq, easerdr, fini-ai, ideasim, jobautoapply, jobsearch-engine, jobsearch-goral, jobsearch-saumya, localgranola, portfoliov2, pptmaker and protocolai. Exceptions: aiengineerhq has a short pointer instead of the block (its CLAUDE.md has a 1,000-token limit), its Verify command in `verify-command` and IMPOSSIBLE.md under `.claude/`; localgranola's CI blocks agent branches from `.claude/` and `.github/`, so the skill files there are the owner's to add; grokbot-backup is skipped because `backup/sync.sh` overwrites it.
