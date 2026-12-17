---
name: ambition-verify
description: Aim high and prove it in this repo. Load before planning any build, feature, fix, port, research or eval, before calling work done, and before opening or reviewing a PR. Covers the 10x bar (ladder, metric, guard metric, kill date), the divide-by-30 planning prompt, baseline and Verify runs with saved evidence, frozen checks, the 3-round stop, review and disproving findings, flaky tests, turning misses into checks, IMPOSSIBLE.md, and running parallel or unattended sessions.
when_to_use: Trigger phrases include "be ambitious", "10x this", "plan this", "is this done", "verify it", "prove it works", "open a PR", "review this PR", "why is this test flaky", "run this overnight". Not for quick questions that change no files and make no claims about the code.
allowed-tools: Bash(bash "${CLAUDE_SKILL_DIR}/check.sh" *)
---

# Ambition and proof

What usually holds the work back is the bar you set, more than the model. Aim higher than feels reasonable, then add zeros only as fast as your checks can keep up.

Setup check, run when this skill loads [G-357]:

!`bash "${CLAUDE_SKILL_DIR}/check.sh" --load`

If that says NOT_CONFIGURED or names no Verify command, ask the owner for the Verify command before planning [G-357].

**Hard rules** (no exceptions without the owner's word in this task): a change never edits the check that judges it; done means Verify ran on the final commit and its output is saved; no skips, sleeps or retries to make a test pass; stop after 3 rounds without progress; an agent never merges its own PR. Everything else here is a strong default for your judgement [G-037].

## 1. Set the bar before you start

Write these fields in the plan or first reply, before any code [G-380]:

1. **Ask**: the owner's words, why it matters in one line [G-020], and the 10x version. Walk the 2x/5x/10x/100x ladder, answering each rung's question, and pick the highest rung your checks can still prove [G-006].
2. **Metric**: a number a command prints, measuring the outcome, plus a **guard metric** for what must not change [G-058]. Record its value now (baseline) [G-048].
3. **Kill date**: dated before you start; the default outcome is kill [G-008].
4. **Must not change**: public behaviour, data, other people's files, the checks themselves; for a port, the contract old and new must both pass [G-343].
5. **Scope**: what's in, and where problems found outside it go [G-038].

For a roadmap, backlog or big piece of work, run Addy Osmani's full planning prompt (FIG 17) from reference/ambition.md, then act on each pile: start real constraints today, question inherited ones, and fix verification gaps first [G-001] [G-005]. Check the five walls and sort a batch by risk and how easy it is to verify (same file) [G-003] [G-004]. Divide your own and the model's estimates by 30 [G-007].

Example bar (one, on purpose):
> Ask: search feels slow; users abandon after 2 s. 10x: p95 under 150 ms on the production-sized fixture (today 1.4 s).
> Metric: `make bench-search` prints p95. Guard: `make test` green, result ranking unchanged on the 500-query golden set.
> Kill date: Dec 24. If p95 is still over 400 ms, stop and report what was learned.
> Must not change: the /search response schema, the index format on disk.
> Scope: query path only; indexing problems go to their own task.

## 2. Go deeper, not wider

Before acting, answer four questions and rewrite the task to ask for exactly that:

- What would a top professional in this field do here?
- What is the rawest source (spec, data, code, original paper), and have you read it [G-345]?
- Which methods and instruments would they use (profiler, property tests, formal model, real device)?
- What independent evidence would confirm the result, judged by something other than the model that did the work (tension T7)?

Name the bar, the evidence and the instruments, and leave the steps to the agent [G-014]. If the ask doesn't fit in a paragraph, interview the owner and write SPEC.md first [G-013]. Range comes in as one adversarial expert pass per field the work touches, not as extra scope [G-011]. More in reference/ambition.md.

## 3. Verification means running the change

- Every repo names one **Verify** command in CLAUDE.md. Run it before you change anything (`check.sh --run --baseline`) [G-048] and before you call anything done (`check.sh --run`). The log, exit code, commit and cloud flag are saved under `${TMPDIR:-/tmp}/ambition-verify/<repo>/<worktree>/`, outside the repo; quote the tail in the PR under Testing [G-071] [G-072].
- A check that gives no result (timeout, crash, cut-off output, failed search) is a fail [G-067] [G-325].
- Before trusting a new check, show it failing on a deliberately broken change [G-049]. If Verify is flaky or slow, fix that before feature work [G-050].
- Drive the real app with the repo's verify skill, `.claude/skills/verify/SKILL.md`, named exactly `verify` (template in templates/verify-SKILL.md) [G-051]. For a service, the evidence includes the DB rows and log lines, not only the response body [G-389].
- **Frozen checks.** Tests, lint rules, CI files, verify scripts and rule files (CLAUDE.md, REVIEW.md, CODEOWNERS, `.claude/`, `.github/`, git hooks, MCP config) are frozen during the task. So is the file that defines the Verify command (package.json for `npm run`, the Makefile, the justfile, pyproject.toml for `uv run`), and every glob in the repo's `.claude/frozen-paths` (its own guard files; templates/frozen-paths). If one must change, list it under "Checks this PR edits" and prefer landing it first as its own PR. `check.sh --diff <base>` lists them from the branch's commits; the PreToolUse hook in templates/hooks/frozen-checks.sh blocks edits to them [G-115] [G-116].
- A new finding counts only if it predicts on held-out data it wasn't built from [G-344].
- Must-happen steps live in CI, branch protection or deny rules; CLAUDE.md and this skill explain them (tension T12) [G-186]. Repository hooks do run in single-repository cloud sessions; only multi-repo Project threads skip them [G-128].
- Stronger checks (property, stateful, differential, formal, fuzzing), evidence rules and the driving order: reference/verification.md.

## 4. The 3-round stop

Count rounds without progress, not rounds of work (tension T2). Before a failed round counts, name the kind of miss [G-264]:

- Skipped a file, didn't run the tests, stopped partway: raise effort.
- Had full context and was still confidently wrong: switch to a stronger model, or ask the advisor (`/advisor opus`) [G-259].
- Neither: fix the input (vague goal, missing check, wrong scope) [G-009].

Change strategy before rounds 2 and 3 instead of repeating it [G-021]. If two corrections failed or the detour is too long to undo, discard, write down what you learned, and restart clean [G-162]. If the same problem survives 3 rounds, stop and bring the owner what you tried, the evidence and your best guess. Redesign requests and unresolved security issues go to the owner at once, without the count [G-352]. When the model first says impossible, say it's solvable and try once more before round 1 (tension T2).

## 5. Review

- One reviewer with fresh context reads the diff, with REVIEW.md (templates/REVIEW.md) and earlier findings but no author narrative (tensions T1, T6) [G-088].
- Every finding names a file and line, says how it fails, and is reproduced or sent to a fresh agent told to disprove it before it's reported [G-096]. The read-only disprover is templates/agents/disprover.md [G-109].
- Every finding gets one answer: fixed (with the commit) or why not [G-090].
- Risk comes from what the change touches, in three tiers: low merges on green; feel or UX gets a person trying it; data format or public contract gets a person reading the code [G-094].
- An agent never approves or merges its own PR; the person who prompted it owns it [G-092].
- More, including convergence, CODEOWNERS and reviewer evals: reference/review.md.

## 6. Flaky tests

Measure the failure rate first, find the root cause, prove the fix with repeated runs. One diagnostic re-run is allowed, but a pass on re-run never counts as green (tension T3) [G-086]. No skips, sleeps or retries to make a test pass. If the test checks nothing useful, delete it and say why. Protocol: reference/verification.md, "Flaky tests".

## 7. Misses become checks

- A bug that got through gets the check that would have caught it, shown failing on the old code.
- First correction: one line in CLAUDE.md. Second correction of the same thing: a lint rule, test or script (tensions T4, T20).
- After every manual nudge, ask "What was Claude missing?" and add it to the setup [G-241].
- Prune with evidence: a rule that hasn't fired, or that a check now covers, goes [G-132].
- Where rules live, hooks that fail closed (exit 2, never exit 1), the commit stamp and observe-first gates: reference/rules-and-hooks.md [G-262] [G-118] [G-119].

## 8. IMPOSSIBLE.md

When the model can't do a task yet, add an entry (templates/IMPOSSIBLE.md): the date, the exact model ID and effort, the task, the exact prompt, the context, and the failing check with its output [G-040]. Before blaming the model, rule out session state: `/model` and any fallback notice in the transcript, `/effort`, `/context` [G-321]. When a new model ships, rerun the open entries with a better input and a better check, delete instructions that only patched old-model weaknesses [G-040], and rerun one or two working-but-slow components with "rewrite this", measuring the result [G-041]. A routine does the rerun (templates/patrol-routine.md) [G-042].

## 9. Track it

Next to throughput, watch the revert rate (per 1,000 merged changes, monthly), the share of missed experiments killed on time, real velocity, cost and rounds to land. When the revert rate crosses its alarm, stop raising the bar and strengthen the checks [G-188] [G-189]. Definitions: reference/measurement.md.

## 10. PRs and sessions

- PRs fill in `.github/pull_request_template.md` (templates/pull_request_template.md). "Verified by: none" is allowed only with the reason and the missing access named [G-057].
- Name the model in a PR or commit only if the repo's owner wants it. This owner forbids model names in PR bodies and commits, and that rule overrides the optional "How it was built" record from the research [G-084]. The PR template and the commit stamp record the Verify result and its evidence; a model name goes in only when the owner opts in.
- One task per session, named after repo and task [G-152]. On long tasks keep NOTES.md (templates/NOTES.md) [G-183]. After compaction, reread CLAUDE.md and NOTES.md before continuing [G-120].
- Restate the hard rules in every subagent or thread prompt; subagents don't inherit this skill [G-146].
- At most four or five attended sessions at once; more work goes to routines [G-392].
- Destructive or irreversible steps: check, dry-run in a copy, and get the owner's go first [G-204] [G-206].
- Parallel work, cloud setup, unattended runs and routines: reference/sessions.md. Safety settings: reference/safety.md.

## Gotchas

One line per real trip [G-136]:

- The first version of this skill said Claude Code never reads AGENTS.md. It reads AGENTS.md only when no CLAUDE.md exists, so a repo with both still needs `@AGENTS.md` at the top of CLAUDE.md [G-142].
- It also said cloud threads never run repo hooks. Single-repository cloud sessions do; multi-repo Project threads don't [G-128].
- `check.sh --diff` used to print "edits no checks" when `git diff` itself failed; a failed listing is not an empty one [G-319].
- `origin/HEAD` is missing in single-branch and CI checkouts; run `git remote set-head origin --auto` after `git fetch origin` [G-320].
- aiengineerhq caps CLAUDE.md at 1,000 tokens, so its Verify command lives in `.claude/skills/ambition-verify/verify-command`. Anything else the compact hook should re-inject goes in `repo-block.md` beside it.
- localgranola's CI blocks agent branches from `.claude/` and `.github/`; files there are the owner's to add.
- A CI run that never started (for example, Actions stopped for billing) is not a pass [G-067].
- `check.sh --diff` reads commits only; before the first commit it says nothing about your edits, so commit and run it again.
- The frozen set used to miss repo guard files (`tools/hooks/*.sh`, a scorecard, a rules ledger), `package.json` behind `npm run verify`, and Rust `tests.rs` modules. List a repo's own guard files in `.claude/frozen-paths`.
- check.sh used to suggest renaming the alphabetically first `verify-*` skill (verify-and-stop, a workflow skill). It now lists them all and names one only when it matches the repo.
- A repo with only a pointer in CLAUDE.md got nothing back from the compact hook; it now falls back to `repo-block.md`, `verify-command` and the IMPOSSIBLE.md and NOTES.md pointers.

Detail: reference/ambition.md, reference/verification.md, reference/review.md, reference/rules-and-hooks.md, reference/sessions.md, reference/measurement.md, reference/safety.md, reference/skill-upkeep.md. Sources and the gap each line applies: TRACE.md.
