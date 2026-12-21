# REVIEW.md

<!-- Template from ambition-verify. Commit at the root of the default branch; local /code-review and the reviewer agent read it [G-088]. Each rule below carries an owner and a one-line why [G-246]. -->

## What counts as a failure

<!-- Owner: <name>. Why: <one line>. -->
A change fails review when it can break behaviour a user, caller or stored record depends on, weakens a check, or leaks a secret. Name the real failure path; a finding that only adds complexity, with no failure named, isn't one [G-102].

## Severity

- **Important**: a real failure path today, or a frozen check edited. Blocks the PR [G-091].
- **Nit**: style or clarity. At most <3> per review; the rest are dropped [G-088].
- **Pre-existing**: a bug in code this PR didn't change. Reported, never blocking; an important one gets its own task [G-091].

Read the diff together with the code around it, and rank findings by severity [G-091].

## Risk tiers

Start strict; loosen a tier only with evidence (reverts, review precision) [G-369].

- Low: merge on green.
- Feel or UX: a person tries it.
- Data format or public contract: a person reads the code.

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

- CLAUDE.md lines this change makes stale, or that the code now breaks [G-366].

## Skip

<!-- Paths not to review, with the why: generated files, vendored code, lockfiles. -->
- <path>

## Don't report

- Hypothetical failures with no path from real input [G-102].
- Findings you couldn't reproduce or that a disprover refuted [G-088].
