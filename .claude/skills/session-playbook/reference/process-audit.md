# Process audit

Source: btraut's tip (X, 2026-12-10, https://x.com/btraut/status/2131111770874134908): have an agent regularly audit another thread, project or factory for bottlenecks: what goes well, where cycles burn, what tools to build, what to make static, which resources are constrained, where errors and retries pile up, and where more observability would help. Read in the owner's Chrome on 2026-12-11.

Why it is here: the Dec 2026 Actions overspend was a process bottleneck nobody audited. A research loop on one portfolio branch committed about every 17 minutes and each commit ran the full pipeline (over 1,000 runs); ten one-minute jobs billed about 18 minutes a push. The audit below finds that class of waste from numbers, not impressions.

## How

1. Evidence first, deterministic: `scripts/process_audit.py <repo> [--gh OWNER/REPO] --out notes/audits/<date>-evidence.md`. It reports commit loops (the same subject on a timer), churn and the fix/retry/revert share, hot files, CI config smells (push triggers on agent branches, many small jobs, macOS runners, no concurrency or timeout, schedules) and, with `--gh`, Actions runs, failures, re-runs and estimated billed minutes per workflow, event and branch.
2. Judgment second: the `process-auditor` agent reads the evidence plus the threads, docs and notes the brief names, and answers the seven questions with evidence. It writes `notes/audits/<date>-audit.md` and changes nothing.
3. Each finding becomes a `correct.md` candidate: name the check that would have stopped it, build it, show it fails on the real case.

## When

- Weekly per active repo, and after any surprise (a bill, a stuck loop, a run of red CI). Read-only with a digest, like gardening (`routines.md`).
- Scheduling it is a settings change: ask the owner first. It needs no CI minutes: it runs in a session, reading git and the Actions API.

## Measures

Track from audit to audit: billed CI minutes per merged PR, failed-run share, fix/retry/revert share, and loop commits per day. Each should fall or hold.
