# Slice: backtest (SPEC 5, milestone M4, PLAN T4.1)

Files: `src/ideasim/backtest.py`, `tests/test_backtest.py`, `fixtures/backtest/synthetic-v1/` (`items.jsonl`,
`split.json`, `MANIFEST.sha256`, `GENERATOR.json`, and new in the fix round `SEALED_LEDGER.jsonl`). No other file was
edited. Changes other owners need are under "Exact wiring" at the end.

## Answer first

The harness is built and proven end to end on mocks. A second round fixed the review findings:

- **A failure can no longer burn the sealed test.** Every model call and the self-check now run before the sealed
  ledger opens. So a budget stop, a crash or a kill during predictions leaves the ledger untouched. The ledger opens
  only to compare predictions with the labels. An error in that window, before any output is written, is recorded
  as `aborted`, and an aborted attempt is not a scoring. A later plain run is the first scoring and can still open
  the gate. A completed scoring still refuses a second plain run, and a forced re-score still closes the gate.
- **The gate's false-open bound of 0.1 is now true where it is claimed.**
  - The gate uses the paired DeLong test with a conservative t reference, at p < 0.06 for each baseline.
  - In the spec review's null world, a tie-heavy 3-level base rate against a continuous hybrid at equal AUROC, it
    opened 0.045, 0.049 and 0.055 of the time at 7/5, 10/10 and 20/20 (W = 10,000; 95% upper bounds 0.050, 0.054,
    0.060). The original rule opened 0.136, 0.107 and 0.103 there.
  - Across a sweep of about 600 other null worlds the worst was 0.089, with a 95% upper bound of 0.093.
  - Each run re-simulates its own class counts and its baselines' observed ties. If that self-check fails, the
    sealed test is not opened.
- **The price is power.** At realistic sizes the gate rarely opens unless the hybrid is clearly better. That is the
  owner's trade-off to know about; see "For the owner".
- **Real runs and real outcome data still need the owner's go** (T4.2, T4.3).

## Review findings and what was done

| Finding | Done | Evidence |
|---|---|---|
| Standards 1 (major): any failure after the ledger opens burns the sealed test | Fixed by order: model calls and self-check first, ledger last. An error before output is `aborted` and not a scoring. An attempt that never finished, for example killed while writing, still counts, because its output may exist. | `test_e2e_a_budget_stop_on_the_sealed_test_burns_nothing_and_the_gate_still_opens`, `test_e2e_an_error_after_the_ledger_opens_is_an_abort_not_a_scoring[RuntimeError, KeyboardInterrupt]`, `test_e2e_a_failure_once_outputs_exist_still_counts_as_the_scoring`, `test_ledger_an_aborted_attempt_is_not_a_scoring_but_a_finished_one_is`, `test_ledger_an_attempt_that_never_finished_counts_as_a_scoring` |
| Standards 2 / Spec 2: `budget_usd_total` is not a cap across gateways | Fixed. `_Spend` wraps the backend, so every call from any gateway is checked against one shared total. The check uses the last cost of the same role and model as its estimate. | `test_e2e_the_total_budget_caps_spend_across_every_gateway`: with the review's 20,000-token probe and a $1 total, spend stays at or under $1 plus one call (it was $1.47) |
| Standards 3: `outcome_date` accepts ISO week dates | Fixed: `[0-9]{4}-[0-9]{2}-[0-9]{2}` fullmatch before `fromisoformat` | `test_outcome_date_must_be_a_plain_yyyy_mm_dd` with `2026-W01-1`, `20260101`, `2026-001`, `2026-1-01` and Arabic-Indic digits |
| Standards 4: the gate's OPEN path is never run end to end, and imputation is tested only on `gate()` | Fixed. A small real set (8 per class, test split 4/4, kickstarter URLs, a cue-word hybrid that separates the classes) opens the gate through `evaluate`. Failed single-call and hybrid predictions are imputed and close it. | `real_frozen` fixture; `test_e2e_a_budget_stop...` asserts OPEN; `test_e2e_an_imputed_failure_closes_the_gate` (out-of-range 70 from the single call); `test_e2e_a_failed_hybrid_run_is_imputed_and_closes_the_gate` |
| Standards 5 / Spec 5: deletion and truncation of the ledger, and the `ledger_path` override | `freeze` writes a genesis line (fingerprint, split seed, test ids). `load_frozen` refuses if the ledger is missing, replaced, from another set, or has a broken chain. `freeze` refuses to run over an existing ledger. Every metrics.json and metrics.md records the ledger head hash. `ledger_path` must be None or the set's own ledger. Truncating the tail is still undetectable from the set alone; that limit is documented and tested, and the owner is told to back the ledger up with the set. | `test_freeze_starts_the_ledger_and_a_set_without_it_refuses_to_run`, `test_ledger_tail_truncation_is_not_detected_and_the_head_hash_is_the_record`, `test_a_ledger_path_other_than_the_sets_own_is_refused_before_any_model_call` |
| Spec 1 (major): the gate's test over-rejects against a tie-heavy base rate, so the documented 0.1 bound is false at 7/5 | Fixed. The paired test is now DeLong with a t reference on min(m, n) - 1 df, and the gate uses p < 0.06. The SBC covers the reviewer's world and 8 other tie structures. The self-check simulates the observed tie structure, and a failed self-check closes the gate and stops before the sealed test opens. | Tables below; `test_sbc_gate_false_open_rate_is_within_its_bound_in_the_spec_reviewers_tie_world[7-5, 10-10, 20-20]`, `..._with_other_tie_structures[8 worlds]`, `test_selfcheck_covers_ties_and_small_splits`, `test_selfcheck_fails_on_the_old_gate_rule_at_the_fixtures_size`, `test_selfcheck_fails_on_a_grossly_miscalibrated_test_at_its_default_size`, `test_e2e_a_failed_selfcheck_on_the_sealed_test_stops_before_the_ledger_opens` |
| Spec 3: the paired difference CI under-covers (0.911 at 7/5) | Fixed by the same change. The interval is now the DeLong t interval. Coverage was 0.955 at 7/5, 0.955 at 10/10 and 0.958 at 20/20 (W = 1500). I did not use BCa, because one test and its matching interval is simpler and is the same object the gate reads. | `test_sbc_paired_difference_95_ci_covers_the_truth_about_95_percent[7-5, 10-10, 20-20]` |
| Spec 4: probe models, probe scope and imputation through evaluate are unguarded | Fixed as the reviewer asked. Leakage models equal `sorted({PINNED[r] for r in BRIEF_ROLES})`, and the spy saw probe calls for all three. Leakage ids equal dev plus the scored split. The single-call imputation is tested through evaluate. | `test_e2e_probe_asks_every_brief_reading_model_about_dev_and_the_scored_split`, `test_e2e_an_imputed_failure_closes_the_gate` |
| Spec 6: the note says the run.py dependency is uncommitted | Corrected. `RunConfig.scorer` is committed (831ec7f, M3), so no conditional removal is needed. Wiring item 3 below is rewritten. | `git show HEAD:src/ideasim/run.py` has `scorer: str = "auto"` |

## What was built

- **Frozen set**: one JSONL row per item. The fields are id, title, brief (a valid idea file), category,
  outcome_definition, outcome_date (strict `YYYY-MM-DD`), binary outcome, optional outcome_value, sources (http(s)
  URLs), licence, provenance and synthetic.
  - The schema is strict: unknown fields are refused, and every problem is reported at once.
  - Real items may not cite placeholder domains such as `example.*` or `.invalid`. Synthetic items must cite them.
  - A set that mixes synthetic and real items is refused.
- **Freeze**: `freeze(set_dir, seed, fractions)` validates the set. It writes `split.json`, `MANIFEST.sha256` (sha256
  of items and split) and the genesis line of `SEALED_LEDGER.jsonl`. It refuses to re-freeze, including over an
  existing ledger. `load_frozen` refuses if any of these holds:
  - the manifest is missing;
  - either file changed;
  - the split differs from the one recomputed from its seed;
  - the ledger is missing;
  - the ledger does not start with this set's genesis line;
  - the ledger's hash chain is broken.
- **Split**: dev, validation and sealed test, 0.4/0.3/0.3 by default. It is stratified by outcome, using
  sha256(seed:id) order and largest remainders. Every split gets at least one item of each class. It is
  deterministic and independent of file order.
- **Sealed ledger** (`SEALED_LEDGER.jsonl` next to the set): append-only and hash-chained, with an `fcntl` lock
  around check-and-append.
  - A read-only pre-check refuses a second scoring before any model call. Refusal is keyed on test item ids.
  - An attempt writes `opened`. After the outputs are written it writes `scored` with the metrics sha256. If the
    attempt fails before any output exists, it writes `aborted` and does not count.
  - A forced re-score needs a written reason of at least 10 characters. The reason is logged, the report is stamped,
    and the gate closes.
  - Each report records the attempt number, the ledger head hash and earlier aborted attempts.
- **Leakage probe**: role `leak_probe`, pinned per model. By default it asks every model that reads a brief (opus,
  sonnet, haiku) about dev plus the scored split. An item is dropped if any model names its outcome correctly, and
  the reason goes to `leakage.jsonl`. The prompt does not depend on the label; a test checks this.
- **Predictors**: single call (out-of-range values refused), shrunk category base rate, seeded random, all-Opus
  swarm, and hybrid. Swarm scores are calibrated by Platt scaling on dev only. A failed prediction is imputed with
  the dev base rate and counted. Failures in the hybrid, single call or base rate close the gate.
- **Metrics** (`score_predictors`): AUROC (class-stratified BCa), Brier (bootstrap-t) and Spearman (BCa), each with
  a 95% CI. Paired comparisons of the hybrid against each predictor use the DeLong t test on AUROC, with Brier and
  Spearman by paired bootstrap as secondary metrics. The report also has control pass rates, dollars and tokens by
  role and model, the SPEC 5.2 cost target, and `accept()` for the hill-climb rule.
- **Self-check at the run's own size**, before the ledger opens. It reads no labels, only class counts and the tie
  structure of the predictions. It reports:
  - AUROC CI coverage;
  - the paired test's false-positive rate in the exchangeable world;
  - the gate's false-open rate in five tie worlds: continuous, two-level, three-level, and the observed base rate's
    and single call's own level frequencies against the observed hybrid's;
  - power at the gate's level.

  A problem in any of these (`selfcheck_problems`) closes the gate. On the sealed test, evaluate raises
  `BacktestError` before the ledger opens.
- **Gate** (`gate()`, a pure function): it opens only when all of these hold:
  - it is the first scoring of the sealed test of a real set;
  - the hybrid beats the single call and the base rate at DeLong p < 0.06 on AUROC;
  - there are no imputed failures;
  - the self-check passed.

  The words name every failing condition.

## Statistics: why these methods (measured, not assumed)

The interval methods are unchanged from round one. AUROC uses class-stratified BCa, because percentile covered
0.85-0.93 at 8-20 per class. Brier uses bootstrap-t, because percentile and BCa covered 0.88-0.94. Spearman uses
BCa. The paired test changed:

- **Paired AUROC test**: DeLong's structural components give the variance of the difference. The reference is
  Student t on min(m, n) - 1 degrees of freedom, the lower bound of Welch-Satterthwaite. A small p means the hybrid
  is better, and the interval is the matching t interval. The t distribution is implemented with numpy only, through
  the incomplete beta function, and checked against tables.
- **Why not SPEC 5.3's paired bootstrap** (owner: this is a deviation from the SPEC's wording, not its intent). The
  percentile paired bootstrap at p < 0.1 opened the gate 0.136 of the time at 7/5 in the reviewer's world. It
  measured 0.12-0.15 with tie-heavy baselines at small sizes generally.
- **Why not Welch degrees of freedom.** DeLong with Welch df fixed the reviewer's world but not binary baselines with
  few items in a class: at p < 0.07 it reached 0.12 at 12/4 and 0.18 at 2/10. With 2-4 items in a class, a
  near-binary predictor often shows no spread there, so its variance is underestimated. The conservative df fixes
  most of this.
- **Validation keeps SPEC's p < 0.1** (`accept`). With exchangeable continuous predictors it accepts falsely 0.062,
  0.081 and 0.089 of the time at 7/5, 10/10 and 20/20 (Welch df: 0.081, 0.087, 0.092). Against a binary baseline at
  AUROC 0.9 it reaches 0.12; the docstring says so.
- **Gate at p < 0.06.** Requiring both wins is an intersection-union test, so the false-open rate is at most the
  worst single comparison's. The level was chosen from the sweep below as the largest level whose worst world stays
  under 0.1 with room for Monte Carlo error.

### The gate's false-open rate in null worlds (B2 evidence)

Reviewer's world, through `score_predictors` and `gate()`: P(cat|y=1) = (.5, .3, .2) and P(cat|y=0) = (.2, .3, .5),
against a continuous hybrid at the same population AUROC (0.695). The single call is an anti-oracle, so its check
always passes and the open rate is the least favourable case.

| Split | New rule, W = 10,000 (seeds 911-913) | 95% upper | Original rule, W = 4000 (seeds 811-813) | 95% upper |
|---|---|---|---|---|
| 7/5 | 0.0453 | 0.0496 | 0.1355 | 0.1465 |
| 10/10 | 0.0493 | 0.0537 | 0.1070 | 0.1170 |
| 20/20 | 0.0554 | 0.0601 | 0.1025 | 0.1123 |

The tests assert that the 95% upper bound is at most `GATE_BOUND` = 0.1, with W = 4000 at seeds 811-813. The
original-rule column is the red run: the same test against the original module.

Other tie structures in the tests (W = 4000, `tie_world_rate`, the hybrid's shift solved so population AUROCs match):

| World | Split | Rate | 95% upper |
|---|---|---|---|
| binary baseline, AUROC 0.8 | 4/12 | 0.0535 | 0.0609 |
| binary, AUROC 0.7 | 12/4 | 0.0465 | 0.0535 |
| binary skewed (0.7, 0.3) | 7/5 | 0.0575 | 0.0651 |
| four levels | 7/5 | 0.0457 | 0.0527 |
| constant baseline | 7/5 | 0.0520 | 0.0593 |
| both tied (2 vs 4 levels) | 6/6 | 0.0527 | 0.0601 |
| correlated continuous, rho 0.5 | 5/5 | 0.0120 | 0.0159 |
| 9-level grid | 7/5 | 0.0333 | 0.0393 |

`test_sbc_tie_worlds_are_null_worlds` checks that these worlds have equal AUROC at 20,000 items per class.

Sweep used to choose the test and the level. It is a direct computation of the same p-values, scratch `exp6.py` and
`exp7.py`. Worst world per rule and level:

| Rule | p < 0.05 | 0.06 | 0.07 | 0.08 | 0.10 |
|---|---|---|---|---|---|
| DeLong, Welch df (336 worlds, W = 4000) | 0.105 | 0.112 | 0.121 | 0.131 | 0.155 |
| DeLong, min(m, n) - 1 df (same worlds) | 0.066 | 0.076 | 0.090 | 0.101 | 0.123 |
| min df, extended worlds (W = 5000-20,000) | | 0.088 | 0.102 | 0.115 | |

- The 336 worlds were:
  - binary baselines at q = 0.25/0.5/0.75 and AUROC 0.6-0.9;
  - even and skewed 3-level, 4-level, constant and continuous baselines, and binary against binary, at AUROC 0.7
    and 0.85;
  - 14 sizes from 3/9 to 20/20.
- The extended worlds added:
  - sizes 2/6, 2/10, 3/3, 3/12, 25/5, 5/25, 30/30 and 50/10;
  - binary q 0.1-0.9 at AUROC up to 0.95;
  - correlated rho 0.5 and 0.8.
- The worst world at p < 0.06 was a binary baseline at AUROC 0.95 with 5 items in one class. Through the module
  with W = 20,000 it measured 0.0893 at 25/5 and 0.0891 at 5/25 (upper bounds 0.093). At 3/3 it measured 0.052.

So the documented bound reads: at most 0.1 within binary to 9-level, constant and continuous baselines, AUROC 0.6-0.95,
and 2/6 to 50/10 items. Outside that range it is not claimed.

### Power (the cost of the conservative test)

Paired world, hybrid truly better, W = 2000, `paired_rejection_rate`:

| Split, true AUROC | Gate: min df, p < 0.06 | Welch df, p < 0.07 | Validation: min df, p < 0.1 | Welch df, p < 0.1 |
|---|---|---|---|---|
| 7/5, 0.69 vs 0.89 | 0.168 | 0.304 | 0.361 | 0.424 |
| 10/10, 0.69 vs 0.84 | 0.327 | 0.386 | 0.462 | 0.481 |
| 20/20, 0.69 vs 0.77 | 0.263 | 0.313 | 0.382 | 0.389 |
| 20/20, 0.69 vs 0.84 | 0.611 | 0.655 | 0.734 | 0.742 |
| 40/40, 0.69 vs 0.77 | 0.435 | 0.481 | 0.557 | 0.559 |

Each comparison has this power, and the gate needs both. On the fixture's 11-item validation split the self-check
reports a power of 0.046.

### The self-check fails on a miscalibrated test

| Variant at 10/10 (self-check defaults, `fpr_worlds` 2000) | Paired FPR at 0.1 | Gate tie worlds | Result |
|---|---|---|---|
| The shipped test | 0.077 | 0.046-0.055 | ok |
| p halved | 0.187, credibly above | 0.108-0.112 | not ok (FPR); gate closed; sealed test not opened |
| p divided by 3 | 0.296 | 0.165-0.175, all flagged | not ok |
| Original rule (percentile bootstrap, p < 0.1) at 7/5 with an observed 3-level base rate | | flagged | gate_ok false; gate closed (test) |

## Red then green

Round one (kept for the record): no module, then a test bug of my own, then the `run.py` scorer interaction, then
`MIN_SCORED = 4`, then green (116 passed).

Round two, the review fixes:

1. **Red, the reported bug, on the original module** (scratch `repro_b1.py`, the reviewer's budget stop on a sealed
   test): `first run: BudgetExceeded / ledger kinds: ['opened'] / second plain run: SealedTestUsed`.
2. **Red, the new tests against the original module.** This used a scratch copy of the repo with the original
   `backtest.py`, plus a shim that gives the original module the new constant names and drops new keyword
   arguments; output in scratch `bt_fix/red_run.txt`. The result was 33 failed and 81 passed. The behavioural
   failures:
   - `test_e2e_a_budget_stop...`: `assert ['opened'] == []`.
   - `test_e2e_an_error_after_the_ledger_opens...`: `assert ['opened'] == ['opened', 'aborted']`.
   - The reviewer's world at 7/5, 10/10 and 20/20: `AssertionError: (0.1355, 0.1465)`, `(0.107, 0.117)` and
     `(0.1025, 0.1123)`.
   - The halved-p self-check was not flagged.
   - `2026-W01-1` was accepted (`DID NOT RAISE SchemaError`).
   - The `ledger_path` override and the failed self-check were not refused (`DID NOT RAISE BacktestError`).

   The other failures were missing functions (`genesis`, `abort_sealed`, `t_ppf`, `diff_coverage`,
   `tie_world_rate`).
3. **Red during the fix, from my own first choice.** With Welch df at p < 0.07,
   `test_sbc_gate_false_open_rate_is_within_its_bound_with_other_tie_structures[binary_auroc0.8]` failed with
   `AssertionError: (0.09625, 0.1057811235624727)` at 4/12. That led to the sweep above and the conservative df.
   Three of my own new tests had bugs, which I fixed:
   - a manifest left in place before a re-freeze;
   - an injected failure that fired inside the self-check;
   - a brief-matching string that did not match the brief.
4. **Green**: `.venv/bin/python -m pytest tests/test_backtest.py -q` passes with 115 tests, and no existing assertion
   was edited. The touched files are listed in the result; the full gate is `bash scripts/check.sh`.

Existing assertions that the conservative test had to keep:

- The exchangeable false-positive band [0.07, 0.13] at p < 0.1 measures 0.083 at 10/10 (seed 501) and 0.094 at 20/20
  (seed 502).
- Power at 20/20 against 0.69 vs 0.89 measures 0.92 against a required 0.8 (seed 601).
- `test_selfcheck_reports_coverage_fpr_and_power_at_a_given_size` passes.

### SBC results (round one table; rows for the paired test updated)

| Check | Setting (seed) | Measured |
|---|---|---|
| AUROC 95% CI coverage | 10/10 true 0.500 (101); 10/10 0.760 (102); 20/20 0.760 (103); 20/20 0.921 (104); 8/16 0.760 (105) | 0.978, 0.968, 0.955, 0.928, 0.960 |
| Spearman 95% CI coverage | n 15 ρ 0; n 20 ρ 0.5; n 40 ρ 0.8 | 0.950, 0.963, 0.958 |
| Brier 95% CI coverage | n 20 δ 1; n 20 δ 2; n 40 δ 3 | 0.958, 0.945, 0.935 |
| Paired test false-positive rate at p < 0.1 | 10/10 (501), 20/20 (502), W 1000 | 0.083, 0.094 (was 0.106, 0.102 with the bootstrap) |
| Paired test power | 20/20, 0.69 vs 0.89 (601) | 0.92 |
| Paired difference 95% CI coverage | 7/5, 10/10, 20/20, W 1500 | 0.955, 0.955, 0.958 (was 0.911, 0.934, 0.941) |

### Mutation check

The round-one mutation check (13 deliberate bugs, all caught) was re-run on the current code by the backtest-cli
unit (12-15): every mutant that still applies is caught, with DeLong versions of mutants 3 and 4. See "Backtest-cli
unit (12-15)" at the end. For the new test:

- the formula and direction are pinned by `test_paired_test_matches_the_delong_formula_and_handles_degenerate_splits`;
- the oracle and anti-oracle e2e tests pin the sign;
- the SBC tests pin the calibration.

### End-to-end on the synthetic fixture through MockSim (refreshed)

This used the validation split, controls on, and one item "known" to the probe, inside `egress.guard`, which blocked
nothing.

- AUROC: hybrid 0.52 (0.13-0.85), all-Opus 0.52, single call 0.55, base rate 0.52, random 0.73.
- The gate is CLOSED for four reasons:
  - it was the validation split, not the sealed test;
  - the set is synthetic;
  - the hybrid did not beat the single call: -0.033 (95% CI -0.142 to +0.075), DeLong p = 0.779;
  - the hybrid did not beat the base rate: +0.000, p = 0.500.
- The self-check is ok. Paired FPR 0.064; gate tie worlds 0.025-0.046; power 0.046.

## Design decisions (two-way doors, defaults taken)

Round one: `outcome_definition` is required; AUROC is pre-registered as primary; the gate is stricter than "beats
both"; every brief-reading model is probed; the single call sees no date and gets no Platt step; fractions are
0.4/0.3/0.3; there is no prediction cache (use `--backend record:<file>`).

Round two:

- **Ledger opens after every model call.** The self-check runs before it too, and reads class counts and tie
  structure, not labels.
- **A failed self-check on the sealed test refuses before the ledger opens**, rather than scoring with the gate
  closed. A harness that fails its own calibration should not spend the once-only test. Because the self-check reads
  no labels, re-running it with more worlds after a chance failure does not bias the sealed result.
- **An unfinished attempt counts, unless it is known that it wrote nothing** (2026-12-22). An attempt with `opened`
  and neither `scored` nor `aborted` is treated as a scoring, because its output may exist. The refusal says it never
  finished. The output files are written under other names, flushed and put in place together; if that fails they are
  taken away and the attempt is `aborted`. For a run that is killed, a file next to the ledger (`.nothing-written`)
  names the open attempt until its first output file is about to be made. While it is there the attempt reads as
  aborted. Copying the ledger without that file errs on the safe side: the attempt counts.
  Opening an attempt first deletes what an earlier one left there, so that a forced re-score that is stopped cannot
  clear an earlier attempt that left results.
- **Unusable persona replies** (2026-12-22): a prediction with more than 1 in 10 (`UNUSABLE_ONE_IN`) of its persona
  replies refused, cut off, empty, not JSON or without an answer to the purchase question is a failed one, so the
  sealed test stays closed for it. Fixed before any real backtest call; the real runs until then had about 1 in 5,000
  (of 11,072 purchase answers kept from them, 1 was blank).
- **One paired test for validation and gate**, so the p in the report is the p the gate reads. The gate level
  differs: 0.06 against SPEC's 0.1 for validation.
- **Budget**: one shared cap for one command, checked before every call; the next command starts again at $0. A command
  that records says at its end what the recording's paid replies have cost in all. Overshoot is at most the calls already in flight: one when
  calls are sequential, up to `RunConfig.max_workers` during a swarm run, and the first call of a new role and model,
  which has no estimate yet.

## Limits

- **Power is low at realistic sizes** (table above). A closed gate on a 30-60 item set often means "not enough
  items". T4.2 should aim for the top of SPEC's range or beyond.
- **The bound is shown only within the simulated range.** The self-check re-simulates the run's own sizes and ties,
  but at a latent AUROC of 0.75 only. It flags a rate only when it is credibly above 0.1 (99% one-sided Wilson), so
  it catches gross miscalibration, not a 0.11.
- **Ledger truncation is undetectable from the set alone.** Cutting `scored` lines off the end passes every local
  check (tested). Each report records the ledger head hash, so a backup or an earlier report shows the cut. Keep a
  copy of `SEALED_LEDGER.jsonl` with every copy of the set. Copying `items.jsonl` into a new set directory still
  evades the ledger; it guards an honest process.
- **AUROC intervals fail near 1 with few items.** They are flagged in the report, not fixed.
- **Secondary paired p-values (Brier, Spearman bootstrap) run above nominal below about 20 items.** They are labelled
  as such.
- **The probe only catches admitted knowledge.** MockSim numbers say nothing about the simulator.

## Exact wiring for the orchestrator (files I may not edit)

### 1. `src/ideasim/sim.py`: MockSim needs the probe role, or `--backend mock` raises KeyError

```python
# in MockSim.__call__ dispatch dict add:
#     "leak_probe": self._leak_probe,
def _leak_probe(self, req: Request) -> str:
    # A mock model with no memory of real ventures: it never claims to know an outcome.
    return json.dumps({"knows": False, "outcome": "unknown", "evidence": ""})
```

### 2. `src/ideasim/gateway.py`: optional

Add `"leak_probe": "claude-opus-5-5",` to `PINNED` for discoverability. The backtest pins the probe per model through
`Gateway(pins=...)`, so nothing breaks either way.

### 3. `src/ideasim/run.py`

There is no change and nothing conditional. `RunConfig.scorer` is committed (831ec7f), and the backtest passes
`scorer=cfg.scorer`. The round-one note was wrong to call it uncommitted.

### 4. `src/ideasim/cli.py` (the web-cli unit)

The round-one sketch still applies, with these changes:

- `freeze` now also writes `SEALED_LEDGER.jsonl`, and `load_frozen` (`verify`) refuses a set without it. The
  synthetic fixture now has one.
- `bt.BacktestError` from `evaluate` (exit 5) also covers two new refusals:
  - a failed self-check on the sealed test ("the self-check failed ... The sealed test was not opened");
  - a `ledger_path` other than the set's own.
- Do not expose `ledger_path`. It must stay None.
- New `BacktestConfig` field `selfcheck_fpr_worlds` (default 2000). `selfcheck_worlds` must be above 0 for the gate
  to open; at 0 the gate's words say the self-check was not run.
- `selfcheck` gains keyword arguments `observed=None` and `fpr_worlds=2000`. The CLI command can stay
  `bt.selfcheck(args.n_pos, args.n_neg, args.worlds, args.seed)`. Optionally add `--fpr-worlds` passed as
  `fpr_worlds=`. A failed check can be printed with `bt.selfcheck_problems(sc)`.
- Every public signature used by the round-one sketch is unchanged. `paired_auroc` and `accept` keep their `seed`
  and `n_boot` parameters, which are now unused.

Suggested CLI tests are as before, plus: after `freeze`, `verify` succeeds; with the ledger file removed, `verify`
returns 5.

## For the owner (T4.2 and T4.3)

- Build the real set as `items.jsonl` with `synthetic: false`, real source URLs and an `outcome_definition` per item,
  then freeze it once. **Back up `SEALED_LEDGER.jsonl` with the set** (the set lives under the gitignored
  `private/`). Losing its tail silently reopens the sealed test; losing the whole file makes the set refuse to run.
- Run `backtest selfcheck --n-pos <k> --n-neg <k>` at the planned split size first, to see the gate's power before
  spending. At 20/20 a real AUROC gain of 0.08 passes each comparison about 26% of the time.
- **Two decisions are yours.**
  - The paired test is DeLong with conservative degrees of freedom, not SPEC 5.3's "paired bootstrap", because the
    bootstrap broke the gate's bound.
  - The gate's level is 0.06 per baseline, which keeps its false-open rate at 0.1 or below.

  Raising the level, or going back to Welch df, buys power at the cost of the bound; the tables above give the
  numbers.
- Real runs bill your Claude subscription. Ask first, and start with the dev split and `--backend record:<file>`.

## Integration (12-15): what landed from this note

Done by the integration unit. Tests are in `tests/test_integration.py` unless named otherwise. The open list is
`notes/open-items.md`.

- **Wiring 1 (sim.py):** MockSim answers `leak_probe` with `{"knows": false, "outcome": "unknown"}`. The strict xfail
  on `tests/test_cli.py::test_backtest_probe_on_the_plain_mock_backend` is deleted, and the test passes with no
  assertion changed. `backtest probe` and `backtest evaluate --backend mock` run end to end through `cli.main` on the
  plain MockSim, with no models fixture:
  `test_backtest_probe_and_evaluate_run_end_to_end_on_the_plain_mock_backend`.
  - Red: `KeyError: 'leak_probe'` in both new tests and, with `--runxfail`, in the test_cli one.
- **Wiring 2 (gateway PINNED):** not applied. It is optional, and gateway.py is not this unit's. See open-items C1.
- **Wiring 3:** no change, as the note says. **Wiring 4:** landed earlier (web-cli unit).
- **A closed-by-construction sealed scoring is refused before the ledger opens** (final-check problem line 34).
  - `evaluate(split="test")` raises `BacktestError` before any model call when both hold:
    - the set is real, and this would be the test split's first scoring;
    - `closed_by_construction(predictors, selfcheck_worlds)` names a reason: `selfcheck_worlds` is 0, or the
      predictors leave out `hybrid`, `single_call` or `base_rate`.
  - Exempt:
    - synthetic sets, which cannot open M6 anyway (`test_e2e_sealed_test_is_scored_once...` scores one with
      `selfcheck_worlds=0`);
    - a forced re-score after a prior scoring, which cannot open the gate whatever its configuration.
  - Also refused: `selfcheck_fpr_worlds < 1` while the self-check runs. It used to end in a `ZeroDivisionError`
    after the predictions were paid for.
  - Tests: `test_a_first_sealed_scoring_whose_gate_is_closed_by_construction_is_refused_before_the_ledger_opens`
    (5 cases: no self-check, each missing predictor, and a `force_reason` on a first scoring),
    `test_once_the_sealed_test_is_spent_a_forced_rescore_is_not_refused_for_a_closed_gate`,
    `test_the_cli_refuses_a_sealed_scoring_with_the_selfcheck_off_before_any_model_call` (exit 5),
    `test_a_selfcheck_with_no_false_positive_worlds_is_refused_before_any_model_call`.
  - Each asserts no model call, an untouched ledger and no output folder.
  - Red: 6 x "DID NOT RAISE BacktestError", and a `ZeroDivisionError`.
- **Nits B3 and B2 (final-check problem lines 32 and 33):**
  - `test_metrics_record_the_ledger_head_that_the_scoring_chained_to`: `m["sealed"]["ledger_head"]` equals the
    sha256 of the `opened` line, equals the `scored` line's `prev`, and its first 16 characters are in metrics.md.
  - `test_evaluate_gives_the_selfcheck_the_scored_splits_own_predictions`: the self-check's `observed` equals the
    test split's probabilities, and `observed_base_rate` and `observed_single_call` are in `false_open`.
- **Per-role effort:** `BacktestConfig.efforts` (role to level) reaches every predictor's gateway and is recorded
  in `metrics.json` as `efforts`. The CLI flag is `--effort ROLE=LEVEL`. Test:
  `test_effort_can_be_set_per_role_from_the_command_line_for_runs_and_backtests`.
- **Mutation check of this round** (scratch copies; `integ/mut.py`): 14 of 14 caught for the code above, and 5 of 5
  for `--effort`. The B3 and B2 mutants from the final check are among them: `b3_no_head`, `b3_md_no_head`,
  `b3_head_after_scoring`, `b2_eval_no_observed`, `b2_eval_observed_reversed`.
  - `i2_refuses_synthetic` is caught by the existing `test_backtest.py` e2e test.
  - The round-one 13-mutant check was re-run by the backtest-cli unit; see the next section (open-items C4).

## Backtest-cli unit (12-15): ledger reading, output folders, mutation re-run

Files: `src/ideasim/backtest.py`, `src/ideasim/cli.py`, `tests/test_backtest.py`, `tests/test_integration.py`,
`tests/test_cli.py` and this note. Scratch evidence is under `/tmp/claude-0/s/211866069032/scratchpad/btcli/`.
Checks ran on a copy of HEAD with only these files swapped in (`btcli/overlay.sh`), because another unit was editing
`gateway.py` on the shared tree at the same time. The full gate on the shared tree is under "Gate" below.

- **A forced re-score's ledger head is pinned** (open-items test gap).
  - `test_once_the_sealed_test_is_spent_a_forced_rescore_is_not_refused_for_a_closed_gate` now reads the ledger.
  - It asserts that the forced scoring's `ledger_head` is the sha256 of its own `opened` line (line 4).
  - That hash must equal line 5's `prev`, differ from the first scoring's head, and appear in the forced run's
    metrics.json and metrics.md.
  - Red: the mutant `"ledger_head": Ledger.line_sha(ledger.entries()[0])` passes all three test files at HEAD
    (`btcli/k1_old_result.txt`). With the new assertions it fails that test (`btcli/k1_result.txt`).
- **The CLI reads the ledger through two public methods (C3)**:
  - `Ledger.status(test_ids=None)` returns `{"scorings", "aborted", "head"}`.
    - `scorings` lists exactly the attempts a plain re-score is refused for.
    - Each scoring has `attempt`, `time`, `forced`, `reason`, `finished` and `metrics_sha256`. An attempt killed
      while scoring counts, unfinished.
    - `aborted` holds attempt numbers in ascending order.
    - `test_ids` defaults to the genesis line's sealed ids.
  - `Ledger.scoring_of(metrics_sha, test_ids=None)` returns the finished scoring that recorded that metrics.json,
    or None.
  - `backtest split` calls `status`, and `backtest gate --set` calls `scoring_of`. `cli.py` no longer reads a line
    kind or calls `entries()`, and its output is unchanged. No existing CLI test was edited.
  - Tests:
    - `test_ledger_status_and_scoring_of_read_a_sets_ledger_without_its_line_kinds`.
    - `test_property_ledger_status_counts_exactly_what_the_refusal_counts`: 150 examples against a model of the
      ledger, and it passed at 25 hypothesis seeds. It has one pinned `@example`, described below.
    - `tests/test_cli.py::test_backtest_split_counts_the_scorings_the_ledger_refuses_through_its_public_reading`:
      `split` shows an aborted attempt as "not scored yet" and an unfinished one as "scored 1 time". It also checks
      that cli.py's source never reads a line kind, `.entries()`, `._prior(` or `.aborted(`.
  - Red:
    - `AttributeError: 'Ledger' object has no attribute 'status'` in both library tests (`btcli/red_k2.txt`).
    - The CLI test fails on HEAD's cli.py at `.entries()` (`btcli/red_k2_cli.txt`).
  - The first mutation run found a real inconsistency in the new method: `status()["aborted"]` listed attempts in
    the order they were aborted. Hypothesis found `[2, 1]` for attempts aborted newest first. It now returns them
    ascending, and that case is pinned as an `@example`. Red on the unsorted version:
    `assert [2, 1] == [1, 2]`.
- **Two evaluate commands cannot share an output folder (C14, folder part).**
  - The new `cli._claim_dir` creates the folder with `mkdir()` without `exist_ok`. On `FileExistsError` it moves
    on to the next suffix.
  - `_claimed_dir` removes the folder again if the command fails while the folder is still empty. So a refusal
    before any model call leaves no folder, as before.
  - `backtest evaluate` and `backtest probe` both use it. Before this change, probe failed with exit 2 on a
    collision; it now takes the next name.
  - Test: `tests/test_cli.py::test_two_evaluate_commands_started_at_the_same_moment_keep_their_outputs_apart`.
    - It forces the collision: two `cli.main` evaluate commands run in threads, and a barrier at the start of
      `bt.evaluate` holds each until both have their folder.
    - It asserts two folders, each holding its own seed's random predictions.
    - Red on HEAD's cli.py: `assert ['synthetic-v1-validation'] == ['synthetic-v1-validation',
      'synthetic-v1-validation-2']`. Both commands wrote into one folder, and both exited 0 (`btcli/red_k3.txt`).
  - Tightened: the CLI refusal test (`test_the_cli_refuses_a_sealed_scoring_with_the_selfcheck_off...`) now also
    asserts that no `real-v1-test*` folder is left.
  - Limit: the test runs two commands as threads of one process, not two processes. The atomic `mkdir` is the
    operating system's guarantee, so it holds across processes too, but no test starts two processes.

### Round-one mutants re-run (open-items C4)

Each mutant is a fresh copy with one textual change, run against all three test files with `-x` (`btcli/mut.py`,
spec `btcli/k4.json`, results `btcli/k4_result2.txt` and `btcli/k4_r1_08_after.txt`). The unmutated copy gave
155 passed (`btcli/k4_baseline.txt`). Numbering follows the round-one list above.

| # | Mutant | Result | First failing test |
|---|---|---|---|
| 1 | AUROC CI as percentile | caught | `test_sbc_auroc_95_ci_covers_the_truth_about_95_percent[10-10-1.0-102]` |
| 2 | Brier CI as percentile | caught | `test_sbc_brier_95_ci_covers_the_truth_about_95_percent[20-2.0-302]` |
| 3 | Paired test with unpaired resamples | does not apply: the bootstrap is gone. DeLong version: the variance of the difference without the covariance term, caught | `test_sbc_paired_test_false_positive_rate_is_about_ten_percent[10-10-501]` |
| 4 | Paired test in the wrong direction | does not apply as written. DeLong version: `t_sf(-est / se)`, caught | `test_accept_rule_uses_paired_bootstrap_p_below_point_one` |
| 5 | Platt fitted on dev plus the scored split | caught | `test_e2e_calibration_and_base_rate_are_fitted_on_dev_only` |
| 6 | Base rate fitted on dev plus the scored split | caught | same |
| 7 | Labels misaligned (reversed) | caught | `test_e2e_oracle_and_anti_oracle_baselines_prove_labels_line_up` |
| 8 | Split recompute check removed | **survived**; caught by a new test | `test_a_hand_edited_split_is_refused_even_with_its_manifest_and_genesis_line_rewritten_to_match` |
| 9 | Ledger hash chain unchecked | caught | `test_ledger_tampering_is_detected` |
| 10 | Sealed ledger never refuses a plain re-score | caught | `test_sealed_split_scores_once_then_refuses_unless_forced_with_a_reason` |
| 11 | Leakage probe never drops | caught | `test_leakage_probe_drops_items_a_pinned_model_names_correctly_and_records_why` |
| 12 | All-Opus swarm with default pins | caught | `test_e2e_swarms_use_the_right_models_and_cost_is_by_role` |
| 13 | Gate ignores the base-rate comparison | caught | `test_selfcheck_reports_coverage_fpr_and_power_at_a_given_size` |

- **Why mutant 8 survived.** Round two's genesis check also refuses a hand-edited split whose manifest was re-hashed,
  because the fingerprint in the genesis line no longer matches. So the existing `split_hand_edit_rehashed` case
  passed without the recompute check.
- The mutant is not equivalent. While the ledger holds no scoring, its genesis line can be rewritten to the new
  fingerprint: the chain has no secret. After that, only the recompute check refuses the set.
- The new test does exactly that and expects the "recomputed" refusal. It fails on the mutant with
  `DID NOT RAISE FrozenSetError`.

The same run also checked this unit's own code with 11 mutants, all caught (including the K1 mutant above):

| Mutant | First failing test |
|---|---|
| `k1_head_of_first_attempt` | `test_once_the_sealed_test_is_spent_a_forced_rescore_is_not_refused_for_a_closed_gate` |
| `k2_status_counts_aborted`, `k2_status_unfinished_is_finished`, `k2_status_ignores_the_sets_ids`, `k2_status_aborted_wrong`, `k2_scoring_of_matches_unfinished` | `test_ledger_status_and_scoring_of_read_a_sets_ledger_without_its_line_kinds` |
| `k2_cli_gate_accepts_any_scoring` (gate --set takes the last scoring whatever the file) | `test_backtest_sealed_test_scores_once_and_the_gate_command_checks_it_against_the_ledger` |
| `k2_cli_split_counts_every_attempt` (aborted attempts counted) | `test_backtest_split_counts_the_scorings_the_ledger_refuses_through_its_public_reading` |
| `k3_claim_exist_ok` | `test_backtest_probe_checks_every_candidate_before_freezing_and_never_the_sealed_test_after` |
| `k3_claim_check_then_create` (the old check-then-create, with a 50 ms gap) | `test_two_evaluate_commands_started_at_the_same_moment_keep_their_outputs_apart` |
| `k3_no_cleanup_on_refusal` | `test_the_cli_refuses_a_sealed_scoring_with_the_selfcheck_off_before_any_model_call` |

`btcli/k4_result.txt` is the first run, before the ordering fix. Four mutants there (8, k1, `k2_cli_gate...`,
`k3_claim_check...`) were caught only by the then-failing property test. That is why the table cites the second run.

### Gate and smoke (backtest-cli unit)

The unit's last code or test change was `tests/test_backtest.py`, at 03:38:47 UTC.

- **Copy of HEAD with this unit's five code and test files** (`btcli/gate_overlay.txt`): `bash scripts/check.sh -o
  addopts= -q -p no:cacheprovider -rfEX` gave `608 passed in 207.09s`, exit 0. That is 603 plus 5 new tests, with no
  xfail and no skip.
- **Shared tree, run twice** (`btcli/gate1.txt`, `btcli/gate2.txt`, the second at 03:42-03:46 UTC): `1 failed, 621
  passed` both times. Every test in this unit's files passed.
  - The one failure is `tests/test_security.py::test_claude_cli_child_gets_the_prompt_on_stdin_and_an_env_without_secrets`.
  - Its error is `GatewayError: refusing to call the claude CLI for role 'worker' with no system prompt`, from
    another unit's in-progress `gateway.py` change (open-items C12, L5). The test sends `system=""`.
  - Neither file is this unit's to edit.
- **`bash scripts/smoke_cli.sh <empty dir>` on the shared tree**: exit 0, "every step exited as expected", in 64 s
  (`btcli/smoke.txt`). The refused second sealed scoring left no empty `set-test-2` folder behind.
- **No existing assertion was removed or loosened.** Changes to existing tests:
  - two assertion blocks added to existing tests: the forced re-score's head, and the refusal's leftover folder;
  - `example` added to the hypothesis import.

## Backtest-problems unit (12-15): the probe's problem channel, cache classes, paired Spearman pin

Files: `src/ideasim/backtest.py`, `tests/test_backtest.py`, this note. `sim.py` and `tests/test_integration.py` are
unchanged: MockSim's probe answer did not have to change, because the CLI test uses a MockSim subclass. Evidence files
are under `/tmp/claude-0/s/211866069032/scratchpad/btprob/` (named `btprob/...` below).

### What changed

1. **The probe can report a broken item (harness-audit F7, item 7).** The probe runs unattended over every item
   before a set is frozen, the last point at which a broken item can be fixed or dropped.
   - `PROBE_TEMPLATE` gains one sentence after the `Return JSON` object: `If the item itself looks broken (the
     outcome question is ambiguous, or the title and brief describe different ventures), add "problems": ["one
     sentence"].` The template grows from 459 to 614 characters. `PROBE_SYSTEM` is unchanged.
   - `parse_probe` reads `problems` as the planner and the drafter do: since the integration round, all three use
     `gateway.one_line_items`. A string is one problem; a list is kept; any other value, and any list item that is
     not a string, becomes its JSON on one line. A null item is skipped. (Before that round, a non-string list item
     was kept as its Python `str()`.) Blank entries are dropped. Each problem is collapsed to one line,
     passed through `gateway.redact`, then cut to 300 characters (redaction comes before the cut, so a secret that
     straddles the cut is still caught). At most 3 are kept. The key is added only when at least one problem is
     left, so an answer without problems has exactly its old shape.
   - Problems never touch `knows`, `outcome`, `evidence`, `dropped` or `reason`.
   - `probe_problems(rows)` gives one line per problem, `<item id> (<model>): <problem>`, for the CLI summary.
   - `_probe_summary` adds `items_with_problems` (item ids, in id order), so `evaluate` also records the sealed and
     scored items a probe model flagged. `metrics.md` names them under "Leakage probe" when there are any.
   - Where the owner reads them: `leakage.jsonl` (both `backtest probe` and `backtest evaluate`), under each model's
     answer; `metrics.json` and `metrics.md` for `evaluate`. The `backtest probe` printout needs a `cli.py` change,
     which is not this unit's file. The exact change and its test are under "Exact wiring (this unit)" below.
2. **The per-role cost summary shows caching (item 5).** `_cost` also sums `cache_read_tokens` and
   `cache_write_tokens` per role, reading a missing field as 0 (usage logged before F12). `by_role` gains
   `cache_read_tokens_per_run` and `cache_write_tokens_per_run`. `tokens_per_run` is unchanged, since `input_tokens`
   already includes both cache classes. The `metrics.md` cost table gains "of which cache read" and "of which cache
   write" columns, as `report.py` has.
3. **`paired_spearman`'s pairing is pinned.** No behaviour change. With one resample index for both predictors, two
   predictors with the same ranking have the same correlation in every resample, so the interval is exactly
   [0, 0]. With separate resamples it is about 0.8 wide.

### Red then green

- **Red** (`btprob/red.txt`, tests written before any code change): `10 failed, 10 passed`. Every new-behaviour test
  failed for the expected reason: no sentence in the prompt, `KeyError: 'problems'`, the probe file's answers
  without problems, `KeyError: 'items_with_problems'`, `KeyError: 'cache_read_tokens_per_run'`. The 10 that passed
  pin behaviour that must not move: the 8 cases of
  `test_a_probe_reply_without_problems_parses_to_exactly_the_old_shape` and the 2 cases of
  `test_paired_spearman_resamples_both_predictors_with_one_index`. Each of them fails on a mutant below.
- **Green** (`btprob/green.txt`): `20 passed`. The four test files that touch the backtest
  (`test_backtest.py`, `test_integration.py`, `test_cli.py`, `test_harness.py`): `221 passed`
  (`btprob/related.txt`).
- **The pairing mutant survived every test before this unit.** On a copy with separate resamples for a and b
  (`spearman_two_draws` below), the full suite gave `1 failed, 676 passed`
  (`btprob/mut_sep_fullsuite_before_newtest.txt`). The one failure is a copy artifact: `specs/` was not copied, so
  `test_spec_and_checker_stay_in_step` raised `FileNotFoundError`. Later copies include `specs/`.

### Mutants (each on a copy of the tree, `PYTHONPATH` on the copy's `src`)

`btprob/mutants.py` holds each mutant as an exact text replacement; `btprob/run_mutants.sh` runs the 20 new tests
on each copy (`btprob/mutants_result.txt`). All 18 were caught; the unmutated copy passed all 20.

| Mutant | Caught by |
|---|---|
| `no_redact`: problems not passed through `redact` | `test_probe_problems_are_redacted_one_line_each_and_capped_at_three_of_300_characters` |
| `cut_then_redact`: cut to 300, then redact | same (a secret starting at character 290 leaks as `sk-ant-api`) |
| `no_300_cap` | same |
| `no_3_cap` | same |
| `no_one_line`: newlines kept | same, `test_a_probe_problem_in_another_shape_is_kept_not_dropped[given2-want2]`, the CLI file test |
| `always_key`: `problems` added even when empty | all 8 cases of `test_a_probe_reply_without_problems_parses_to_exactly_the_old_shape`, the CLI file test |
| `other_shape_dropped`: an object value is dropped | `test_a_probe_problem_in_another_shape_is_kept_not_dropped[given1-want1]` |
| `problems_unset_knows`: a problem sets `knows` false | `test_problems_never_change_knows_outcome_or_the_leak_decision` |
| `problems_drop_item`: a problem drops the item | same, and the CLI file test |
| `summary_ignores_problems` | `test_problems_never_change_knows_outcome_or_the_leak_decision` |
| `md_hides_problems` | `test_e2e_metrics_show_the_cache_classes_by_role_and_which_items_a_probe_model_reported` |
| `template_unchanged` | `test_the_probe_prompt_ends_with_one_sentence_that_invites_a_problems_list` |
| `cost_no_cache` | `test_the_per_role_cost_summary_shows_cache_reads_and_writes_and_reads_old_rows_as_zero` |
| `cost_strict_keys`: `r["cache_read_tokens"]` (an old row raises `KeyError`) | same |
| `cost_read_write_swapped` | same |
| `md_no_cache_columns` | `test_e2e_metrics_show_the_cache_classes_by_role_and_which_items_a_probe_model_reported` |
| `spearman_two_draws`: two index draws from one generator | `test_paired_spearman_resamples_both_predictors_with_one_index[binary, continuous]` |
| `spearman_two_seeds`: a generator per predictor, seeds `seed` and `seed + 1` | same |

### What a template change could invalidate (checked, nothing is)

`btprob/b5_check.py` printed the same lines before and after the change (`btprob/b5_before.txt`,
`btprob/b5_after.txt`), except the two that have to move: the probe request's replay key and the template's hash.

- **Frozen set** `fixtures/backtest/synthetic-v1`: the sha256 of all five files is unchanged, `load_frozen` passes,
  and the fingerprint is still `eeaa409d...ca059`. The manifest covers `items.jsonl` and `split.json` only, so no
  prompt text is in it.
- **Sealed ledger:** the genesis line and head (`80e2c509...d18da6`) are unchanged, the chain checks, and it holds
  no scoring. `VERSION` stays `ideasim-backtest-0.1`: nothing compares it on load, and the genesis line records the
  version that froze the set. `backtest gate` re-derives a verdict from comparisons, failures and the self-check,
  not from the leakage or cost blocks, so a metrics.json written before this change still reads.
- **Recorded-backend keys:** `Request.key()` hashes role, model, system prompt and prompt, so every probe request's
  key changes (`bfad4a43...` to `e61c3064...` for `syn-001` on Opus). A scan of every `.json` and `.jsonl` file in
  the working tree (`.venv`, `models`, `.git` and `.hypothesis` excluded) found no recorded-backend row at all, and
  `fixtures/replies/` is empty. A recording kept outside the repository would raise `MissingRecording` on replay,
  which fails loudly.
- `git status --short fixtures/` is empty.

### Exact wiring (this unit): the `backtest probe` printout

`cli.py` belongs to another unit. `btprob/cli_probe_problems.patch` is the change as a unified diff; `git apply
--check` accepts it on the shared tree. It prints the problems after the dropped items and before `details:`:

```python
    problems = bt.probe_problems(rows)  # a model saw an item that looks broken (harness-audit F7)
    if problems:
        print(f"probe models reported {len(problems)} problem{'s' if len(problems) > 1 else ''} with the items:")
        for line in problems:
            print(f"  {line}")
```

Its test, `btprob/cli_summary_test.py`, goes into `tests/test_backtest.py` at the same time (it uses
`ReportingMock` and `_items` from there); round 2 below puts both in one patch that applies with one command.
Without the `cli.py` change it fails (`btprob/cli_summary_red.txt`); with it, `test_backtest.py`, `test_cli.py` and
`test_integration.py` give `179 passed` on a copy (`btprob/cli_summary_green_count.txt`).
`btprob/cli_summary_demo.txt` is the printout on a six-item set where every probe model flags one item;
`btprob/cli_live_demo.txt` is the same run on the shared tree today, where the problems are in `leakage.jsonl` but
not on screen.

### Gate and smoke (backtest-problems unit)

- **Shared tree, the full gate** (`bash scripts/check.sh -rfE`, run twice): `717 passed in 249.31s`, exit 0
  (`btprob/gate1.txt`, started 06:44:57 UTC), and `717 passed in 281.51s`, exit 0 (`btprob/gate2.txt`, started
  06:49:17 UTC, on the final `backtest.py` and `tests/test_backtest.py`; their md5 sums are in the file). No xfail
  and no skip. 717 is 677 plus this unit's 20 cases plus the tests another unit is adding to `tests/test_dream.py`
  in the same round. The first run began before a whitespace-only fix in `backtest.py` (a space after `"note":`).
- **`bash scripts/smoke_cli.sh <empty dir>`** on the shared tree, after the second gate: exit 0, "every step exited
  as expected", in 2 min 4 s (`btprob/smoke.txt`). Its `backtest probe` step prints no problem line, because the
  plain MockSim reports none.
- **Mutants re-run on a copy of the final tree** (`btprob/mutants_result.txt`): the unmutated copy gave `20 passed`,
  and each of the 18 mutants failed the tests in the table above.

### Existing tests

No existing assertion was removed or loosened, and no existing test was edited. Ten tests were added (20 cases
with their parameters), plus the `PLAIN`, `SECRET`, `_reply` and `ReportingMock` helpers.

### Round 2 (after the independent check): the `backtest probe` printout

The check found every criterion met except one part of B2. Problems reach the probe output file (`leakage.jsonl`),
`metrics.json` and `metrics.md`, but the summary that `backtest probe` prints does not list them. That summary is
printed by `_bt_probe` in `src/ideasim/cli.py`, which is not this unit's file. No source or test file changed in
round 2; only this note did. Evidence files for round 2 are under `/tmp/claude-0/s/211866069032/scratchpad/bp2/`
(named `bp2/...` below).

Two ways to get the problems on screen from this unit's files were considered and rejected:

- **`leakage_probe` prints the problems itself.** `backtest.py` prints nothing today: it returns data or raises
  `BacktestError`, and `cli.py` decides what the owner sees. A print in the library would also fire inside
  `evaluate` and in every test that probes, and would put the lines before `probed N items`. It would get past the
  ownership rule rather than make the change the criterion names.
- **Folding the problems into `reason`.** `reason` records the leak decision, which problems must never change (B1).
  The CLI also prints `reason` only for dropped items, so a problem with a kept item would still not show.

So the printout stays routed to the orchestrator, now as one patch that holds the `cli.py` change and its test.

- **The patch:** `bp2/cli_probe_problems_with_test.patch`. The `cli.py` hunk is the same as round 1's
  `btprob/cli_probe_problems.patch`. The test, `test_the_probe_command_prints_each_problem_a_probe_model_reports`, is
  inserted in `tests/test_backtest.py` right after
  `test_a_problem_a_probe_model_reports_reaches_the_file_the_probe_command_writes`. From the repository root:
  `git apply /tmp/claude-0/s/211866069032/scratchpad/bp2/cli_probe_problems_with_test.patch`. `git apply --check -v`
  accepts both hunks on the shared tree.
- **What the test checks:** a run with the plain mock prints no line with "problem". A run with `ReportingMock` prints
  `probe models reported 3 problems with the items:` and one indented line per probe model,
  `<item id> (<model>): <problem>`, with the problem on one line. All of it comes before `details:`.
- **Red, then green, on copies of the shared tree** (`bp2/red`, `bp2/green`; `PYTHONPATH` on each copy's `src`): with
  the test only, it fails (`1 failed, 1 passed`; the output has no problem lines, `bp2/red.txt`). With the whole
  patch it passes (`2 passed`, `bp2/green.txt`).
- **Mutants of the `cli.py` hunk** (`bp2/cli_mutants.py`, `bp2/cli_mutants.txt`), each on a copy of `bp2/green`. The
  new test fails on every one: the header printed with no problems; the block printed after `details:`; only the
  first problem printed; problems taken from dropped items only.
- **The full gate on the patched copy** (`bp2/gate_green.txt`): `718 passed in 272.64s`, exit 0. That is the shared
  tree's 717 plus the new test.
- **The shared tree today:** the full gate gives `717 passed in 273.57s`, exit 0 (`bp2/gate_shared.txt`, with the
  md5 sums of `backtest.py`, `tests/test_backtest.py` and `cli.py` it ran on). `bash scripts/smoke_cli.sh` on an
  empty folder gives "every step exited as expected", exit 0, in 2 min 3 s (`bp2/smoke.txt`).
- **B5 again:** `btprob/b5_check.py` on the shared tree prints exactly `btprob/b5_after.txt` (`bp2/b5_now.txt`): the
  same fixture hashes, fingerprint, ledger genesis and head, and probe key. No `.json` or `.jsonl` file in the working
  tree holds a `leak_probe` row (`.venv`, `.git`, `models` and `.hypothesis` excluded), and `fixtures/replies/` is
  empty.

### Round 3 (after the second check): the printout still waits on `cli.py`

The second check found the same gap and nothing else. B1 and B3 to B6 hold, and it caught all 33 of its mutants of
`backtest.py` and its 3 pairing mutants. The summary that `backtest probe` prints comes from `_bt_probe` in
`src/ideasim/cli.py`, which is unchanged since 3a6b55e (md5 `af3d639a...`). The check applied the routed patch to a
copy, where the gate passed with 718 tests, and wrote that B2 stays unmet until the orchestrator applies it. No
source or test file changed in round 3; only this note did. Evidence for round 3 is under
`/tmp/claude-0/s/211866069032/scratchpad/bp3/` (named `bp3/...` below).

**Why nothing changed in this unit's files.** Round 2 rejected two options, for the reasons given there. Round 3
considered one more: adding the CLI test to `tests/test_backtest.py` now, without its `cli.py` hunk. As a plain test
it fails the gate. As an `xfail` it would be the gate's only expected failure, and it would hide the gap instead of
closing it. So the test stays with its `cli.py` hunk, and the change stays with the orchestrator.

**The change to apply.** This is all of `bp2/cli_probe_problems_with_test.patch`, written out here because a scratch
folder can be cleared. From the repository root, `git apply
/tmp/claude-0/s/211866069032/scratchpad/bp2/cli_probe_problems_with_test.patch` applies it. Or by hand:

1. In `src/ideasim/cli.py`, `_bt_probe`, insert these lines after the `for r in dropped:` loop and before
   `print(f"details: {out / 'leakage.jsonl'}")`:

   ```python
       problems = bt.probe_problems(rows)  # a model saw an item that looks broken (harness-audit F7)
       if problems:
           print(f"probe models reported {len(problems)} problem{'s' if len(problems) > 1 else ''} with the items:")
           for line in problems:
               print(f"  {line}")
   ```

2. In `tests/test_backtest.py`, insert this test right after
   `test_a_problem_a_probe_model_reports_reaches_the_file_the_probe_command_writes`:

   ```python
   def test_the_probe_command_prints_each_problem_a_probe_model_reports(tmp_path, capsys, monkeypatch):
       from ideasim import cli
       items = _items(3, 3)
       sd = _write_set(tmp_path / "candidates", items)
       rc = cli.main(["backtest", "probe", str(sd), "--backend", "mock", "--out", str(tmp_path / "plain")])
       assert rc == 0 and "problem" not in capsys.readouterr().out  # the plain mock reports none
       monkeypatch.setattr(sim, "MockSim", ReportingMock)  # what `--backend mock` builds
       rc = cli.main(["backtest", "probe", str(sd), "--backend", "mock", "--out", str(tmp_path / "out")])
       out = capsys.readouterr().out
       assert rc == 0
       broken = next(i.id for i in items if i.title == "T2")
       models = bt.default_probe_models()
       lines = [f"  {broken} ({m}): The title names one venture and the brief another." for m in models]
       assert f"probe models reported {len(models)} problems with the items:\n" + "\n".join(lines) + "\n" in out
       assert out.index("problems with the items") < out.index("details:")
   ```

**Evidence, on the shared tree as it stands today** (the md5 sums it ran on are in `bp3/gate_shared.txt`):

- `git apply --check -v` on the shared tree accepts both hunks.
- **Red, then green, on fresh copies of today's tree** (`bp3/red`, `bp3/green`). Each copy has `PYTHONPATH` on its
  own `src`, links `models`, and leaves out `.git`, `.venv`, `private/` and caches. With the test hunk only, the
  result is `1 failed, 1 passed`: the output has `no model named an outcome correctly` and `details:`, and no
  problem line (`bp3/red.txt`). With the whole patch, `2 passed` (`bp3/green.txt`).
- **The printout itself** (`bp3/demo.py`, six candidate items, where `ReportingMock` has every probe model flag
  `s-002`). On the shared tree the command prints three lines, and the three problems are only in `leakage.jsonl`
  (`bp3/demo_shared.txt`). On the patched copy, these four lines come between `no model named an outcome correctly`
  and `details:` (`bp3/demo_green.txt`):

  ```
  probe models reported 3 problems with the items:
    s-002 (claude-haiku-5-5): The title names one venture and the brief another.
    s-002 (claude-opus-5-5): The title names one venture and the brief another.
    s-002 (claude-sonnet-5-5): The title names one venture and the brief another.
  ```

- **Round 2's four `cli.py` mutants, re-run on the patched copy of today's tree** (`bp3/cli_mutants.txt`): the new
  test fails on each one.
- **The full gate on the patched copy** (`bp3/gate_green.txt`, the copy's md5 sums included): `718 passed in
  231.26s`, exit 0, with no skip or xfail. That is the shared tree's 717 tests plus the new one.
- **The full gate on the shared tree**, run twice: `bash scripts/check.sh -rfEsx -q` printed 717 dots and nothing
  else, exit 0 (`bp3/gate_shared.txt`; the second `-q` hides the count line). `bash scripts/check.sh -rfEsx` gave
  `717 passed in 257.46s`, exit 0, with no skip or xfail (`bp3/gate_shared2.txt`). The md5 sums of `backtest.py`,
  `tests/test_backtest.py` and `cli.py` are the same before and after each run, and the same as round 2's.
- **Smoke:** `bash scripts/smoke_cli.sh` on the empty folder `bp3/smoke_empty` gives "every step exited as
  expected", exit 0, in 68 s (`bp3/smoke.txt`, `bp3/smoke_transcript.txt`). Its `backtest probe` step prints the
  same three lines as before, because the plain MockSim reports no problem.
- **B5 again:** `btprob/b5_check.py` on the shared tree prints exactly `btprob/b5_after.txt` (`bp3/b5_now.txt`).
  Against `btprob/b5_before.txt`, only the probe request key and the template's hash differ. `git status --short
  fixtures/` is empty, and `fixtures/replies/` is empty. No `.json` or `.jsonl` file in the working tree holds a
  `leak_probe` row (`.venv`, `.git`, `models`, `.hypothesis` and `private` excluded; the `private` files were searched
  separately, with the same result).

### Applied at integration (12-15, orchestrator)

- **The `backtest probe` printout (B2).** The routed patch is applied as written. Its test failed on the shared tree
  with only the test hunk applied, and passed once the `cli.py` hunk was in. B2 is now met.
- **The second check's three test gaps are pinned.**
  - `test_probe_problems_lists_every_problem_of_every_answer_by_item_then_model`: an answer with two problems gives
    two lines, and a `None` answer gives none. This catches `a.get("problems", ())[:1]`.
  - A new loop in `test_the_per_role_cost_summary_shows_cache_reads_and_writes_and_reads_old_rows_as_zero` runs
    `[new, old]` and `[new, new, old, old]`. This catches assignment in place of the sum.
  - A new case in `test_a_probe_problem_in_another_shape_is_kept_not_dropped`: `["", " ", "\n", "the fourth entry
    is real"]` keeps the fourth entry. This catches the cap being applied before blanks are dropped.
- **Problems cannot drive a terminal.** `parse_probe` now passes each problem through `gateway.one_line`, which
  works in this order:
  1. Collapse whitespace.
  2. Show each C0 or C1 control character, and each bidi control character, as U+FFFD.
  3. Redact.
  4. Cut to 300 characters.

  An escape sequence in a problem (to clear the screen, or OSC 52 to set the clipboard) prints as visible, inert
  text. The new case in the same parametrized test failed before the change.

### Second integration round (12-15, after an independent spec and standards check)

- **Evidence is one line with no control character.** A hit's evidence is printed by `backtest probe` as the drop
  reason, a few lines above the problems. The check reproduced a raw OSC 52 clipboard write, a screen clear, a forged
  output line and an RLO character through it. `parse_probe` now keeps evidence as `gateway.one_line(evidence, 300)`.
  Tests: `test_probe_evidence_is_one_line_that_cannot_drive_the_owner_s_terminal`, and
  `test_the_probe_command_prints_one_problem_in_the_singular_and_no_control_character`, which runs the command through
  `cli.main` and also pins the singular "1 problem" wording.
- **Problems are read by the shared `gateway.one_line_items`.** It handles a non-string list item as JSON and skips a
  null item. An item with nothing visible (only control or format characters) is skipped before the cap, so three
  such items cannot crowd out a real one. New cases are in the parametrized shape test.
- **The model-order pin.** `test_probe_problems_lists_every_problem_of_every_answer_by_item_then_model` now has two
  models on one item, given out of order, so a mutant that drops `sorted()` fails.
- **Limit, not changed.** A probe reply whose `knows` or `outcome` is invalid still parses to `None`, and any
  problems in it are lost. The answer counts as unparseable, which the summary reports. Keeping them would change
  the `None` contract that the leak decision and the counts rely on. The template limits `outcome` to yes, no or
  unknown.


### Third check (2026-12-15)

- **Evidence of any shape.** `parse_probe` reads `evidence` as `""` when it is `null`, as itself when it is a
  string, and as JSON (`ensure_ascii=False`) otherwise, then `gateway.one_line(…, 300)`. A dict or a list no longer
  prints as a Python repr. Tests: the evidence cases in `tests/test_backtest.py`.
