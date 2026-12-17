# RELIABILITY.md

<!-- Template from ambition-verify. The routing table for repeats and the list of outcome misses [G-129] [G-130]. -->

## Routing table

Where a repeated finding or correction goes [G-129]:

| Seen | Readable from a diff? | Goes to |
|---|---|---|
| Once | either | One line in CLAUDE.md (tension T4) |
| Twice, owner correction | yes | A lint rule, test or script (tension T20) |
| In 2+ PRs, survived an adversarial disproof | yes | A REVIEW.md rule or check, in a PR a person approves, with an owner and a one-line why [G-246] |
| Any | no | Stays prose in CLAUDE.md or REVIEW.md |

## Outcome misses

One row per incident, revert or fix-forward, with the change that caused it and the check added [G-130]:

| Date | Kind (incident, revert, fix-forward) | Caused by (PR or commit) | Check added | Shown failing on old code? |
|---|---|---|---|---|

## Friction

Repeated friction from `/insights`, one line each, and what changed because of it [G-130].
