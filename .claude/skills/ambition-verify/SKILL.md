---
name: ambition-verify
description: How to aim high and prove it in this repo. Load before planning any build, feature, fix, research or eval, before calling work done, and before opening a PR. Covers setting a 10x bar with a metric and a kill date, the divide-by-30 planning prompt, verification with saved evidence, frozen checks, the 3-round stop, review rules, flaky tests, turning misses into checks, and IMPOSSIBLE.md.
---

# Ambition and proof

The model is rarely what holds the work back. The bar is. Aim higher than feels reasonable, then add zeros only as fast as your checks can keep up.

Sources (read Dec 16, 2026): Addy Osmani, "How I use Claude Code to build apps" (X, 10 tips) and "Your Ambition is your Agent's Bottleneck"; claude.dev posts on verification (Nov 16), code review (Oct 15), Claude Code in the cloud and mods; Felix Rieseberg, "How to be more ambitious" and "Made by mechanical means"; Boris Cherny's Lean/TLA+ post; code.claude.com docs on best practices, /goal, workflows, Projects, permissions and worktrees.

## 1. Set the bar before you start

Write these down in the plan or the first reply, before any code:

1. **The ask, in the owner's words, and the 10x version of it.** Walk the ladder: what would 2x, 5x, 10x and 100x look like? Pick the highest rung your checks can still prove.
2. **The metric** that shows you reached it (a number a command prints, not an adjective).
3. **The kill date or kill line**: when, or at what result, you stop and report instead of pushing on.
4. **What must not change** (public behaviour, data, other people's files, the checks themselves).

For a big piece of work, run this prompt on the plan before building:

> Assume it's now 10x cheaper to build things, but we have the same review capacity. Divide each estimate by 30. What would have to be true to hit that, sorted into real constraints, inherited constraints and verification gaps? Which decisions are we debating that we should test instead, and what's the cheapest test, with success criteria and kill dates? What would we need to ship safely at this pace? What should we stop doing? Don't water the answer down to fit our current pace.

Then fix the verification gaps first, because they cap everything else.

## 2. Go deeper, not wider

Before acting, answer four questions and rewrite the task to ask for exactly that:

- What would a top professional in this field do here?
- What is the rawest source (the spec, the data, the code, the original paper), and have you read it?
- Which methods and instruments would they use (profiler, property tests, formal model, real device)?
- What independent evidence would confirm the result, judged by something other than the model that did the work?

Ask for actions, not roles: "measure p95 latency on the real endpoint" beats "act as a performance engineer".

## 3. Verification means running the change

- Every repo names one **Verify** command in CLAUDE.md. Run it before you call anything done. Keep its output with the exit code: `check.sh --run` saves it under `${TMPDIR:-/tmp}/ambition-verify/<repo>/`, outside the repo so the repo's own scanners never flag it. Quote the result in the PR under Testing.
- For user-facing changes, drive the real app (the repo's `verify-<app>` skill if it has one) and save a screenshot, transcript or response body.
- Reach for stronger checks where they pay: property tests (Hypothesis, fast-check, proptest) for round-trip, invariants, idempotency and equivalence; differential tests against a reference; a formal model (TLA+, Lean) for concurrency and protocols. Reproduce every counterexample in the real code, and fix it with a test that fails before and passes after.
- **A change never edits the check that judges it.** Tests, lint rules, CI files and verify scripts are frozen during the task. If one must change, say so in the PR under "Checks this PR edits", and prefer landing it as its own PR first. `check.sh --diff <base>` lists any such files.
- Cheap checks (tests, build, lint) run before a PR, every time.
- Cloud Project threads don't run repo hooks or permission rules. Anything that must always happen lives in CLAUDE.md, a skill, or CI.

## 4. The 3-round stop

If the same problem survives 3 rounds (3 fix attempts, or 3 review passes), stop. Write down what you tried, the evidence, and your best guess, and bring it to the owner. A fourth round rarely helps; a human usually does.

## 5. Review

- One reviewer with fresh context reads the diff, not a stack of reviewers. Give it the repo's REVIEW.md if there is one, and almost nothing else.
- Every finding names a file and line and says how it fails. Group the class of bug instead of listing each case. Cap nits.
- Every finding gets an answer: fixed (with the commit), or why not.
- Risk comes from what the change touches (data, auth, money, deploys, checks), not from who wrote it.
- When a review misses something, ask what the reviewer didn't have in front of it, and add that to CLAUDE.md, a skill, or a check.

## 6. Flaky tests

No skips, sleeps or retries to make a test pass. Find the root cause and fix it. If the test checks nothing useful, delete it and say why in the PR.

## 7. Misses become checks

- When a bug gets through, add the check that would have caught it and show it failing on the old code.
- When the owner corrects the same thing twice, it becomes a lint rule, test or script, not another line of prose.
- Prune: a rule that hasn't fired in months, or that a check now covers, gets deleted.

## 8. IMPOSSIBLE.md

When the model can't do a task yet, add an entry to IMPOSSIBLE.md: the date and model, the task in one line, the exact prompt (or a path to it), the context it had, and the check that failed with its output. When a new model ships, rerun the open entries. Move one to Done with the date when it passes.

## 9. Track it

Next to throughput, watch the revert rate, the time from evidence to decision, and how many kills happened on time. If the revert rate climbs, slow down and strengthen the checks before raising the bar again.

## 10. PRs and sessions

- PRs fill in `.github/pull_request_template.md`: Testing, Verified by, Risk, How to revert, Checks this PR edits. "Verified by: none" is allowed, but say why.
- One task per session. Commit as you go. Split parallel work by file.
- After compaction, reread CLAUDE.md and the repo's notes before continuing.
- A prompt you send more than twice belongs in a skill or a scheduled task.
