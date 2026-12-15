---
name: verify-FILL-app
description: Launch, drive and prove FILL-app the way a user runs it, with evidence that survives cleanup. Use when a change touches a user surface and you must show it works.
---

# Verify FILL-app

Replace every FILL placeholder, then delete this paragraph. The lint fails while any is left. Ask the owner only what you cannot observe in the repo. Fix a broken build before writing this file. Drive one feature end to end before calling the skill done, then record that run at the end of Cleanup.

## Launch

- Start: `FILL: exact command` from an empty data dir (migrations and seed data included).
- Ready when: `FILL: signal that the app is usable, not only that a process answers`.
- Instances: `FILL: ports and data dir per run, so two agents never share one`. Refuse to drive a shared instance.
- CLI or TUI: one PTY or tmux session per drive, named `verify-<run id>`.

## Doctor

One read-only check, run before the first drive and after any failure: process up, build or version, who owns the port, auth. Prints `RESULT: PASS` or names what is wrong.

## Drive

- Harness: `FILL: Playwright | tmux | curl | the CLI itself`.
- Use stable handles (ARIA labels, data attributes, routes, prompt strings), never screen coordinates.
- Drive the real user path. No internal setters, test-only endpoints or shortcuts past the step under test.
- Recipes per feature: `features/README.md`.

## Evidence

- Where: `FILL: a named path that survives Cleanup, default notes/evidence/DATE-FEATURE/`.
- What: the action and the resulting state (screenshot or video for UI, transcript with exit code for CLI, request and response body for API), plus side effects (files, rows, messages).
- Mocks only at a boundary production already isolates. Say which in the report.

## Cleanup

Tear down only what this run started, by PID or session name, never by process name. Evidence stays.

Proven end to end: not yet. After the first real run, replace this line with one that starts `Proven end to end on YYYY-MM-DD at COMMIT:` and says what was driven, the result and the evidence path.

## Helpers

`scripts/` holds executable helpers. List each with its invocation:

```bash
scripts/FILL-helper doctor
```
