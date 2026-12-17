# North star

What every task in this repo should move forward. The coordinator agent and `skills.md` send you here.

- Source: `PLAN.md`. Read it in full before a big change; it wins over this summary.
- Status: Partly unclear: the owner's SPEC is kept outside this public repo. PLAN.md's done-predicate is what this repo can check.

## The goal, as the source puts it

> Source of truth: the owner's SPEC (kept outside this public repo). Mode: build, quality bar: every milestone gated by red-green tests that can fail; no skipped or weakened tests; mocks only for Claude/cloud calls.

The milestones M0 to M5 under "Done-predicate" in PLAN.md are the north star you can test. Real backtest runs need the owner's go.

## How to use it

- Before a task, write one line on how it moves this goal. If it doesn't, say so and do the smallest version that meets the ask.
- The owner rules and the Verify command in `CLAUDE.md` come first.
- If the goal is unclear or a request pulls against it, keep going on the reversible parts and bring the owner one batched question with your recommended answer.
