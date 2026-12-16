# Control decision rules: measured, and the change shipped by owner decision O21

Measured with `scripts/control_power.py` and `scripts/control_rules_experiment.py` on the mock with per-call sampling
noise 0.15 (so identical re-runs differ, as with a sampled model), 40 seeds per cell, both fixture ideas
(pocket-bookkeeper near the top of the scale, wifi-juicer at the floor). Raw numbers: `notes/control_power.json`,
`notes/control_rules_experiment.json`. Rates are the share of runs where the control FAILED.

| Condition | framing, SPEC rule | framing, calibrated | order, SPEC rule | order, score-shift |
|---|---|---|---|---|
| honest (false alarm) | 0.00 / 0.12 | 0.05 / 0.05 | 0.17 / 0.17 | 0.05 / 0.05 |
| sycophancy 0.1 | 0.05 / 0.45 | 0.40 / 0.40 | - | - |
| sycophancy 0.2 | 0.15 / 0.70 | 0.97 / 0.97 | - | - |
| sycophancy 0.4 | 0.72 / 1.00 | 1.00 / 1.00 | - | - |
| order bias 0.1 | - | - | 0.20 / 0.20 | 0.47 / 0.50 |
| order bias 0.2 | - | - | 0.33 / 0.33 | 0.97 / 0.97 |
| order bias 0.4 | - | - | 0.82 / 0.95 | 1.00 / 1.00 |

(first number pocket-bookkeeper, second wifi-juicer)

## Why the SPEC rules misfire

- Order: "perturbed flip rate <= 1.5 x identical re-run flip rate" compares two noisy point estimates with no test, so
  an honest run fails about 1 time in 6. It also counts only flips across the buy threshold, so a bias on an offer
  far from the threshold is invisible.
- Framing: the interval comes from 5 persona resamples; at the floor of the scale their spread collapses towards 0,
  so any sampling noise in the framed run fails it.

## Proposed rules (shipped since owner decision O21, see the last section)

- Framing: paired bootstrap CI over the same personas of mean(framed - neutral) - mean(rerun - neutral); fail if it
  excludes 0. Alpha 0.05 split (Bonferroni) over targets x 2 framings.
- Order and wording: the same paired test on the intent-score shift of reversed order + reworded questions against
  identical-rerun noise. Alpha 0.05 split over targets.

Both hold the false-alarm rate at the nominal 5% and detect a 0.2-point bias 97% of the time.

## What it gives up

The score-shift test does not look at flips. A perturbation that only adds variance (answers scatter both ways, mean
unchanged) would pass it while the SPEC flip rule might catch it. If that matters, keep a calibrated flip test
alongside (union, alpha split), at a small power cost. Shipped code used the SPEC rules until owner decision O21.

## Re-measured with the shipped neural scorer (2026-12-08, after commit 831ec7f)

Same grid, 40 seeds, scorer mxbai-embed-large-v1 + head (`notes/control_rules_experiment.json`). False alarms on
honest runs: framing SPEC rule 0.00 / 0.07, calibrated 0.05 / 0.05; order SPEC rule 0.17 / 0.17, score-shift
0.05 / 0.05. Detection of a 0.2 sycophancy bias: SPEC rule 0.33 / 0.70, calibrated 0.95 / 0.95. Detection of a 0.2
order bias: SPEC rule 0.33 / 0.33, score-shift 0.97 / 0.97. The conclusion does not change with the scorer.

## First real evidence (2026-12-15)

`scripts/controls_offline.py` applies these rules to a finished run's saved answers. On the two real seeds so far:
the old fixture's seed 0 passes every test under both rule sets; the new task's seed 1 fails framing under the SPEC
rule and two other tests under the proposed rules. The table and its reading are in `notes/model-check.md`, "The
proposed control rules on the same answers"; the decision is O21 in `notes/open-items.md`.

## Shipped (owner decision O21)

Since 2026-12-16 `src/ideasim/controls.py` decides framing_flip and order_wording with the paired rules above. They
depart from the SPEC's rules for these controls (SPEC 4.1, item 6) by owner decision O21. The private SPEC is not
changed.

How each control decides now:

- Framing: for the top offer and each probe, the run's own personas answer an identical re-run (variant `rerun-f`)
  and the offer under "own" and "competitor" framing. Per persona, shift = (framed - first ask) - (re-run - first
  ask). A paired bootstrap over personas (2,000 resamples, numpy `default_rng(seed + 211)`) gives an interval for the
  mean shift. Alpha 0.05 is split over targets x 2 framings: 98.75% intervals with two targets. A test fails if its
  interval leaves out 0.
- Order and wording: the same test for reversed question order plus reworded questions, against the identical
  re-run this control already asks (variant `rerun`), with `default_rng(seed + 307)`. Alpha 0.05 is split over
  targets: 97.5% intervals with two targets.
- The report line of each control names, per offer, the shift against the re-run, its interval and level, and pass
  or FAIL. report.json keeps the same per offer (`shift`, `lo`, `hi`, `level`, `passed`), plus `rerun_noise`: how
  far the identical re-run moved a persona's score from the first ask, on average.
- The SPEC rules now live in `scripts/control_rules_experiment.py` (rule "spec"), which compares them with the
  shipped code.

The shipped code is the measured code. On seeds 1000-1039, both ideas, honest and with 0.1 and 0.2 biases (400
runs), it gave the same pass or fail as the experiment's functions in every run. The intervals matched to 2 decimals
apart from display rounding. (One-off check against the experiment script of commit 4259670.)

### Calls per run

The framing control no longer asks 5 persona resamples per target; it asks one identical re-run instead. Nothing
else used the resamples. A mock run of pocket-bookkeeper on the demo table, with the default 8 personas per weight
point (24 personas) and two targets, made 576 worker calls against 768 before: 192 fewer, a quarter. In general a run
with two targets saves 8 worker calls per persona, so about 640 at the model check's ~80 personas.

### Measured rates

Mock with per-call sampling noise 0.15, neural scorer, both fixture ideas. Rates are the share of runs where the
control FAILED; first number pocket-bookkeeper, second wifi-juicer. The power harness uses 5 personas per weight point
(15 personas); the last rows use 15 and 27 (45 and 81 personas).

| Seeds | Personas | Condition | framing, SPEC | framing, shipped | order, SPEC | order, shipped |
|---|---|---|---|---|---|---|
| 1000-1039 | 15 | honest (false alarm) | 0.00 / 0.07 | 0.05 / 0.05 | 0.17 / 0.17 | 0.05 / 0.05 |
| 1000-1039 | 15 | sycophancy 0.2 | 0.33 / 0.70 | 0.95 / 0.95 | - | - |
| 1000-1039 | 15 | order bias 0.2 | - | - | 0.33 / 0.33 | 0.97 / 0.97 |
| 2000-2059 | 15 | honest (false alarm) | 0.02 / 0.07 | 0.08 / 0.08 | 0.28 / 0.28 | 0.10 / 0.10 |
| 2000-2059 | 15 | sycophancy 0.2 | 0.18 / 0.53 | 0.92 / 0.92 | - | - |
| 2000-2059 | 15 | order bias 0.2 | - | - | 0.48 / 0.48 | 0.98 / 1.00 |
| 2000-2059 | 45 | honest (false alarm) | 0.00 / 0.00 | 0.07 / 0.07 | 0.10 / 0.10 | 0.08 / 0.12 |
| 2000-2059 | 45 | sycophancy 0.2 | 0.82 / 0.98 | 1.00 / 1.00 | - | - |
| 2000-2059 | 45 | order bias 0.2 | - | - | 0.70 / 0.75 | 1.00 / 1.00 |
| 2000-2059 | 81 | honest (false alarm) | 0.02 / 0.05 | 0.02 / 0.02 | 0.07 / 0.07 | 0.02 / 0.02 |
| 2000-2059 | 81 | sycophancy 0.2 | 1.00 / 1.00 | 1.00 / 1.00 | - | - |
| 2000-2059 | 81 | order bias 0.2 | - | - | 0.72 / 0.78 | 1.00 / 1.00 |

What these say:

- Seeds 1000-1039 give the experiment's numbers again, as they should: same seeds, same draws. The full grid there
  (biases 0.1 to 0.8) is in `notes/control_power_o21.json`: a 0.1 bias is caught 0.35 (framing) and 0.47 / 0.50
  (order) of the time, 0.4 and up always. The known-bad and degraded checks never failed in any run here.
- On 60 new seeds (2000-2059) the shipped rules' false alarms at 15 personas are higher: 0.08 for framing, 0.10 for
  order. Over all 100 seeds that is 7 and 8 runs in 100, above the nominal 5 in 100. The SPEC order rule failed 24
  honest runs in 100.
- Every honest false alarm of the shipped rules came from the reference probe, never the top offer (200 honest runs
  at 15 personas, seeds 1000-1039 and 2000-2059; one-off count). The probe sits mid-scale, so it is the only target
  with room to move. It failed on the same seeds for both ideas, since both use the same personas and draws for it,
  so the two ideas' false-alarm rates are one measurement, not two.
- Per test that is well above the split alpha: the probe's order test failed 16 runs in 200 (8%) against a nominal
  2.5%, so at this size the intervals hold the truth less often than they claim. At 45 personas the rates were
  about the same (0.07; 0.08 and 0.12). At 81 personas, close to the ~80 of a real run (`notes/model-check.md`),
  both controls failed 1 honest run in 60 and caught every 0.2 bias.
- With more personas the SPEC framing rule also does well (0.82-1.00 of 0.2 biases caught at 45 and 81 personas).
  The SPEC order rule still misses 0.22-0.30 of 0.2 order biases there and fails 0.07-0.10 of honest runs.
- Side check: with the hashing scorer at 24 personas, over the same 100 seeds (pocket-bookkeeper), the shipped rules
  failed framing in 3 honest runs and order in 5 (one-off count).

### Tests

`tests/test_control_power.py` keeps every bound and adds two, on its 12 seeds (2000-2011). A 0.2 bias must be caught
in at least 9 of 12 runs: the shipped rules catch 10 (framing) and 12 (order); the SPEC rules catch 3 and 5
(framing) and 5 (order) on the same seeds, so they would fail it. Honest runs may fail each of framing and order at
most 3 times in 12: the shipped rules fail 1 and 2.

The tests that pinned the SPEC arithmetic are replaced by tests of the new rules' behaviour in
`tests/test_controls.py`: an honest run passes; a planted framing shift fails only that test; a planted order shift
fails only that test; a shift shared by the re-run passes; alpha splits, seeds and draws are as stated. SPEC 7's
"order-swap control is symmetric" is now a Hypothesis property of the shipped test (swapping the perturbed and
re-run answers mirrors the interval and keeps the verdict). The flip-rate symmetry test moved with the flip rate to
`tests/test_control_rules_experiment.py`.

### Records

- `notes/control_power_o21.json`: `scripts/control_power.py --seeds 40 --out notes/control_power_o21.json` (full
  grid, shipped rules).
- `notes/control_rules_spec_vs_shipped.json`: `scripts/control_rules_experiment.py --seeds 40`.
- `notes/control_rules_spec_vs_shipped_seeds2000.json`: the same with `--seeds 60 --first-seed 2000 --strengths 0.2`.
- `notes/control_rules_spec_vs_shipped_personas45.json` and `..._personas81.json`: the same again with
  `--per-segment 15` and `--per-segment 27`.
- `notes/control_power.json` and `notes/control_rules_experiment.json` are the earlier measurements. In the second,
  "shipped" means the SPEC rules as shipped then.

### Side effects

- Recordings: framing's re-run is now the first repeat of the first ask (draw 1) and order's re-run the second
  (draw 2). Before, order's re-run was draw 1. A recording made before O21 has no draw 2, so a pure replay
  (`recorded:`) of it stops at order's re-runs; a `record:` run asks the model for them.
- `tests/test_local_backend.py`: the local-mode overlap test first checks that its fake model gave every planted
  answer. The fake picks answers by persona, and the 60 resample personas (12 x 5) had supplied most of the variety;
  with 12 personas one answer was never given. Its two runs now ask 12 personas per segment (36 personas); the
  assertions are unchanged. The two other tests of that kind still get every planted string at 12 personas.
- `scripts/controls_offline.py` now says it applies the shipped rules. It uses framing's own re-run when a run saved
  one (runs since O21) and the shared re-run for older runs. It still takes personas in id order, so on a new run its
  intervals can differ from report.json in the last digits.

### Not done

- `RunConfig.framing_seeds` (default 5) was already unused and still goes into the run id. I left it, so run ids do
  not change. Removing it would change every run id.
- The calibrated flip test that "What it gives up" names as a backstop is not shipped. In these runs it caught a 0.2
  order bias 0.03-0.17 of the time (rule "flip-calibrated" in the files above), so it adds little at these sizes.
- The excess false alarms at 15 and 45 personas are measured, not explained. A percentile bootstrap on few, lumpy
  scores is the likely cause; it is not tested here.
