# Routines and gardening

Source: poteto, "Every team needs a gardener", "samwise, the gardener bot for your codebase", "tibot, the read-only mention monitor", "A guide to high quality bots and managing a bot team", "Why volume matters". URLs in `sources.md`.

## Gardening pass

Keeps the codebase one agents can copy safely. Read-only by default, output is a digest:
- `scripts/ladder_audit.py <repo> --baseline notes/garden-baseline.json`: layers present, next cheapest gate, and the change in suppression counts (`eslint-disable`, `noqa`, `type: ignore`, `ts-ignore`, `ts-expect-error`) and agent-facing prose bytes since the last run. A rising count is a weed.
- `scripts/verify_skill_lint.py <repo>`: the verify skill and feature map still well formed.
- Duplicate small helpers, dead code (vulture, knip where present), workaround comments.
- Each finding becomes a `correct.md` candidate. Fixes go on a branch under the owner rules.

## Process audit

Weekly per active repo and after any surprise: `scripts/process_audit.py` then the `process-auditor` agent (`process-audit.md`). Read-only, digest in `notes/audits/`.

## Model-check task

Each repo keeps one fixed task that exercises its hardest path, with its verify command, in `notes/model-check.md`. When a new model ships or the pinned model changes, run that task on the old and new model at the same effort, compare pass rate, cost and time, and switch only on evidence. The monthly practices review names model changes.

## Routine design

- Events over schedules: PR opened or merged, CI failed, issue labelled. A schedule runs at most hourly, usually daily.
- Filter before waking a model. Push repeatable steps into scripts so the run is mostly deterministic.
- Read-only with a digest unless the owner said otherwise. Writes follow the ask-first rules.
- Setting up a scheduled job or trigger is a settings change: ask first.

## Measures

- Revert rate next to throughput (landed changes per week). Volume only counts once the gates are trusted.
- Cost per verified result, not tokens per run.
- Suppression counts and prose bytes from the baseline file, trending down.
- Billed CI minutes per merged PR, failed-run share and loop commits per day, from the process audit.
