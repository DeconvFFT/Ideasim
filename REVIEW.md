# REVIEW.md

<!-- From the ambition-verify skill's template. Local /code-review, the reviewer agent and the disprover agent read it [G-088]. Each rule below carries an owner and a one-line why [G-246]. -->

## What counts as a failure

<!-- Owner: Saumya. Why: Idea Sim is a public repo that spends the owner's Claude subscription and keeps persona and memory data on one machine. -->
A change fails review when it can break behaviour a user, caller or stored record depends on, weakens a check, or leaks a secret. Name the real failure path; a finding that only adds complexity, with no failure named, isn't one [G-102].

In this repo that also covers, per PLAN.md and the owner decisions in notes/progress.md:

- Private material in a tracked file: the SPEC, research, seeds, memory, runs or anything `.gitignore` keeps out. Owner: Saumya. Why: the repo is public.
- A model call that skips the gateway, a new egress destination past the guard in `src/ideasim/egress.py`, or a role that loses its pinned model. Owner: Saumya. Why: persona text stays on this machine, and every call is priced and capped.
- A weaker budget cap, cost log or redaction in `src/ideasim/gateway.py`, including tokens spent but not billed. Owner: Saumya. Why: the budget is the only stop on subscription spend.
- A broken memory-store rule: a note without evidence, MEMORY.md over 200 lines or 25 KB, injected seed text reaching MEMORY.md, or a dream delete, edit or promotion that skips review. Owner: Saumya. Why: these are the M1 and M5 done-predicates.
- A skipped, weakened or deleted test, or a mock of anything other than Claude or a cloud call. Owner: Saumya. Why: PLAN.md's quality bar.
- An AGPL or GPL dependency. Owner: Saumya. Why: `tests/test_licences.py` gates it, and the M0 done-predicate requires none.

## Severity

- **Important**: a real failure path today, or a frozen check edited. Blocks the PR [G-091].
- **Nit**: style or clarity. At most 3 per review; the rest are dropped [G-088].
- **Pre-existing**: a bug in code this PR didn't change. Reported, never blocking; an important one gets its own task [G-091].

Read the diff together with the code around it, and rank findings by severity [G-091].

## Risk tiers

Start strict; loosen a tier only with evidence (reverts, review precision) [G-369].

- Low: merge on green. Notes, docs, rule-file wording.
- Feel or UX: a person tries it. Report wording, the web UI's pages, CLI messages.
- Data format or public contract: a person reads the code. The gateway, cost log and recordings, the backtest set, split and ledger, the memory store and dream ledger, the judge, and the egress guard.

## Each finding

```
ID: <stable id, e.g. R-<pr>-<n>>
Severity: Important | Nit | Pre-existing
Where: <file>:<line>
How it fails: <input or step, and what goes wrong>
Why this was flagged: <the rule or evidence>
Verification: <the file:line checked, and the failing test or command that reproduces it, or "disprover could not refute">
```
[G-331] [G-088]

## Also flag

- CLAUDE.md or PLAN.md lines this change makes stale, or that the code now breaks [G-366].

## Skip

- `.claude/pstack/`: vendored from Lauren Tan's pstack and pinned by `.claude/pstack.sha256`; review changes upstream. Owner: Saumya.
- `.claude/skills/session-playbook/`: managed by session-setup; review changes in that skill. Owner: Saumya.
- `.claude/skills/vocabulary-board/upstream/`: the upstream copy kept for comparison. Owner: Saumya.
- `notes/*.json`: measurement outputs written by `scripts/control_*.py`; review the script that wrote them. Owner: Saumya.
- `.venv/`, `.pytest_cache/`, `.hypothesis/`, `__pycache__/`, `runs/`: generated and gitignored.

## Don't report

- Hypothetical failures with no path from real input [G-102].
- Findings you couldn't reproduce or that a disprover refuted [G-088].
