---
name: verify
description: Run and drive Idea Sim's real CLI and local web UI to prove a change works, and report only what was seen. Use it aggressively, whenever code that the CLI, the gateway, the memory store, the backtest harness or the web UI touches has changed, before calling any such change done or opening a PR.
---
<!-- From the ambition-verify skill's templates/verify-SKILL.md. The folder and name are exactly "verify" [G-051]: at the repo root it replaces the bundled /verify. Never set disable-model-invocation on this skill [G-145]. -->

# Verify Idea Sim

Tools: the shell (`bash`, the worktree's `.venv/bin/python`, `pytest`) for the CLI, and Python's `urllib` against `ideasim serve` for the web UI. There is no MCP server. The UI is read-only and token-gated on 127.0.0.1, so a scripted HTTP client is the default driver; a browser only when the change is in page markup or headers a person sees [G-075]. These are the tools, not a script: reach states nobody wrote down when the change needs them [G-390].

## 1. Start from clean [G-051]

- The full gate is the Verify command in CLAUDE.md: `uv run --extra dev pytest -q`. `uv run` syncs the worktree's `.venv` first, which is an install, so outside a session that has the owner's yes for installs, run only what the existing `.venv` (or the system Python with `PYTHONPATH=src`) can run, and say which tests didn't collect.
- Build what users get: the `ideasim` entry point from `pyproject.toml`; the smoke script calls `ideasim.cli.main` from `src/`, the same code.
- Start what it needs: nothing for the tests. For the UI, `ideasim serve --out <runs dir> --port 0` binds a free port on 127.0.0.1; one per worktree [G-147].
- Health check: `bash scripts/smoke_cli.sh <empty dir>` ends with `# result: every step exited as expected` and exits 0 (it needs `.venv/bin/python`).

## 2. Unblock [G-391]

- Test identity: none for the model. Every check here uses `--backend mock` or a recording (`recorded:<file>`); `claude-cli` and `record:` spend the owner's subscription and need the owner's go (PLAN.md, M4). The web UI's token is in `<out>/.ui_token`; read it from the file and never print it.
- State setup: copy `fixtures/backtest/synthetic-v1` to a temp folder before any backtest step, so the committed sealed ledger is never touched. Seed a memory store with `ideasim ingest --memory <dir> <file>`, as the smoke script does. For a state nobody scripted, call the same commands with other seeds, fixtures under `fixtures/ideas/`, or `--now` times.
- Dated data: the dream pass, proposals and expiry read `--now`; check any windowed view against the `--now` you passed, not today's date [G-340].

## 3. Exercise the change

- Feature map, the grading rubric for end-to-end checks [G-052]:

  | User path | Steps or shortcut | Command | Expected result |
  |---|---|---|---|
  | Unit and property tests | Verify | `uv run --extra dev pytest -q` (installs) or `PYTHONPATH=src python3 -m pytest` | all pass; name any file that didn't collect |
  | Simulate an idea | M2 run on the mock | `ideasim run fixtures/ideas/pocket-bookkeeper.md --backend mock --seed 1 --out <dir>` | exit 0; `report.md` and `report.json` written; a second run with the same seed is byte-identical |
  | Backtest | M4 on a fixture copy | the `backtest split`, `probe`, `evaluate`, `gate`, `selfcheck` steps in `scripts/smoke_cli.sh` | each exit code as the script expects (gate 1, second sealed test 5) |
  | Memory and dream | M5 | `ingest`, two `run`s with `--memory`, `dream --now`, `proposals`, `approve` | one proposal waits, `approve` applies it, a second approve is refused (exit 2) |
  | Web UI | M4 read-only UI | `web.serve(out, port=0)`, then GET `/` with and without the token | 200 listing a run with the token, 401 without |
  | Gateway timeout | G-216 | `PYTHONPATH=src python3 -m pytest tests/test_harness.py -k "run_cli or timed_out"` | a timed-out call is billed from the usage it reported and still raises |
  | Secret scan | tracked files | `python3 scripts/check_secrets.py` | `secret scan: PASS`, exit 0 |

- Assert real state, not only exit codes: read `report.json`, the cost log rows (`<out>/cost.jsonl`), the memory store's MEMORY.md and the backtest ledger [G-354].
- For a service path, hit the route, then read the files the change should write [G-389].
- Send at least one bad input as well as a good one, and quote the real output of each: a request without the token, a second sealed-test evaluation, an approve of a stale proposal [G-365].

## 4. Evidence and report

- Evidence is a CLI transcript: the command, its last lines and its exit code; `scripts/smoke_cli.sh <dir> > transcript.txt` writes one. On failure, the failing step, its output and its exit code [G-244].
- Results as a matrix: each path above against pass, fail or not run [G-243].
- Strip secrets, tokens and personal data from anything you quote [G-070]. The UI token never goes in a transcript.
- Report only what you saw. A step you couldn't run, such as a test file that needs an install or a real `claude-cli` call without the owner's go, is "not run" with the reason, never a pass [G-051].

## When you hit a blocker

Find a way past it, then update this skill so the next run doesn't hit it. That update goes in its own PR, or under "Checks this PR edits"; it is never made so the change under test can pass (tension T24) [G-390].
