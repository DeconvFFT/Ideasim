# Idea Sim build plan

Source of truth: the owner's SPEC (kept outside this public repo). Mode: **build**, quality bar: every milestone gated by
red-green tests that can fail; no skipped or weakened tests; mocks only for Claude/cloud calls.

## Done-predicate (M0 to M5)

`.venv/bin/pytest -q` passes with every test below present and having been seen red first, and:
- M0: egress test proves the only non-loopback destination reachable from a run is the pinned model endpoint; licence
  scan reports no AGPL/GPL dependency; gateway pins model ids per role, logs tokens and cost per call, stops at budget.
- M1: memory store property tests pass (no note without evidence; MEMORY.md <= 200 lines and 25 KB; injected seed text
  never reaches MEMORY.md).
- M2: `ideasim run fixtures/ideas/<idea>.md --backend mock` writes report.md + report.json end to end; two runs with the
  same seed and recorded replies are byte-identical.
- M3: a known-bad fixture idea is caught by the controls; the judge blocks a report with an unsupported claim; a judge
  disagreement blocks the report.
- M4: backtest harness: frozen set file with sources and hash, three-way split, leakage probe, baselines (single call,
  base rate, random, all-Opus, hybrid), metrics table with 95% CIs. Real runs need the owner's go (they use the
  owner's Claude subscription); on mocks the harness is proven end to end.
- M5: dream pass on a seeded store fixes a wrong note and merges duplicates; deletes, edits and promotions wait for
  review; run twice = run once (property test); review-gate model checked.

Stop before M6 and ask the owner.

## Decisions (two-way doors; defaults taken)

| Decision | Default | Why |
|---|---|---|
| Language | Python 3.13, stdlib + numpy + pypdf | SQLite FTS5 and numpy cover store, stats and SSR; few deps = small egress and licence surface |
| Real model backend | `claude-cli`: `claude -p --model <pinned> --output-format json` on the owner's machine | Owner: use the Claude subscription, no API key. Optional `anthropic-api` backend kept for later |
| Mock backend | recorded replies keyed by role + prompt hash, plus a scripted persona simulator for control tests | Playbook: mocks only for Claude calls |
| Local embeddings | built-in hashed char n-gram TF-IDF embedder (real, deterministic, no download); `sentence-transformers` optional if a model is already on disk, with HF offline | Embeddings never leave the machine; the container cannot download models |
| Egress control | `sys.addaudithook` on `socket.connect` / `subprocess.Popen`: only loopback and the model endpoint (or the pinned `claude` binary) are allowed | Enforced in-process and tested. It cannot see what the `claude` program sends: an OS firewall or the environment's network allowlist limits that one |
| Pinned models | planner, judge, writer: `claude-opus-5-5`; workers: `claude-haiku-5-5`; judge lens 2: `claude-sonnet-5-5` | Separate judge; second lens on another model. Second family only with `--local` |
| Repo | public `DeconvFFT/Ideasim` (owner's choice), branch `claude/inspiring-ritchie-n7dcn1`; SPEC, research, seeds, memory, runs are gitignored | Nothing private in git |
| Hooks | playbook hook scripts installed but not wired into settings.json | Settings/hook changes need the owner's go |

## Tickets (vertical slices; verify command named before work)

| # | Ticket | Tag | Blocks | Verify |
|---|---|---|---|---|
| T0.1 | Package skeleton, pytest, CI-free gate script `scripts/check.sh` | AFK | all | `scripts/check.sh` |
| T0.2 | Model gateway: roles -> pinned ids, budget (USD + tokens), cost log, secret redaction, mock + claude-cli backends | AFK | T2.x | `pytest tests/test_gateway.py` |
| T0.3 | Egress guard + egress test of a full mocked run | AFK | - | `pytest tests/test_egress.py` |
| T0.4 | Licence scan (no AGPL/GPL) | AFK | - | `pytest tests/test_licences.py` |
| T1.1 | Ingest: chunker, content hash, md/txt/pdf | AFK | T1.2 | `pytest tests/test_ingest.py` |
| T1.2 | Memory store: notes with provenance, FTS5, MEMORY.md budget, expires_at, source types | AFK | T5 | `pytest tests/test_memory.py` |
| T2.1 | Stats: bootstrap CI, paired bootstrap | AFK | T2.3, T3 | `pytest tests/test_stats.py` |
| T2.2 | SSR scorer: local embedder, anchors -> Likert distribution | AFK | T2.3 | `pytest tests/test_ssr.py` |
| T2.3 | Planner tree, persona workers, run orchestrator, report writer, CLI | AFK | T3 | `pytest tests/test_run.py` |
| T3.1 | Controls (known-bad ref, framing flip, order/wording perturbation, degraded variant) | AFK | T3.2 | `pytest tests/test_controls.py` |
| T3.2 | Judge: deterministic claim tracing + two-lens binary checklist, disagreement blocks | AFK | - | `pytest tests/test_judge.py` |
| T3.3 | Local web UI: 127.0.0.1, token | AFK | - | `pytest tests/test_web.py` |
| T4.1 | Backtest harness: set schema, freeze hash, split, leakage probe, metrics with CIs, baselines | AFK | T4.2 | `pytest tests/test_backtest.py` |
| T4.2 | Populate the backtest set with sourced real outcomes | HITL | M4 real | owner review of `backtest/candidates.md` |
| T4.3 | Real backtest runs on the owner's subscription | HITL | M6 | owner go |
| T5.1 | Dream pass: precheck, verify, merge, ledger, review gate (port of easerdr `dream` shape) | AFK | - | `pytest tests/test_dream.py` |
| T5.2 | Review-gate model check (state-machine property test) | AFK | - | `pytest tests/test_dream_gate_model.py` |

Reviews per milestone: two fresh reviewer agents (Standards, Spec), pinned models, never the implementer.
