# Tracking it (detail for SKILL.md §9)

Tags in square brackets are gap IDs from research/notes/GAP-LIST.md.

## The numbers

| Metric | Definition |
|---|---|
| Revert rate | Reverts per 1,000 merged changes, by month. Fix-forwards are counted separately [G-188] |
| Kill timeliness | The share of experiments that missed their threshold and were killed on time. A ratio, not a count, because a count rewards starting many experiments (tension T14) [G-008] |
| Real velocity | Agent outputs you would ship and stand by, next to raw throughput [G-190] |
| Inventory | Work that is done but not shipped, next to the revert rate [G-191] |
| Review precision | The share of review findings fixed versus dismissed as wrong [G-192] |
| Rounds to land | Review and fix rounds per merged PR (median and p95) and time to land, next to review recall, so convergence is measured [G-368] |
| Fix lifetime | Days a patch held before the same alert came back; a short one says redesign [G-193] |
| Cost | total_cost_usd or `/usage`, including idle loops and check-ins, next to throughput [G-197] |
| Success rate | Over every attempt, abandoned and killed ones included, with the cost of each, so negative results are reported and not only wins [G-283] |
| Time from evidence to decision | How long finished evidence waits for a keep or kill call [G-251] |

## The circuit breaker

Set a baseline and an alarm threshold for the revert rate and the target metric. When either crosses the alarm, stop raising the bar and strengthen the checks first. This is a manual circuit breaker until an automatic one exists [G-189]. Only when a goal is met, verified and the revert rate holds do you set the next rung [G-022].

## Reporting

- After a multi-PR goal, write a short post-mortem with before and after numbers against the goal [G-194].
- For a metric goal, schedule a regression check that opens a draft PR or asks; it never merges [G-195].
- The weekly routine (patrol-routine.md, weekly summary variant) reports the revert metric and alarm above, plus kills that ran past their date [G-198].
- When a kept change didn't improve the metric, the PR says so next to why it was kept [G-381].
