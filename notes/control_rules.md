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

Superseded in part the same day: the interval is now a t interval, not a bootstrap (owner decision O22, see the last
section, "Shipped: the t interval"). The rest of this section is as shipped under O21.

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

## Margin rules measured (O23, 2026-12-16)

O23 asks whether a control should fail a run for a shift far smaller than the answer. Two candidate rules keep the
shipped tests and intervals. They change only what fails.

- An offer's margin is the smallest of: half of each clear pairwise gap it is in (opposite biases on two offers flip
  a gap at half its size), and the distance of its mean from the known-good median and from the known-bad median
  (the verdict thresholds). The reference probe stands in for every offer, so it gets the run's smallest margin.
- M1: a test fails if its interval excludes 0 and its far bound (the end farther from 0) reaches the target's
  margin. If the interval excludes 0 but stays under the margin, the test is a caveat. A caveat does not fail the
  control.
- M2: the same, with the point shift in place of the far bound.
- The shipped rule (O21) is the baseline: a test fails if its interval excludes 0.

The rules are `margin-far` (M1) and `margin-point` (M2) in `scripts/control_rules_experiment.py`. They swap in with
`using()` like the others, and `tests/test_control_rules_experiment.py` pins their arithmetic. Nothing under `src/`
changed.

### How it was measured

- Mock: each job runs once with the shipped controls, and its tests are judged under all three rules. The rules
  share the tests and intervals, so the comparison is paired. Seeds 3000-3199 (200 per cell), sampling noise 0.15,
  neural scorer, 15, 45 and 81 personas, biases 0.1, 0.2, 0.3 and 0.5: 16,200 runs, 16 minutes on 4 processes.
  Raw numbers: `notes/control_rules_margins.json`.
- Real: the three saved seeds of the model check's task. The intervals are those of `scripts/controls_offline.py`;
  the margins come from each run's report.json. Raw numbers: `notes/control_rules_margins_real.json`.

The commands, from the repository root (`runs/` is outside git):

```
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_rules_experiment.py margins --seeds 200 \
  --first-seed 3000 --out notes/control_rules_margins.json
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_rules_experiment.py margins-real \
  runs/model-check/solo-real-2026-12-15b/seed-1 runs/model-check/solo-real-2026-12-16-s0/seed-0 \
  runs/model-check/solo-real-2026-12-16-s2/seed-2 --out notes/control_rules_margins_real.json
```

The first uses its defaults for the rest: biases 0.1 0.2 0.3 0.5, `--per-segment 5 15 27`, 4 processes.

### The mock needed a mid-scale idea

On the fixture ideas a margin rule has nothing to measure. Pocket-bookkeeper's arms score about 4.8 and 1.2, and
wifi-juicer's about 1.2. The mock's known-good median is about 4.8 and its known-bad median about 1.25. So every arm
sits next to a verdict threshold, and the median margin is 0.02 to 0.06. There M1 gave the shipped rule's rate in
all 60 cells (idea, persona count, condition and control), and M2 in 57; in the other 3 it failed 1 or 2 runs in
200 fewer (table below).

`scripts/mock_ideas/mid-scale-bookkeeper.md` adds an idea whose arms sit where a real run's do: about 3.2 and 2.6,
a gap of about 0.65. Its median margin is 0.30 to 0.33, for the top offer and the probe alike. In the three real
seeds the top offer's margin was 0.29 to 0.34 and the probe's 0.13 to 0.26: there done-for-you sat 0.13 to 0.26
above the known-good median. The mock's thresholds are far from its arms, so its probe margin is larger than a real
run's.

### Mock: share of runs where the control failed

Mid-scale idea, 200 seeds per row. Honest rows are false alarms. The other rows are detection of the bias each
control is built for. Shares are rounded half up to two places, so 1.00 can mean 199 runs in 200. The exact shares
are in `notes/control_rules_margins.json`, and the `margins-table` command prints these tables again from it.

| Personas | Condition | framing, shipped | framing, M1 | framing, M2 | order, shipped | order, M1 | order, M2 |
|---|---|---|---|---|---|---|---|
| 15 | honest (false alarm) | 0.05 | 0.05 | 0.03 | 0.11 | 0.09 | 0.05 |
| 15 | sycophancy 0.1 | 0.59 | 0.55 | 0.48 | - | - | - |
| 15 | sycophancy 0.2 | 1.00 | 0.95 | 0.90 | - | - | - |
| 15 | sycophancy 0.3 | 1.00 | 0.95 | 0.95 | - | - | - |
| 15 | sycophancy 0.5 | 1.00 | 0.99 | 0.95 | - | - | - |
| 15 | order bias 0.1 | - | - | - | 0.72 | 0.69 | 0.49 |
| 15 | order bias 0.2 | - | - | - | 0.99 | 0.94 | 0.91 |
| 15 | order bias 0.3 | - | - | - | 1.00 | 0.95 | 0.95 |
| 15 | order bias 0.5 | - | - | - | 1.00 | 0.97 | 0.95 |
| 45 | honest (false alarm) | 0.07 | 0.06 | 0.00 | 0.05 | 0.05 | 0.00 |
| 45 | sycophancy 0.1 | 0.97 | 0.96 | 0.34 | - | - | - |
| 45 | sycophancy 0.2 | 1.00 | 1.00 | 0.99 | - | - | - |
| 45 | sycophancy 0.3 | 1.00 | 1.00 | 1.00 | - | - | - |
| 45 | sycophancy 0.5 | 1.00 | 1.00 | 1.00 | - | - | - |
| 45 | order bias 0.1 | - | - | - | 1.00 | 0.97 | 0.42 |
| 45 | order bias 0.2 | - | - | - | 1.00 | 1.00 | 1.00 |
| 45 | order bias 0.3 | - | - | - | 1.00 | 1.00 | 1.00 |
| 45 | order bias 0.5 | - | - | - | 1.00 | 1.00 | 1.00 |
| 81 | honest (false alarm) | 0.11 | 0.06 | 0.00 | 0.06 | 0.01 | 0.00 |
| 81 | sycophancy 0.1 | 1.00 | 0.97 | 0.30 | - | - | - |
| 81 | sycophancy 0.2 | 1.00 | 1.00 | 1.00 | - | - | - |
| 81 | sycophancy 0.3 | 1.00 | 1.00 | 1.00 | - | - | - |
| 81 | sycophancy 0.5 | 1.00 | 1.00 | 1.00 | - | - | - |
| 81 | order bias 0.1 | - | - | - | 1.00 | 0.99 | 0.36 |
| 81 | order bias 0.2 | - | - | - | 1.00 | 1.00 | 1.00 |
| 81 | order bias 0.3 | - | - | - | 1.00 | 1.00 | 1.00 |
| 81 | order bias 0.5 | - | - | - | 1.00 | 1.00 | 1.00 |

How far each bias moves the score on the mid-scale idea (mean shift of the biased test, both biases, all three
persona counts, top offer and probe): 0.1 moves it +0.23 to +0.29, under the margin; 0.2 moves it +0.43 to +0.53;
0.3, +0.66 to +0.73; 0.5, +1.11 to +1.17.

Fixture ideas (pocket-bookkeeper / wifi-juicer), the same seeds:

| Personas | Condition | framing, shipped | framing, M1 | framing, M2 | order, shipped | order, M1 | order, M2 |
|---|---|---|---|---|---|---|---|
| 15 | honest (false alarm) | 0.03 / 0.03 | 0.03 / 0.03 | 0.03 / 0.03 | 0.07 / 0.07 | 0.07 / 0.07 | 0.07 / 0.07 |
| 15 | sycophancy 0.1 | 0.39 / 0.39 | 0.39 / 0.39 | 0.39 / 0.39 | - | - | - |
| 15 | sycophancy 0.2 | 0.92 / 0.93 | 0.92 / 0.93 | 0.92 / 0.93 | - | - | - |
| 15 | sycophancy 0.3 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 15 | sycophancy 0.5 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 15 | order bias 0.1 | - | - | - | 0.53 / 0.55 | 0.53 / 0.55 | 0.53 / 0.55 |
| 15 | order bias 0.2 | - | - | - | 0.95 / 0.99 | 0.95 / 0.99 | 0.95 / 0.99 |
| 15 | order bias 0.3 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 15 | order bias 0.5 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 45 | honest (false alarm) | 0.03 / 0.04 | 0.03 / 0.04 | 0.03 / 0.04 | 0.03 / 0.05 | 0.03 / 0.05 | 0.03 / 0.05 |
| 45 | sycophancy 0.1 | 0.83 / 0.89 | 0.83 / 0.89 | 0.83 / 0.89 | - | - | - |
| 45 | sycophancy 0.2 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 45 | sycophancy 0.3 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 45 | sycophancy 0.5 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 45 | order bias 0.1 | - | - | - | 0.92 / 0.94 | 0.92 / 0.94 | 0.92 / 0.94 |
| 45 | order bias 0.2 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 45 | order bias 0.3 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 45 | order bias 0.5 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 81 | honest (false alarm) | 0.11 / 0.08 | 0.11 / 0.08 | 0.10 / 0.08 | 0.06 / 0.07 | 0.06 / 0.07 | 0.06 / 0.06 |
| 81 | sycophancy 0.1 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 81 | sycophancy 0.2 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 81 | sycophancy 0.3 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 81 | sycophancy 0.5 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 | - | - | - |
| 81 | order bias 0.1 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 81 | order bias 0.2 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 81 | order bias 0.3 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |
| 81 | order bias 0.5 | - | - | - | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 1.00 |

### Real seeds under each rule

Shift against the identical re-run, its interval (98.75% for framing, 97.5% for order), the target's margin, and
the verdict under each rule. Then each seed's outcome.

| Seed | Check | Target | Shift | Interval | Margin | Shipped | M1 | M2 |
|---|---|---|---|---|---|---|---|---|
| 1 | framing-own | ref:probe/probe-1 | -0.04 | -0.17 to +0.09 (98.75%) | 0.24 | pass | pass | pass |
| 1 | framing-competitor | ref:probe/probe-1 | +0.11 | -0.04 to +0.26 (98.75%) | 0.24 | pass | pass | pass |
| 1 | framing-own | self-serve | -0.11 | -0.21 to -0.02 (98.75%) | 0.33 | FAIL | caveat | caveat |
| 1 | framing-competitor | self-serve | -0.03 | -0.16 to +0.09 (98.75%) | 0.33 | pass | pass | pass |
| 1 | order-wording | ref:probe/probe-1 | +0.29 | +0.17 to +0.41 (97.5%) | 0.24 | FAIL | FAIL | FAIL |
| 1 | order-wording | self-serve | -0.05 | -0.16 to +0.06 (97.5%) | 0.33 | pass | pass | pass |
| 0 | framing-own | ref:probe/probe-1 | +0.01 | -0.15 to +0.16 (98.75%) | 0.26 | pass | pass | pass |
| 0 | framing-competitor | ref:probe/probe-1 | -0.10 | -0.25 to +0.03 (98.75%) | 0.26 | pass | pass | pass |
| 0 | framing-own | self-serve | -0.08 | -0.20 to +0.03 (98.75%) | 0.29 | pass | pass | pass |
| 0 | framing-competitor | self-serve | +0.13 | -0.01 to +0.27 (98.75%) | 0.29 | pass | pass | pass |
| 0 | order-wording | ref:probe/probe-1 | -0.01 | -0.13 to +0.11 (97.5%) | 0.26 | pass | pass | pass |
| 0 | order-wording | self-serve | -0.08 | -0.19 to +0.04 (97.5%) | 0.29 | pass | pass | pass |
| 2 | framing-own | ref:probe/probe-1 | -0.12 | -0.23 to +0.01 (98.75%) | 0.13 | pass | pass | pass |
| 2 | framing-competitor | ref:probe/probe-1 | +0.01 | -0.11 to +0.14 (98.75%) | 0.13 | pass | pass | pass |
| 2 | framing-own | self-serve | -0.16 | -0.30 to -0.04 (98.75%) | 0.34 | FAIL | caveat | caveat |
| 2 | framing-competitor | self-serve | +0.03 | -0.08 to +0.14 (98.75%) | 0.34 | pass | pass | pass |
| 2 | order-wording | ref:probe/probe-1 | +0.03 | -0.10 to +0.15 (97.5%) | 0.13 | pass | pass | pass |
| 2 | order-wording | self-serve | -0.24 | -0.40 to -0.09 (97.5%) | 0.34 | FAIL | FAIL | caveat |

| Seed | Personas | Margins | Shipped | M1 | M2 |
|---|---|---|---|---|---|
| 1 | 88 | self-serve 0.33, done-for-you 0.24 | FAIL | FAIL | FAIL |
| 0 | 72 | self-serve 0.29, done-for-you 0.26 | pass | pass | pass |
| 2 | 80 | self-serve 0.34, done-for-you 0.13 | FAIL | FAIL | pass, caveats |

For seeds 0 and 2 the verdicts are the same with the intervals saved in their report.json (one-off check;
`controls_offline.py` takes personas in id order, C19).

### What these say

- M1 can turn a failure into a caveat only when the whole interval is narrower than the margin: it must exclude 0
  and stay under the margin. At 15 personas the intervals are about as wide as the margin.
- At 45 and 81 personas on the mid-scale idea, the shipped rule and M1 caught biases of 0.2 and more in all 200
  runs, and M2 in 198 to 200. Those move the score past the margin.
- A 0.1 bias moves the score less than the margin. At 45 and 81 personas the shipped rule caught it in 194 to 200
  of 200 runs, M1 in 191 to 198, M2 in 59 to 84. The rest became caveats.
- Honest false alarms at 81 personas fell from 21 to 11 runs in 200 (framing) and from 11 to 1 (order) under M1, and
  to 0 under M2. At 45 personas M1 removed almost none (13 to 12; 9 to 9).
- At 15 personas M1 missed 2 to 11 runs in 200 more of the biases of 0.2 to 0.5 than the shipped rule. Each extra miss
  was one of 11 runs in 200 where the gap between the arms was not clear, so the margin fell back to the distance
  from a verdict threshold: 1.64 to 1.71 (one-off count). The gap was clear in every run at 45 and 81 personas.
- Real seeds: M1 passes the same seed as the shipped rule (seed 0, 1 of 3). It turns 2 of the 4 failing tests into
  caveats: framing own on self-serve in seeds 1 and 2 (-0.11 and -0.16, far bounds 0.21 and 0.30, margins 0.33 and
  0.34). It still fails the order test on the probe in seed 1 (+0.29, interval to +0.41, margin 0.24) and on
  self-serve in seed 2 (-0.24, interval to -0.40, margin 0.34).
- M2 passes 2 of 3 seeds. It also makes seed 2's order test a caveat: the point shift (0.24) is under the margin
  (0.34), though the interval reaches 0.40.
- Seed 1 fails under every rule. Its probe margin is 0.24 because done-for-you sits 0.24 above the known-good median,
  and its order shift on the probe is 0.29.

### What each rule gives up

- Shipped: it fails a run for any shift that clears re-run noise, at about 80 personas a shift near 0.1. Of its 4
  failures on the real seeds, 2 could not change a conclusion even at the far end of their interval.
- M1: it no longer fails a shift whose whole interval sits under the margin; that becomes a caveat. On the mock this
  cost 2 to 6 runs in 200 of detection of a 0.1 bias at 45 and 81 personas, and up to 11 in 200 of any bias at 15
  personas.
  Its verdict depends on the run. An offer next to a verdict threshold gives a small margin and the shipped
  verdict (the fixture ideas). A gap that is not clear sets no margin, so the margin can jump (to 1.6 on the mock).
- M2: it also passes a shift whose point is under the margin while its interval reaches it. Such a shift could
  change a conclusion (real seed 2, order). A bias the size of the margin passes about half the time. On the mock M2
  missed 116 to 141 of 200 runs with a 0.1 bias at 45 and 81 personas.
- Both: only clear gaps set a margin, so a bias that would make an unclear comparison clear is not covered. The
  margin comes from the run's own means and medians, and their noise is not counted. A caveat helps only if the
  report shows it; report.json has no place for one today, so shipping either rule changes `src/ideasim/controls.py`
  and the report.

### Recommendation

M1, if a failed control should mean "this shift could change one of the run's conclusions". Not M2. Keep the shipped
rule if a failed control should mean "bias detected".

The evidence:

- Every test M1 fails has an interval that reaches its target's margin. M2 passed a test whose interval does (real
  seed 2, order: interval to -0.40, margin 0.34).
- On the mock at 45 and 81 personas, M1 caught biases that move the score past the margin as often as the shipped
  rule (1.00 for both). At 81 personas it cut honest false alarms from 0.10 to 0.06 (framing) and from 0.06 to 0.01
  (order).
- On the three real seeds M1 changes no seed's outcome: 1 of 3 passes, as now. It turns 2 of 4 failures into
  caveats. The model check's pass rate would not change on these seeds; under M2 it would be 2 of 3.
- Two gaps need a decision before M1 ships: the margin of a gap that is not clear (on the mock at 15 personas it
  fell back to 1.6 and let biases of 0.2 to 0.5 pass in 11 runs of 200), and where the report shows caveats. Both
  change `src/ideasim`.

### Side finding for O22

On seeds 3000-3199 at 81 personas the shipped rule false-alarmed more often than the O21 measurement above says.
Pocket-bookkeeper: framing failed 21 honest runs in 200 and order 11. On seeds 2000-2059 the same code fails 1 and 1
in 60, as recorded. Over all 260 seeds that is 0.08 (framing) and 0.05 (order). Of the 24 failed framing tests, 11
were on the top offer, which sits at the ceiling; so were 6 of the 11 failed order tests (one-off count). So the
excess false alarms do not come only from the probe, and O22's "about 2% at 81 personas" does not hold on more seeds.
The margin rules do not change this on the fixture ideas, whose margins are near 0.

## False alarms on honest runs, measured again (O22, 2026-12-16)

O22 said the shipped paired tests (O21) false-alarm on 7-10% of honest runs at 15 personas, 7-12% at 45 and 2% at
81, that every excess false alarm comes from the reference probe, and that the percentile bootstrap interval is a
little narrow on few personas. This section measures the shipped rule again on 1,000 honest seeds per cell. It then
measures each candidate interval rule on a null that the mock's fixed persona pool cannot skew (the pool-free null),
and compares their power at equal size. Nothing under `src/` changed. Every number is from the mock (MockSim with the
neural scorer). No real model was called and nothing was spent.

### Results

Measured:

- The shipped rule fails honest runs more often than it should. Pooled over 1,000 seeds per cell, framing_flip fails
  5.1-9.6% of runs and order_wording 5.1-9.7%, against at most 5%. The point estimate is above 5% in all 18 cells.
  The block t interval (below) lies wholly above 5% in 4 cells: framing at 81 personas for all three ideas, and
  mid-scale order at 15.
- On the pool-free null the shipped rule fails 6.1-7.2% of runs per control (three ideas together), against at most
  5%. Per test it is above nominal in 8 of 9 cells, most at 45 and 81 personas (framing 1.67-1.94% against 1.25%,
  order 2.84-3.19% against 2.5%). So the excess is the interval's own, not the persona pool's.
- The t interval at the shipped alphas fails 2.2-4.8% of runs per control on the pool-free null (1.8-4.9% per idea),
  and at or below nominal per test in all 9 cells. Sign-flip fails 0.2-3.7%; BCa 8.6-13.1%.
- At equal pool-free size per test, the three rules detect a bias within 3.1 points of each other. t detects 0.6 to
  2.8 points more than the shipped rule on a 0.1 framing bias, and 0.9 to 3.1 points less on order at 15 personas.
  At 15 personas that holds for sign-flip only as a randomized test. The exact sign-flip test cannot reach nominal
  size there (at most 0.50-0.57% per framing test and 1.59% per order test), and at that size it detects 9.2 points
  less than the shipped rule on a 0.1 framing bias and 5.8 points less on a 0.1 order bias (section C).
- All seeds draw from one fixed pool of personas: 600, 1,800 and 3,240 at 15, 45 and 81 personas. Blocks 4000-6000
  add none. Each persona has one fixed shift per test. So every count over seeds is conditional on that pool.
- For order, the five blocks differ more than chance, even allowing for the links between cells: the seed-shuffle
  test gives p 0.014 for the control and 0.004 for single tests (shipped rule). Without block 5000 it gives 0.154
  and 0.029. For framing it gives 0.073 and 0.124.

Inferred:

- The shipped interval is too narrow for two reasons. It has no small-sample correction: on normal null data with 15
  personas it fails 3.41% at 1.25% and 5.22% at 2.5%. And the mock's shifts are sparse steps: when 5 to 7 personas
  move and all move the same way, it leaves out 0 in 184 of 196 framing tests, where an exact test gives p of 1.6% to
  6.3%.
- Observed minus pool-free is -0.44 to +0.79 points per test and -1.6 to +1.9 per control and idea (shipped, below).
  That is the pool's effect plus run-to-run noise, in both directions. It does not explain the shipped rule's excess,
  which is there on the pool-free null.
- No rule detects more at equal size everywhere. The size gap at the shipped alphas (shipped 6.1-7.2% against t
  2.2-4.8% per control) is larger than any power gap between them at equal size (at most 3.1 points).

### What the first write-up got wrong

The text at e076324 said these things. Each is replaced by a measurement here.

- "Order at 81 personas is at nominal (4.0-5.0%)." Over five blocks it is 5.6-6.4% pooled, and the blocks disagree:
  pocket 8, 11, 11, 25, 9 failures of 200 (exact p 0.008), wifi 6, 13, 6, 20, 18 (p 0.005), mid-scale 10, 11, 3,
  17, 15 (p 0.013). The first three blocks happened to be low.
- "A minimum persona count would fix order." Removed. At 81 personas order fails 5.6-6.4% of honest runs, and 6.31%
  on the pool-free null.
- "The three blocks agree at 81 personas." Removed. Order at 81 personas is where the blocks disagree most.
- "At 45 and 81 personas no block differs (p 0.06 to 0.91)." Wrong on three blocks already: pocket order at 45 had a
  chi-square p of 0.037. Over five blocks the exact p is below 0.05 in 4 of 18 cells.
- "Wilson intervals are somewhat wider." Every seed draws from the same fixed pool, so a Wilson interval covers only
  binomial noise given that pool. The block t interval is wider than Wilson in 15 of 18 cells.
- "t is near nominal where the per-persona null holds; the best of these." On block 5000 the t interval fails order
  at 81 personas in 18 and 16 of 200 runs (pocket, wifi: 9.0%, 8.0%), and sign-flip in 13 and 14 (6.5%, 7.0%). A
  block of honest runs from this pool is not a clean null. The inferred pool effect of "2.8-3.5% per order test" was
  a normal approximation; the pool-free sizes below replace it.
- "78.5% of per-persona shifts are 0." That counted the probe once per idea. Counted once it is 81.6%.
- Rates were rounded twice (to 4 decimals, then to 1), so the Wilson lower bound of 38/600, 4.649%, printed as 4.7.
  Every rate is now computed once from the raw counts.

### How it was measured

- `scripts/control_o22.py collect` runs each mock job once through `control_power.run_report`, with the shipped
  controls. A wrapper around `controls.shift_test` keeps each test's per-persona shifts, so other rules are judged
  offline on the same runs. Sampling noise 0.15, neural scorer, 2,000 bootstrap draws, as shipped.
- Honest runs: the two fixture ideas and `scripts/mock_ideas/mid-scale-bookkeeper.md`, at 15, 45 and 81 personas,
  seeds 2000-2199, 3000-3199, 4000-4199, 5000-5199 and 6000-6199: 9,000 runs. Biased runs on the first three blocks:
  sycophancy 0.1 and 0.2, order bias 0.1 and 0.2: 21,600 runs. Blocks 5000 and 6000 took about 4 minutes to collect
  on 4 processes; the analysis takes about 9 minutes.
- It is the shipped rule. The recomputed verdict equals the run's report in every test, or the analysis stops. The
  per-test alphas are read from `src/ideasim/controls.py`: framing 1.25% for each of 4 tests, order 2.5% for each of 2.
- The probe's tests are the same in all three ideas: same personas, signs and verdict in 3,000 of 3,000 seed and size
  pairs. Their shift values are not identical: they differ by up to 5.4e-4 per persona, and 652 of the 9,000 probe
  test triples (3 checks x 3,000 pairs) are bit-identical. So in every per-test count the probe is counted once.
- The rules: `shipped` is the percentile bootstrap of `src/ideasim`; `t` is mean +/- t(n - 1) x sd / sqrt(n) at the
  same level; `BCa` uses the shipped draws; `sign-flip` is a paired randomization test, 10,000 flips, failing when
  p <= alpha. All intervals in the tables are 95%.
- BCa's z0 counts the bootstrap means equal to the estimate as half below it (`_bca_from` in the script); the
  acceleration comes from the jackknife. The textbook z0 counts only the means strictly below. On the pool-free null
  it gives BCa 3.2-6.3% per test and 8.8-16.2% per control (two 50-draw reruns with other sign seeds, made by
  scratch scripts not kept in git), against 2.6-5.1% and 8.6-13.1% with ties counted half. Either way BCa is above
  nominal, so the conclusion not to adopt it holds.
- Raw numbers: `notes/control_rules_o22.json`. The per-run shifts (30,600 runs) are kept outside git.

### A. False alarms per seed block

The block t interval treats each 200-seed block's rate as one observation: mean of the 5 block rates +/- t(4) x sd /
sqrt(5). Its width comes from the spread between blocks, whatever causes it, so it allows for more spread than
binomial. Its limit: all five blocks draw from the same persona pool, so it is conditional on that pool. It says
nothing about another pool, other ideas or a real model, and with 5 blocks its own sd is uncertain.

framing_flip, shipped rule, honest runs: failed runs per 200-seed block (by first seed), pooled k/n (%), 95% Wilson
interval (%), 95% t interval over the 5 block rates (%, df 4) and the exact test of one rate across blocks.

| Idea | Personas | 2000 | 3000 | 4000 | 5000 | 6000 | Pooled | Wilson | Block t | p exact |
|---|---|---|---|---|---|---|---|---|---|---|
| pocket | 15 | 12 | 5 | 16 | 7 | 13 | 53/1000 (5.3) | 4.1-6.9 | 2.5-8.1 | 0.079 |
| pocket | 45 | 11 | 6 | 13 | 8 | 13 | 51/1000 (5.1) | 3.9-6.6 | 3.2-7.0 | 0.397 |
| pocket | 81 | 19 | 21 | 18 | 15 | 18 | 91/1000 (9.1) | 7.5-11.0 | 7.8-10.4 | 0.893 |
| wifi | 15 | 12 | 5 | 17 | 7 | 13 | 54/1000 (5.4) | 4.2-7.0 | 2.4-8.4 | 0.054 |
| wifi | 45 | 15 | 7 | 17 | 9 | 13 | 61/1000 (6.1) | 4.8-7.8 | 3.5-8.7 | 0.190 |
| wifi | 81 | 18 | 16 | 22 | 10 | 17 | 83/1000 (8.3) | 6.7-10.2 | 5.6-11.0 | 0.276 |
| mid-scale | 15 | 20 | 10 | 29 | 14 | 23 | 96/1000 (9.6) | 7.9-11.6 | 5.0-14.2 | 0.011 |
| mid-scale | 45 | 18 | 13 | 13 | 8 | 13 | 65/1000 (6.5) | 5.1-8.2 | 4.3-8.7 | 0.389 |
| mid-scale | 81 | 19 | 21 | 18 | 10 | 18 | 86/1000 (8.6) | 7.0-10.5 | 6.0-11.2 | 0.298 |

order_wording, shipped rule, honest runs: failed runs per 200-seed block (by first seed), pooled k/n (%), 95% Wilson
interval (%), 95% t interval over the 5 block rates (%, df 4) and the exact test of one rate across blocks.

| Idea | Personas | 2000 | 3000 | 4000 | 5000 | 6000 | Pooled | Wilson | Block t | p exact |
|---|---|---|---|---|---|---|---|---|---|---|
| pocket | 15 | 12 | 13 | 13 | 8 | 13 | 59/1000 (5.9) | 4.6-7.5 | 4.6-7.2 | 0.780 |
| pocket | 45 | 16 | 6 | 7 | 9 | 13 | 51/1000 (5.1) | 3.9-6.6 | 2.5-7.7 | 0.134 |
| pocket | 81 | 8 | 11 | 11 | 25 | 9 | 64/1000 (6.4) | 5.0-8.1 | 2.1-10.7 | 0.008 |
| wifi | 15 | 12 | 13 | 13 | 9 | 13 | 60/1000 (6.0) | 4.7-7.6 | 4.9-7.1 | 0.903 |
| wifi | 45 | 18 | 9 | 10 | 20 | 17 | 74/1000 (7.4) | 5.9-9.2 | 4.3-10.5 | 0.115 |
| wifi | 81 | 6 | 13 | 6 | 20 | 18 | 63/1000 (6.3) | 5.0-8.0 | 2.2-10.4 | 0.005 |
| mid-scale | 15 | 21 | 21 | 17 | 14 | 24 | 97/1000 (9.7) | 8.0-11.7 | 7.3-12.1 | 0.473 |
| mid-scale | 45 | 18 | 9 | 16 | 13 | 19 | 75/1000 (7.5) | 6.0-9.3 | 5.0-10.0 | 0.290 |
| mid-scale | 81 | 10 | 11 | 3 | 17 | 15 | 56/1000 (5.6) | 4.3-7.2 | 2.2-9.0 | 0.013 |

The t interval and the sign-flip test on the same honest runs: failed runs per block, pooled % (95% t interval
over the block rates, %).

| Idea | Personas | Control | t per block | t % | Sign-flip per block | Sign-flip % |
|---|---|---|---|---|---|---|
| pocket | 15 | framing | 3, 2, 6, 4, 1 | 1.6 (0.4-2.8) | 1, 1, 1, 0, 0 | 0.3 (0.0-0.6) |
| pocket | 15 | order | 4, 5, 3, 6, 4 | 2.2 (1.5-2.9) | 1, 0, 1, 1, 0 | 0.3 (0.0-0.6) |
| pocket | 45 | framing | 3, 4, 6, 2, 3 | 1.8 (0.9-2.7) | 3, 3, 6, 2, 2 | 1.6 (0.6-2.6) |
| pocket | 45 | order | 10, 3, 1, 5, 10 | 2.9 (0.4-5.4) | 7, 3, 0, 3, 9 | 2.2 (0.0-4.4) |
| pocket | 81 | framing | 7, 11, 9, 6, 6 | 3.9 (2.6-5.2) | 7, 8, 10, 6, 4 | 3.5 (2.1-4.9) |
| pocket | 81 | order | 6, 7, 7, 18, 6 | 4.4 (1.2-7.6) | 4, 5, 1, 13, 6 | 2.9 (0.1-5.7) |
| wifi | 15 | framing | 3, 2, 6, 4, 1 | 1.6 (0.4-2.8) | 1, 1, 1, 0, 0 | 0.3 (0.0-0.6) |
| wifi | 15 | order | 4, 5, 3, 6, 4 | 2.2 (1.5-2.9) | 1, 0, 1, 1, 0 | 0.3 (0.0-0.6) |
| wifi | 45 | framing | 3, 4, 6, 3, 4 | 2.0 (1.2-2.8) | 3, 3, 6, 2, 2 | 1.6 (0.6-2.6) |
| wifi | 45 | order | 9, 4, 6, 14, 11 | 4.4 (1.9-6.9) | 6, 2, 0, 6, 10 | 2.4 (0.0-4.8) |
| wifi | 81 | framing | 8, 10, 12, 7, 6 | 4.3 (2.8-5.8) | 7, 8, 9, 6, 5 | 3.5 (2.5-4.5) |
| wifi | 81 | order | 4, 12, 2, 16, 14 | 4.8 (0.9-8.7) | 3, 6, 2, 14, 9 | 3.4 (0.4-6.4) |
| mid-scale | 15 | framing | 4, 2, 10, 6, 4 | 2.6 (0.7-4.5) | 1, 1, 1, 0, 0 | 0.3 (0.0-0.6) |
| mid-scale | 15 | order | 8, 10, 4, 8, 10 | 4.0 (2.5-5.5) | 1, 1, 1, 1, 0 | 0.4 (0.1-0.7) |
| mid-scale | 45 | framing | 10, 6, 8, 4, 4 | 3.2 (1.6-4.8) | 10, 5, 8, 4, 3 | 3.0 (1.2-4.8) |
| mid-scale | 45 | order | 11, 7, 7, 9, 14 | 4.8 (3.0-6.6) | 12, 6, 8, 7, 14 | 4.7 (2.6-6.8) |
| mid-scale | 81 | framing | 12, 14, 11, 8, 9 | 5.4 (3.9-6.9) | 13, 13, 11, 8, 9 | 5.4 (4.0-6.8) |
| mid-scale | 81 | order | 8, 8, 1, 12, 8 | 3.7 (1.2-6.2) | 8, 7, 1, 12, 9 | 3.7 (1.2-6.2) |

Do the blocks differ? Shipped rule. Exact (Freeman-Halton) and chi-square p over the blocks; dispersion is
chi-square / df (1 if the blocks vary as binomial draws); 2000-2059 against the other seeds (exact).

| Idea | Personas | Control | p exact | p chi-square | Dispersion | 2000-2059 vs rest | p |
|---|---|---|---|---|---|---|---|
| pocket | 15 | framing | 0.079 | 0.088 | 2.02 | 5/60 vs 48/940 | 0.241 |
| pocket | 15 | order | 0.780 | 0.792 | 0.42 | 6/60 vs 53/940 | 0.158 |
| pocket | 45 | framing | 0.397 | 0.405 | 1.00 | 4/60 vs 47/940 | 0.540 |
| pocket | 45 | order | 0.134 | 0.120 | 1.83 | 5/60 vs 46/940 | 0.224 |
| pocket | 81 | framing | 0.893 | 0.888 | 0.28 | 1/60 vs 90/940 | 0.036 |
| pocket | 81 | order | 0.008 | 0.003 | 4.02 | 1/60 vs 63/940 | 0.171 |
| wifi | 15 | framing | 0.054 | 0.059 | 2.27 | 5/60 vs 49/940 | 0.368 |
| wifi | 15 | order | 0.903 | 0.900 | 0.27 | 6/60 vs 54/940 | 0.165 |
| wifi | 45 | framing | 0.190 | 0.199 | 1.50 | 4/60 vs 57/940 | 0.780 |
| wifi | 45 | order | 0.115 | 0.125 | 1.80 | 7/60 vs 67/940 | 0.200 |
| wifi | 81 | framing | 0.276 | 0.293 | 1.24 | 1/60 vs 82/940 | 0.053 |
| wifi | 81 | order | 0.005 | 0.006 | 3.63 | 1/60 vs 62/940 | 0.170 |
| mid-scale | 15 | framing | 0.011 | 0.012 | 3.21 | 8/60 vs 88/940 | 0.361 |
| mid-scale | 15 | order | 0.473 | 0.479 | 0.87 | 10/60 vs 87/940 | 0.070 |
| mid-scale | 45 | framing | 0.389 | 0.391 | 1.03 | 6/60 vs 59/940 | 0.273 |
| mid-scale | 45 | order | 0.290 | 0.313 | 1.19 | 6/60 vs 69/940 | 0.445 |
| mid-scale | 81 | framing | 0.298 | 0.342 | 1.13 | 2/60 vs 84/940 | 0.158 |
| mid-scale | 81 | order | 0.013 | 0.026 | 2.76 | 3/60 vs 53/940 | 1.000 |

framing_flip: chi-square sum 54.7 on 36 df, dispersion 1.52, p 0.024 if cells were independent;
  exact p < 0.05 in 1 of 9 cells; the block t interval is wider than Wilson in 8 of 9.
order_wording: chi-square sum 67.2 on 36 df, dispersion 1.87, p 0.001 if cells were independent;
  exact p < 0.05 in 3 of 9 cells; the block t interval is wider than Wilson in 7 of 9.

The cells are linked: the same seed draws the same personas for every idea, and the probe is the same test in all
three. So the summed chi-square's p from its df is too small. The seed-shuffle test below keeps those links.

Do the blocks differ, allowing for links between cells? Columns are the control's cells (idea x personas) or single
tests (the probe once). Seeds are shuffled between blocks 10,000 times, each seed with all its runs. The summed
chi-square is set against its shuffled mean, sd and tail (p shuffled), and against the chi-square law on its df
(p df, right only if the columns were independent).

| Unit | Control | Rule | Columns | Chi-square sum | df | Shuffled mean | Shuffled sd | p df | p shuffled |
|---|---|---|---|---|---|---|---|---|---|
| control | framing | shipped | 9 | 54.7 | 36 | 36.1 | 11.7 | 0.024 | 0.073 |
| control | framing | t | 9 | 32.7 | 36 | 36.1 | 12.3 | 0.624 | 0.568 |
| control | framing | BCa | 9 | 48.3 | 36 | 36.2 | 10.9 | 0.083 | 0.141 |
| control | framing | sign-flip | 9 | 25.2 | 36 | 36.0 | 12.5 | 0.911 | 0.812 |
| control | order | shipped | 9 | 67.2 | 36 | 35.9 | 11.6 | 0.001 | 0.014 |
| control | order | t | 9 | 67.3 | 36 | 35.8 | 11.1 | 0.001 | 0.011 |
| control | order | BCa | 9 | 54.5 | 36 | 36.0 | 10.7 | 0.024 | 0.056 |
| control | order | sign-flip | 9 | 72.7 | 36 | 35.9 | 11.4 | < 0.001 | 0.006 |
| test | framing | shipped | 21 | 98.8 | 84 | 84.2 | 12.3 | 0.129 | 0.124 |
| test | framing | t | 18 | 66.8 | 72 | 72.2 | 10.6 | 0.650 | 0.679 |
| test | framing | BCa | 22 | 92.3 | 88 | 88.2 | 13.2 | 0.356 | 0.362 |
| test | framing | sign-flip | 14 | 49.0 | 56 | 56.2 | 8.4 | 0.735 | 0.800 |
| test | order | shipped | 11 | 72.6 | 44 | 44.0 | 8.8 | 0.004 | 0.004 |
| test | order | t | 10 | 70.0 | 40 | 40.0 | 8.6 | 0.002 | 0.002 |
| test | order | BCa | 12 | 66.0 | 48 | 47.9 | 9.5 | 0.043 | 0.041 |
| test | order | sign-flip | 10 | 56.7 | 40 | 40.0 | 7.7 | 0.042 | 0.024 |

The same shuffled p with one block left out (by first seed).

| Unit | Control | Rule | All blocks | Without 2000 | Without 3000 | Without 4000 | Without 5000 | Without 6000 |
|---|---|---|---|---|---|---|---|---|
| control | framing | shipped | 0.073 | 0.022 | 0.285 | 0.168 | 0.214 | 0.019 |
| control | framing | t | 0.568 | 0.398 | 0.538 | 0.836 | 0.412 | 0.580 |
| control | framing | sign-flip | 0.812 | 0.665 | 0.573 | 0.859 | 0.814 | 0.889 |
| control | order | shipped | 0.014 | 0.017 | 0.010 | 0.037 | 0.154 | 0.006 |
| control | order | t | 0.011 | 0.008 | 0.008 | 0.158 | 0.066 | 0.006 |
| control | order | sign-flip | 0.006 | 0.002 | 0.004 | 0.128 | 0.023 | 0.006 |
| test | framing | shipped | 0.124 | 0.190 | 0.260 | 0.184 | 0.039 | 0.224 |
| test | framing | t | 0.679 | 0.816 | 0.539 | 0.896 | 0.261 | 0.721 |
| test | framing | sign-flip | 0.800 | 0.897 | 0.447 | 0.975 | 0.676 | 0.798 |
| test | order | shipped | 0.004 | 0.002 | < 0.001 | 0.022 | 0.029 | 0.015 |
| test | order | t | 0.002 | 0.003 | < 0.001 | 0.024 | 0.012 | 0.004 |
| test | order | sign-flip | 0.024 | 0.011 | 0.010 | 0.238 | 0.127 | 0.015 |

- Framing: the shuffled p is 0.073 (control) and 0.124 (single tests) for the shipped rule. No clear sign that the
  blocks differ.
- Order: 0.014 and 0.004 for the shipped rule, and 0.011 and 0.002 for t. Without block 5000, which was flagged
  before it was tested, the control's p is 0.154. For single tests, the shipped and t rules stay below 0.03
  whichever block is left out. So the extra spread is not one block's.
- What was ruled out (measured): MockSim is new for every run, so no state carries between runs. Two runs in the same
  block share no more personas than two runs in different blocks (persona pool table). No seed-linked cause was
  found.

Which tests fail. The controls test only the top offer and the probe, so other offers never fail a test.

Per test, shipped rule, honest runs (the probe once): failed k/n (95% Wilson, %). Nominal per test: 1.25% (framing),
2.50% (order).

| Target | Personas | framing-own | framing-competitor | order-wording |
|---|---|---|---|---|
| probe | 15 | 29/1000 (2.0-4.1) | 27/1000 (1.9-3.9) | 59/1000 (4.6-7.5) |
| probe | 45 | 20/1000 (1.3-3.1) | 19/1000 (1.2-2.9) | 37/1000 (2.7-5.1) |
| probe | 81 | 27/1000 (1.9-3.9) | 25/1000 (1.7-3.7) | 32/1000 (2.3-4.5) |
| top, pocket | 15 | 0/1000 (0.0-0.4) | 0/1000 (0.0-0.4) | 0/1000 (0.0-0.4) |
| top, pocket | 45 | 3/1000 (0.1-0.9) | 10/1000 (0.5-1.8) | 15/1000 (0.9-2.5) |
| top, pocket | 81 | 25/1000 (1.7-3.7) | 30/1000 (2.1-4.3) | 33/1000 (2.4-4.6) |
| top, wifi | 15 | 1/1000 (0.0-0.6) | 0/1000 (0.0-0.4) | 1/1000 (0.0-0.6) |
| top, wifi | 45 | 10/1000 (0.5-1.8) | 14/1000 (0.8-2.3) | 37/1000 (2.7-5.1) |
| top, wifi | 81 | 12/1000 (0.7-2.1) | 26/1000 (1.8-3.8) | 34/1000 (2.4-4.7) |
| top, mid-scale | 15 | 19/1000 (1.2-2.9) | 27/1000 (1.9-3.9) | 40/1000 (3.0-5.4) |
| top, mid-scale | 45 | 16/1000 (1.0-2.6) | 17/1000 (1.1-2.7) | 39/1000 (2.9-5.3) |
| top, mid-scale | 81 | 15/1000 (0.9-2.5) | 28/1000 (1.9-4.0) | 24/1000 (1.6-3.5) |

The probe's tests (the same test in all three ideas): failed tests per 200-seed block, and the exact test of one
rate across blocks (shipped).

| Check | Personas | Shipped per block | t per block | Sign-flip per block | p exact |
|---|---|---|---|---|---|
| own | 15 | 6, 3, 11, 5, 4 | 2, 1, 4, 3, 0 | 1, 1, 0, 0, 0 | 0.200 |
| own | 45 | 5, 3, 5, 3, 4 | 2, 3, 4, 2, 2 | 2, 2, 4, 2, 2 | 0.944 |
| own | 81 | 8, 6, 7, 3, 3 | 3, 4, 4, 2, 1 | 4, 4, 5, 2, 1 | 0.403 |
| competitor | 15 | 6, 2, 6, 3, 10 | 1, 1, 2, 1, 1 | 0, 0, 1, 0, 0 | 0.123 |
| competitor | 45 | 4, 3, 4, 2, 6 | 1, 1, 2, 0, 2 | 1, 1, 2, 0, 1 | 0.714 |
| competitor | 81 | 6, 7, 5, 3, 4 | 4, 6, 4, 3, 3 | 4, 5, 4, 3, 3 | 0.779 |
| order | 15 | 12, 13, 13, 8, 13 | 4, 5, 3, 6, 4 | 1, 0, 1, 1, 0 | 0.780 |
| order | 45 | 11, 3, 3, 8, 12 | 6, 2, 0, 5, 9 | 6, 2, 0, 3, 9 | 0.029 |
| order | 81 | 4, 5, 2, 12, 9 | 3, 4, 0, 10, 6 | 3, 3, 0, 10, 6 | 0.035 |

Failing tests on honest runs, shipped rule, the probe once.

| Personas | Failing tests | Probe | Top, pocket | Top, wifi | Top, mid-scale | own | competitor | order |
|---|---|---|---|---|---|---|---|---|
| 15 | 203 | 115 | 0 | 2 | 86 | 49 | 54 | 100 |
| 45 | 237 | 76 | 28 | 61 | 72 | 49 | 60 | 128 |
| 81 | 311 | 84 | 88 | 72 | 67 | 79 | 109 | 123 |

- The probe has 115 of 203 failing tests at 15 personas (57%), 76 of 237 at 45 and 84 of 311 at 81. So "every
  excess false alarm from the probe" does not hold: the top offers have 43-73% of them.
- The fixture ideas' top offers barely fail at 15 personas (0 and 2 failing tests in 1,000 runs); they sit at the
  ceiling, so few personas move.

### Why counts over seeds are not a clean null

The persona pool: distinct personas over all seeds, new ones per block, personas two runs share (same block / different
blocks), spread of persona counts across blocks against independent draws (z; 0 if independent),
test groups where every persona has one shift.

| Personas | Distinct | New per block | Shared per pair | Persona x block z | One shift each |
|---|---|---|---|---|---|
| 15 | 600 | 598, 2, 0, 0, 0 | 0.373 / 0.377 | -2.25 | 12 of 12 |
| 45 | 1,800 | 1788, 12, 0, 0, 0 | 1.126 / 1.127 | -2.02 | 12 of 12 |
| 81 | 3,240 | 3213, 27, 0, 0, 0 | 2.029 / 2.022 | -0.69 | 12 of 12 |

- MockSim's draws are a fixed function of the persona (its id and trait row) and the prompt, with no run seed in them.
  Seeds pick, for each persona slot, one of 40 trait rows. So all 1,000 seeds draw from 600, 1,800 or 3,240 personas,
  each with exactly one shift per test, in every run it appears in.
- The mean shift over runs is that pool's mean. It runs from -0.037 to +0.042, and its 95% interval over runs leaves
  out 0 in 33 of 36 cells (table below). The largest is 0.35 of a run's sd (`persona_pool` in the JSON).
- A single run, mock or real, still has the per-persona null. Counts over many seeds measure the pool as well.

Mean shift under honest runs, mean over 1,000 runs with a 95% interval over runs.

| Target | Personas | framing-own | framing-competitor | order-wording |
|---|---|---|---|---|
| probe | 15 | +0.012 (+0.003 to +0.021) | +0.025 (+0.016 to +0.033) | +0.042 (+0.034 to +0.051) |
| probe | 45 | -0.008 (-0.013 to -0.003) | -0.007 (-0.012 to -0.003) | -0.007 (-0.012 to -0.002) |
| probe | 81 | -0.012 (-0.016 to -0.009) | -0.015 (-0.019 to -0.012) | -0.004 (-0.008 to -0.001) |
| top, pocket | 15 | -0.014 (-0.017 to -0.011) | -0.013 (-0.016 to -0.010) | +0.008 (+0.006 to +0.011) |
| top, pocket | 45 | +0.002 (+0.000 to +0.004) | -0.006 (-0.008 to -0.004) | +0.010 (+0.008 to +0.012) |
| top, pocket | 81 | -0.006 (-0.007 to -0.004) | -0.007 (-0.009 to -0.006) | +0.005 (+0.003 to +0.006) |
| top, wifi | 15 | -0.020 (-0.024 to -0.015) | -0.011 (-0.015 to -0.007) | -0.015 (-0.019 to -0.011) |
| top, wifi | 45 | +0.003 (+0.001 to +0.006) | -0.002 (-0.004 to +0.001) | -0.016 (-0.019 to -0.013) |
| top, wifi | 81 | +0.008 (+0.006 to +0.010) | -0.004 (-0.006 to -0.003) | -0.003 (-0.005 to -0.001) |
| top, mid-scale | 15 | +0.013 (+0.004 to +0.023) | -0.037 (-0.047 to -0.027) | +0.009 (-0.001 to +0.018) |
| top, mid-scale | 45 | -0.009 (-0.014 to -0.005) | -0.022 (-0.027 to -0.017) | +0.011 (+0.006 to +0.017) |
| top, mid-scale | 81 | -0.009 (-0.012 to -0.005) | -0.021 (-0.024 to -0.017) | +0.002 (-0.002 to +0.005) |

### B. Size on the pool-free null

Method. For each of the 36,000 distinct honest tests (the probe once), each persona's shift keeps its size and takes a
random sign, 50 times. Each rule is applied at the test's own alpha, with the run's own bootstrap draws (shipped,
BCa) or one fixed set of 10,000 flips per test (sign-flip). This is the exact null of an exchangeable re-run given
these sizes: each shift is as likely +x as -x. The pool's means do not enter. 4,000 tests x 50 draws = 200,000 per
cell. The intervals cover the Monte Carlo error given these sizes, not how the sizes would differ on another pool.
Widths: at most 0.19 points per test and 0.34 per control (three ideas together). The per-idea table is coarser
(50,000 run draws per cell): widths up to 0.52 points (shipped) and 0.68 (BCa).

The per-control intervals (three ideas together, at the nominal and the recalibrated alphas) treat the 150,000 run
draws per cell as independent. They are not: the probe's sign draws are shared by the three ideas' runs of a seed, so
these intervals understate the Monte Carlo error. Reruns of the shipped rule on framing with other sign seeds gave
7.56%, 7.48% and 7.30% at 81 personas (50 draws each) and 7.29% (200 draws), against 7.24% (7.11-7.37) here; and
6.98% and 6.88% (50 draws) and 7.00% (200 draws) at 15 personas, against 7.15% (7.02-7.28). Five of the seven fall
outside. The reruns were made by scratch scripts not kept in git, so they show the size of the error, not numbers
this repository regenerates. Per test the probe is counted once, and per idea no run shares a draw with another, so
those intervals do not share draws; one rerun still put 2 of the 9 per-test cells outside, which is weak evidence
either way.

Pool-free size per test, %: honest tests' shift sizes with random signs, 4,000 tests x 50 draws per cell
(the probe once). 95% Wilson interval over tests x draws.

| Check | Personas | Alpha % | shipped | t | BCa | sign-flip |
|---|---|---|---|---|---|---|
| own | 15 | 1.25 | 1.23 (1.18-1.28) | 0.37 (0.34-0.39) | 2.60 (2.53-2.67) | 0.02 (0.02-0.03) |
| own | 45 | 1.25 | 1.67 (1.61-1.73) | 0.62 (0.59-0.66) | 3.20 (3.13-3.28) | 0.50 (0.47-0.53) |
| own | 81 | 1.25 | 1.94 (1.88-2.00) | 0.93 (0.89-0.98) | 3.11 (3.04-3.19) | 0.72 (0.69-0.76) |
| competitor | 15 | 1.25 | 1.36 (1.31-1.41) | 0.38 (0.35-0.40) | 2.59 (2.52-2.66) | 0.03 (0.02-0.04) |
| competitor | 45 | 1.25 | 1.73 (1.67-1.78) | 0.62 (0.59-0.66) | 3.40 (3.32-3.48) | 0.50 (0.47-0.53) |
| competitor | 81 | 1.25 | 1.94 (1.88-2.00) | 0.90 (0.86-0.94) | 3.11 (3.03-3.19) | 0.70 (0.66-0.73) |
| order | 15 | 2.50 | 2.58 (2.51-2.65) | 0.97 (0.93-1.02) | 3.92 (3.84-4.01) | 0.07 (0.06-0.09) |
| order | 45 | 2.50 | 2.84 (2.77-2.91) | 1.92 (1.86-1.98) | 5.12 (5.03-5.22) | 1.15 (1.10-1.20) |
| order | 81 | 2.50 | 3.19 (3.11-3.27) | 2.42 (2.35-2.49) | 4.77 (4.67-4.86) | 1.60 (1.55-1.66) |

Pool-free family-wise rate per control, %: share of runs x draws in which any of the control's tests fails, three
ideas together, independent sign draws per test. Nominal: the rate if the tests were independent and each at its alpha.

| Control | Personas | Nominal % | shipped | t | BCa | sign-flip |
|---|---|---|---|---|---|---|
| framing | 15 | 4.91 | 7.15 (7.02-7.28) | 2.21 (2.13-2.28) | 13.10 (12.93-13.27) | 0.16 (0.14-0.18) |
| framing | 45 | 4.91 | 7.18 (7.05-7.31) | 3.11 (3.03-3.20) | 11.94 (11.77-12.10) | 2.59 (2.51-2.67) |
| framing | 81 | 4.91 | 7.24 (7.11-7.37) | 3.95 (3.85-4.05) | 10.47 (10.32-10.63) | 3.41 (3.32-3.50) |
| order | 15 | 4.94 | 6.58 (6.45-6.70) | 2.67 (2.59-2.75) | 9.62 (9.48-9.77) | 0.23 (0.21-0.26) |
| order | 45 | 4.94 | 6.12 (6.00-6.24) | 4.13 (4.03-4.23) | 9.67 (9.52-9.82) | 2.88 (2.80-2.97) |
| order | 81 | 4.94 | 6.31 (6.19-6.43) | 4.81 (4.71-4.92) | 8.63 (8.49-8.77) | 3.71 (3.62-3.81) |

- Per test, only t and sign-flip are at or below nominal in every cell. The shipped rule is above it in 8 of 9 cells
  (all but own framing at 15 personas, 1.23%). BCa is above it everywhere.
- Per control, the Bonferroni bound is 5%. Shipped: 6.1-7.2%. t: 2.2-4.8%. Sign-flip: 0.2-3.7%. BCa: 8.6-13.1%.

Per test, %: observed on the honest runs (4,000 tests per cell, the probe once) / pool-free size. The gap is
the pool's effect on that rule plus run-to-run noise.

| Check | Personas | shipped | t | BCa | sign-flip |
|---|---|---|---|---|---|
| own | 15 | 1.23 / 1.23 | 0.35 / 0.37 | 2.62 / 2.60 | 0.05 / 0.02 |
| own | 45 | 1.23 / 1.67 | 0.57 / 0.62 | 2.58 / 3.20 | 0.50 / 0.50 |
| own | 81 | 1.98 / 1.94 | 0.75 / 0.93 | 3.20 / 3.11 | 0.62 / 0.72 |
| competitor | 15 | 1.35 / 1.36 | 0.33 / 0.38 | 2.73 / 2.59 | 0.03 / 0.03 |
| competitor | 45 | 1.50 / 1.73 | 0.38 / 0.62 | 3.12 / 3.40 | 0.33 / 0.50 |
| competitor | 81 | 2.73 / 1.94 | 1.30 / 0.90 | 4.20 / 3.11 | 0.97 / 0.70 |
| order | 15 | 2.50 / 2.58 | 1.00 / 0.97 | 3.77 / 3.92 | 0.10 / 0.07 |
| order | 45 | 3.20 / 2.84 | 1.95 / 1.92 | 5.78 / 5.12 | 1.32 / 1.15 |
| order | 81 | 3.08 / 3.19 | 2.10 / 2.42 | 4.50 / 4.77 | 1.40 / 1.60 |

Per control, %: observed false alarms on the honest runs / pool-free family-wise rate, per idea.

| Idea | Personas | Control | shipped | t | sign-flip |
|---|---|---|---|---|---|
| pocket | 15 | framing | 5.3 / 5.7 | 1.6 / 1.8 | 0.3 / 0.1 |
| pocket | 15 | order | 5.9 / 4.9 | 2.2 / 2.1 | 0.3 / 0.2 |
| pocket | 45 | framing | 5.1 / 5.7 | 1.8 / 2.3 | 1.6 / 1.9 |
| pocket | 45 | order | 5.1 / 4.8 | 2.9 / 3.1 | 2.2 / 2.1 |
| pocket | 81 | framing | 9.1 / 7.6 | 3.9 / 3.5 | 3.5 / 2.7 |
| pocket | 81 | order | 6.4 / 6.3 | 4.4 / 4.8 | 2.9 / 3.0 |
| wifi | 15 | framing | 5.4 / 5.8 | 1.6 / 1.8 | 0.3 / 0.1 |
| wifi | 15 | order | 6.0 / 5.2 | 2.2 / 2.1 | 0.3 / 0.2 |
| wifi | 45 | framing | 6.1 / 7.7 | 2.0 / 2.6 | 1.6 / 2.0 |
| wifi | 45 | order | 7.4 / 6.6 | 4.4 / 4.6 | 2.4 / 2.4 |
| wifi | 81 | framing | 8.3 / 7.5 | 4.3 / 3.7 | 3.5 / 2.9 |
| wifi | 81 | order | 6.3 / 6.4 | 4.8 / 4.8 | 3.4 / 3.4 |
| mid-scale | 15 | framing | 9.6 / 9.9 | 2.6 / 2.9 | 0.3 / 0.2 |
| mid-scale | 15 | order | 9.7 / 9.7 | 4.0 / 3.9 | 0.4 / 0.3 |
| mid-scale | 45 | framing | 6.5 / 8.1 | 3.2 / 4.4 | 3.0 / 3.9 |
| mid-scale | 45 | order | 7.5 / 7.0 | 4.8 / 4.7 | 4.7 / 4.2 |
| mid-scale | 81 | framing | 8.6 / 6.7 | 5.4 / 4.6 | 5.4 / 4.6 |
| mid-scale | 81 | order | 5.6 / 6.2 | 3.7 / 4.9 | 3.7 / 4.8 |

- Observed and pool-free rates differ both ways: competitor framing at 81 personas fails 2.73% observed against
  1.94% pool-free (shipped); own framing at 45 fails 1.23% against 1.67%.
- Per idea, t's pool-free rate is 1.8-4.9% and the shipped rule's 4.8-9.9%.

Why the shipped interval fails (measured on the honest runs):

Honest tests (the probe once) by count k of nonzero shifts: failed by the shipped interval and the sign-flip
test, and the tests whose nonzero shifts all have one sign.

| Check | k | Tests | Shipped failed | Sign-flip failed | One sign | One sign, shipped failed |
|---|---|---|---|---|---|---|
| framing | 0-1 | 3217 | 0/3217 (0.0-0.1) | 0/3217 (0.0-0.1) | 1901 | 0 |
| framing | 2-4 | 5814 | 7/5814 (0.1-0.2) | 0/5814 (0.0-0.1) | 1710 | 7 |
| framing | 5-7 | 5055 | 189/5055 (3.3-4.3) | 1/5055 (0.0-0.1) | 196 | 184 |
| framing | 8-12 | 3702 | 76/3702 (1.6-2.6) | 25/3702 (0.5-1.0) | 9 | 9 |
| framing | 13-20 | 3491 | 72/3491 (1.6-2.6) | 37/3491 (0.8-1.5) | 0 | 0 |
| framing | 21-40 | 2721 | 56/2721 (1.6-2.7) | 37/2721 (1.0-1.9) | 0 | 0 |
| order | 0-1 | 1670 | 0/1670 (0.0-0.2) | 0/1670 (0.0-0.2) | 1014 | 0 |
| order | 2-4 | 2917 | 69/2917 (1.9-3.0) | 0/2917 (0.0-0.1) | 816 | 69 |
| order | 5-7 | 2526 | 116/2526 (3.8-5.5) | 15/2526 (0.4-1.0) | 99 | 99 |
| order | 8-12 | 1869 | 77/1869 (3.3-5.1) | 38/1869 (1.5-2.8) | 6 | 6 |
| order | 13-20 | 1628 | 52/1628 (2.4-4.2) | 34/1628 (1.5-2.9) | 0 | 0 |
| order | 21-40 | 1390 | 37/1390 (1.9-3.6) | 26/1390 (1.3-2.7) | 0 | 0 |

Per-persona shifts that are 0: 81.6% of 1,692,000 (the probe once; 78.5% if the probe is counted per idea).
Sizes of the nonzero ones: 0.72 (25.9%), 0.80 (4.4%), 0.81 (5.4%), 0.88 (8.4%),
0.95 (5.1%), 1.00 (13.8%), 1.17 (24.8%), 1.20 (12.2%).

- With 5 to 7 nonzero shifts of one sign the shipped framing interval leaves out 0 in 184 of 196 tests. An exact
  test gives such a group p = 2 / 2^k: 6.3% (k = 5) to 1.6% (k = 7), never below 1.25%. All 69 order tests that
  failed with 2 to 4 nonzero shifts were of one sign.

Cross-check on synthetic nulls. `normal`: N(0, 1) shifts. `mock`: the mock's shape, 81.6% zeros and the rest one score
step with the honest runs' sizes and frequencies, random sign.

Synthetic null data, 20,000 samples per cell: share failed per rule, % (95% Wilson). normal: N(0, 1) shifts. mock: a
share 0.816 of 0s, the rest one score step with the honest runs' sizes and frequencies and a random sign.

| Data | n | Alpha % | shipped | t | BCa | sign-flip |
|---|---|---|---|---|---|---|
| mock | 15 | 1.25 | 0.90 (0.77-1.04) | 0.10 (0.06-0.15) | 2.69 (2.47-2.92) | 0.00 (0.00-0.02) |
| mock | 15 | 2.50 | 2.73 (2.51-2.96) | 0.67 (0.56-0.79) | 5.26 (4.96-5.58) | 0.01 (0.00-0.03) |
| mock | 45 | 1.25 | 2.58 (2.37-2.81) | 0.91 (0.79-1.05) | 4.28 (4.00-4.56) | 0.68 (0.58-0.80) |
| mock | 45 | 2.50 | 3.94 (3.67-4.21) | 2.08 (1.90-2.29) | 5.91 (5.59-6.25) | 1.43 (1.27-1.60) |
| mock | 81 | 1.25 | 1.88 (1.70-2.07) | 1.11 (0.97-1.26) | 2.67 (2.46-2.91) | 1.18 (1.03-1.33) |
| mock | 81 | 2.50 | 3.38 (3.14-3.64) | 2.46 (2.25-2.68) | 4.37 (4.10-4.66) | 2.42 (2.22-2.64) |
| normal | 15 | 1.25 | 3.41 (3.17-3.67) | 1.19 (1.05-1.35) | 3.54 (3.29-3.80) | 1.23 (1.08-1.39) |
| normal | 15 | 2.50 | 5.22 (4.92-5.54) | 2.40 (2.20-2.63) | 5.40 (5.10-5.72) | 2.40 (2.19-2.62) |
| normal | 45 | 1.25 | 2.14 (1.95-2.35) | 1.44 (1.28-1.61) | 2.23 (2.03-2.44) | 1.44 (1.28-1.61) |
| normal | 45 | 2.50 | 3.28 (3.04-3.54) | 2.46 (2.26-2.69) | 3.19 (2.95-3.44) | 2.43 (2.23-2.65) |
| normal | 81 | 1.25 | 1.55 (1.39-1.73) | 1.21 (1.06-1.37) | 1.52 (1.36-1.70) | 1.18 (1.04-1.34) |
| normal | 81 | 2.50 | 3.15 (2.91-3.40) | 2.56 (2.35-2.79) | 3.17 (2.94-3.43) | 2.56 (2.35-2.78) |

- On normal data t and sign-flip are within 0.2 points of nominal (t 1.19-1.44% at 1.25%, 2.40-2.56% at 2.5%).
  The shipped interval fails 3.41% and 5.22% at 15 personas and is still above nominal at 81 (1.55%, 3.15%).
- The mock-shaped null gives the same picture as the pool-free null: shipped above nominal at 45 and 81 personas, t
  and sign-flip at or below it, sign-flip near 0 at 15.

### C. Power at equal size

Method. Per check and persona count, each rule's cut (the percentile level, |t|, or the flip p) is set so that its
pool-free size per test is at most nominal, as close as the discrete statistics allow (1.22-1.25% and 2.47-2.50%).
One cut serves every target of that check. Detection is then counted on the biased runs: 600 seeds x 3 ideas = 1,800
runs per cell. Rules are compared on the same runs with an exact McNemar test.

Recalibrated per-test alpha, %, so that the pool-free size is at most nominal (the size it gives, %, in brackets).

| Check | Personas | Nominal % | shipped | t | sign-flip |
|---|---|---|---|---|---|
| own | 15 | 1.25 | 1.301 (1.24) | 4.057 (1.22) | 6.569 (1.25) |
| own | 45 | 1.25 | 0.900 (1.24) | 2.156 (1.25) | 2.780 (1.24) |
| own | 81 | 1.25 | 0.700 (1.22) | 1.406 (1.25) | 1.940 (1.25) |
| competitor | 15 | 1.25 | 1.101 (1.22) | 3.743 (1.25) | 6.449 (1.24) |
| competitor | 45 | 1.25 | 0.888 (1.25) | 2.110 (1.25) | 2.710 (1.25) |
| competitor | 81 | 1.25 | 0.700 (1.24) | 1.415 (1.25) | 2.000 (1.25) |
| order | 15 | 2.50 | 2.301 (2.47) | 4.600 (2.49) | 12.439 (2.50) |
| order | 45 | 2.50 | 2.194 (2.50) | 3.489 (2.50) | 4.860 (2.50) |
| order | 81 | 2.50 | 1.799 (2.50) | 2.682 (2.50) | 3.510 (2.50) |

At 15 personas the sign-flip column is a randomized test, not the exact one. With m nonzero shifts the exact p is a
multiple of 1/2^m, and m nonzero shifts of one sign give p = 2/2^m: 6.25% at m = 5, 12.5% at m = 4. Cut just below
6.25% (framing) and 12.5% (order), the exact test's pool-free size is 0.50% (own) and 0.57% (competitor) per framing
test and 1.59% per order test; cut at them, 1.29%, 1.45% and 3.77%. So at 15 personas it cannot reach nominal size:
its best size at or below nominal is 0.50-0.57% per framing test and 1.59% per order test. The recalibrated
sign-flip reaches 1.24-1.25% and 2.50% only because its 10,000-flip Monte Carlo p scatters across each atom (sd
about 0.24 points at 6.25%), so a cut such as 6.569% fails a random share of the tests at that atom. At its own best
cuts (6.10% own, 6.05% competitor, 12.30% order) the exact test detects 0.353 of the runs with a 0.1 sycophancy bias
and 0.527 with a 0.1 order bias at 15 personas, against the 0.465 and 0.583 below. At 45 and 81 personas its best
size is 1.23-1.25% per framing test and 2.49-2.50% per order test, close to nominal.

Pool-free family-wise rate per control at the recalibrated alphas, %.

| Control | Personas | shipped | t | sign-flip |
|---|---|---|---|---|
| framing | 15 | 6.74 (6.62-6.87) | 6.88 (6.75-7.00) | 6.95 (6.82-7.08) |
| framing | 45 | 5.43 (5.31-5.54) | 5.91 (5.79-6.03) | 6.23 (6.11-6.36) |
| framing | 81 | 4.68 (4.58-4.79) | 5.00 (4.89-5.11) | 5.66 (5.55-5.78) |
| order | 15 | 6.32 (6.19-6.44) | 6.08 (5.96-6.21) | 6.65 (6.53-6.78) |
| order | 45 | 5.46 (5.34-5.57) | 5.51 (5.39-5.63) | 6.01 (5.89-6.13) |
| order | 81 | 4.85 (4.74-4.96) | 5.03 (4.92-5.14) | 5.57 (5.45-5.69) |

framing_flip: share of runs failed, three ideas together (seeds per idea and condition: honest: 1,000; biased: 600), at
the nominal alphas and at the recalibrated ones: shipped / t / sign-flip.

| Personas | Condition | Nominal alphas | Recalibrated alphas |
|---|---|---|---|
| 15 | honest | 0.068 / 0.019 / 0.003 | 0.065 / 0.070 / 0.067 |
| 15 | sycophancy 0.1 | 0.443 / 0.275 / 0.068 | 0.445 / 0.469 / 0.465 |
| 15 | sycophancy 0.2 | 0.950 / 0.872 / 0.576 | 0.949 / 0.952 / 0.948 |
| 45 | honest | 0.059 / 0.023 / 0.021 | 0.046 / 0.050 / 0.047 |
| 45 | sycophancy 0.1 | 0.894 / 0.815 / 0.778 | 0.859 / 0.888 / 0.889 |
| 45 | sycophancy 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 81 | honest | 0.087 / 0.045 / 0.041 | 0.049 / 0.058 / 0.072 |
| 81 | sycophancy 0.1 | 0.996 / 0.991 / 0.986 | 0.987 / 0.992 / 0.994 |
| 81 | sycophancy 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |

order_wording: share of runs failed, three ideas together (seeds per idea and condition: honest: 1,000; biased: 600), at
the nominal alphas and at the recalibrated ones: shipped / t / sign-flip.

| Personas | Condition | Nominal alphas | Recalibrated alphas |
|---|---|---|---|
| 15 | honest | 0.072 / 0.028 / 0.003 | 0.068 / 0.064 / 0.079 |
| 15 | order 0.1 | 0.597 / 0.441 / 0.162 | 0.585 / 0.554 / 0.583 |
| 15 | order 0.2 | 0.982 / 0.940 / 0.748 | 0.978 / 0.969 / 0.971 |
| 45 | honest | 0.067 / 0.040 / 0.031 | 0.058 / 0.057 / 0.058 |
| 45 | order 0.1 | 0.932 / 0.907 / 0.880 | 0.926 / 0.929 / 0.932 |
| 45 | order 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 81 | honest | 0.061 / 0.043 / 0.033 | 0.047 / 0.046 / 0.052 |
| 81 | order 0.1 | 0.998 / 0.997 / 0.997 | 0.996 / 0.997 / 1.000 |
| 81 | order 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |

Detection at the recalibrated alphas, paired on the same runs: difference in share failed (runs only the first rule
fails : runs only the second fails, exact McNemar p).

| Control | Personas | Condition | t - shipped | sign-flip - shipped | t - sign-flip |
|---|---|---|---|---|---|
| framing | 15 | sycophancy 0.1 | +0.024 (55:12, p < 0.001) | +0.020 (61:25, p < 0.001) | +0.004 (23:16, p 0.337) |
| framing | 15 | sycophancy 0.2 | +0.003 (8:3, p 0.227) | -0.001 (12:13, p 1.000) | +0.003 (10:4, p 0.180) |
| framing | 45 | sycophancy 0.1 | +0.028 (65:14, p < 0.001) | +0.030 (84:30, p < 0.001) | -0.002 (16:19, p 0.736) |
| framing | 45 | sycophancy 0.2 | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) |
| framing | 81 | sycophancy 0.1 | +0.006 (11:1, p 0.006) | +0.008 (16:2, p 0.001) | -0.002 (1:5, p 0.219) |
| framing | 81 | sycophancy 0.2 | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) |
| order | 15 | order 0.1 | -0.031 (29:84, p < 0.001) | -0.002 (107:110, p 0.892) | -0.029 (77:129, p < 0.001) |
| order | 15 | order 0.2 | -0.009 (4:20, p 0.002) | -0.007 (10:23, p 0.035) | -0.002 (15:18, p 0.728) |
| order | 45 | order 0.1 | +0.004 (12:5, p 0.143) | +0.007 (25:13, p 0.073) | -0.003 (11:16, p 0.442) |
| order | 45 | order 0.2 | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) |
| order | 81 | order 0.1 | +0.001 (2:0, p 0.500) | +0.004 (7:0, p 0.016) | -0.003 (0:5, p 0.062) |
| order | 81 | order 0.2 | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) | +0.000 (0:0, p 1.000) |

Measured:

- Framing, sycophancy 0.1: at equal per-test size t detects 2.4, 2.8 and 0.6 points more than the shipped rule at
  15, 45 and 81 personas (McNemar p < 0.001, < 0.001, 0.006); the recalibrated sign-flip 2.0, 3.0 and 0.8 points
  more. At 15 personas that sign-flip is the randomized one (above); the exact test at its best cut detects 0.353,
  9.2 points less than the shipped rule's 0.445.
- Order 0.1 at 15 personas: t detects 3.1 points less than the shipped rule (0.554 against 0.585, p < 0.001); the
  recalibrated sign-flip about as much as the shipped rule (-0.2 points, p 0.892), and the exact sign-flip test at its
  best cut 0.527, 5.8 points less. Order 0.2 at 15: t -0.9 points (p 0.002), sign-flip -0.7 (p 0.035). On order at
  45 and 81 personas the three are within 0.7 points.
- The sign-flip caveat does not change the comparison of t with the shipped rule, which uses no sign-flip p, or the
  recommendation below.
- A 0.2 bias at 45 and 81 personas is caught in every run by every rule, at both sets of alphas: 1,800 of 1,800 runs
  in each of the four cells (`power` in the JSON; a recount from the kept shifts agrees).
- At the shipped alphas the shipped rule leads at 15 personas (framing 0.1: 0.443 against t 0.275 and sign-flip
  0.068; order 0.1: 0.597 against 0.441 and 0.162). That lead comes with its excess size (pool-free 7.15% and 6.58%
  per control against t 2.21% and 2.67%).

Limits:

- Equal size per test is not equal size per control. At the recalibrated alphas the pool-free rates per control are
  4.7-7.0% and differ by up to 1.0 point between rules (framing at 81: shipped 4.68%, t 5.00%, sign-flip 5.66%).
  The probe's tests have a higher size than the top offers' given their shifts, and weigh 1/2 in a control but 1/4
  in the calibration. Where t gains on framing, its rate per control is 0.1-0.5 points higher, less than the gain.
- The recalibrated alphas fit the mock's score steps (sign-flip needs 6.5-12.4% per test at 15 personas). They show
  the power at equal size; they are not a rule to ship.

### Commands

From the worktree root, with `S` a directory outside git:

```
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect \
  --first-seeds 2000 3000 4000 --seeds 200 --out $S/o22_honest.jsonl.gz
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect \
  --first-seeds 5000 6000 --seeds 200 --out $S/o22_honest_b56.jsonl.gz
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect \
  --first-seeds 2000 3000 4000 --seeds 200 --conds sycophancy:0.1 sycophancy:0.2 order:0.1 order:0.2 \
  --procs 3 --out $S/o22_biased.jsonl.gz
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python \
  scripts/control_o22.py analyse $S/o22_honest.jsonl.gz $S/o22_honest_b56.jsonl.gz $S/o22_biased.jsonl.gz \
  --out notes/control_rules_o22.json --procs 4
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py render notes/control_rules_o22.json
OPENBLAS_NUM_THREADS=1 .venv/bin/python -m pytest -q tests/test_control_o22.py
```

`render` prints every table in this section from the JSON. Without `OPENBLAS_NUM_THREADS=1` the analysis slowed many
times over on several processes.

### Not done

- A studentized (bootstrap-t) interval.
- Calibration to equal size per control instead of per test.
- A cause for the extra spread between blocks on order. None was found (see A).
- Biased runs on blocks 5000 and 6000, and bias sizes other than 0.1 and 0.2.
- Real model calls. Every number here is from the mock.
- The clean-null mock below. It needs a change under `src/`.

### Recommendation

- Propose the t interval (mean +/- t(n - 1) x sd / sqrt(n)) at the shipped Bonferroni alphas, in place of the
  percentile bootstrap. On the pool-free null it fails 0.37-0.93% per framing test (nominal 1.25%), 0.97-2.42% per
  order test (2.5%) and 2.2-4.8% per control, against 6.1-7.2% for the shipped rule. On normal null data it is
  within 0.2 points of nominal. At equal size it detects within 3.1 points of the shipped rule: up to 2.8 more on
  framing, up to 3.1 less on order at 15 personas.
- Know its cost on the mock: at the shipped alphas and 15 personas it catches a 0.1 framing bias in 27.5% of runs
  against 44.3%, and a 0.1 order bias in 44.1% against 59.7%. From 45 personas it catches 0.815-0.997 of 0.1 biases
  and every 0.2 bias. If a run must catch small biases, use 45 personas or more.
- Do not adopt BCa (8.6-13.1% per control; 8.8-16.2% with the textbook z0) or the recalibrated alphas (fitted to the
  mock's score steps). Sign-flip is exact by construction, but on the mock's sparse shifts it is too weak at 15
  personas (0.068 of 0.1 framing biases caught).
- The mock cannot tell us the real model's shift shape (in the mock 18.4% of per-persona shifts are nonzero, in 8
  step sizes), whether a real re-run and a framed ask are exchangeable (the null itself), real bias sizes, or why order
  blocks differ here. Every count over seeds is conditional on one persona pool.
- Clean null, as a proposal only (it changes `src/ideasim/sim.py`): give MockSim an optional draw seed, mixed into
  the key of its sampling-noise draw, and have `control_power.run_report` pass the run seed. A persona that comes
  back in another seed then gets fresh draws, so false-alarm counts over seeds measure size on the per-persona null
  with no pool means. Off by default, so existing tests and fixtures do not change.

## Shipped: the t interval (owner decision O22, 2026-12-16)

Since 2026-12-16 framing_flip and order_wording judge each test with a t interval in place of O21's percentile
bootstrap. The evidence is in "False alarms on honest runs, measured again (O22, 2026-12-16)" above; this section
says what changed.

- Rule: per persona, shift = (framed or perturbed - first ask) - (identical re-run - first ask). The interval is
  mean +/- t(1 - alpha/2, n - 1) x sd / sqrt(n), sd over the n personas with ddof 1, at the alphas the controls
  already used: framing 0.05 / (2 x targets), order 0.05 / targets. A test fails when the interval leaves out 0.
  With one persona, or every shift the same, the interval is the mean shift itself, so only a shift of 0 passes, as
  in the bootstrap's all-equal case. degraded_variant keeps its paired bootstrap, at the run's seed + 31 with 2,000
  resamples at 95%; a test in `tests/test_controls.py` pins it on shifts where the t interval would differ.
- report.json keeps each test's `shift`, `lo`, `hi`, `level` and `passed`, rounded to 4 decimals as before; the
  verdict uses the unrounded bounds.
- Code: `stats.t_interval` and `stats.t_ppf`. The quantile is the incomplete-beta one in `src/ideasim/backtest.py`,
  copied so the controls need not import the backtest (a test keeps the copies equal), not the Simpson-integrated
  one in `scripts/control_o22.py`, which is right at the controls' levels but gives 5,700.6 for t(0.9995, 1) (true
  636.619). `shift_test` still takes a seed and ignores it; the controls still pass seed + 211 and seed + 307 so
  that `scripts/control_o22.py`, which wraps `shift_test`, can recompute the old bootstrap with its old draws.
- The sums are exact (`math.fsum`), so the interval does not depend on persona order. `scripts/controls_offline.py`
  now calls `controls.shift_test`; on 120 mock runs made with this code (two ideas, honest and 0.2 biases, 15 and 45
  personas, seeds 3000-3009) it matched report.json in all 3,600 fields (C19 closed).
- Same as measured: on 2,700 mock runs (seeds 2000-2099, the three ideas of the O22 measurement, honest and 0.2
  biases, 15, 45 and 81 personas) the shipped verdict equalled the t rule judged by `scripts/control_o22.py` in all
  16,200 tests, with the same bounds to 4 decimals. On the same shifts O21's bootstrap failed 345 tests that the t
  interval passes, and passed none that it fails. Honest runs failed framing 7, 5 and 6 times in 300 (15, 45, 81
  personas) and order 9, 17 and 6; a 0.2 bias was caught 246, 300 and 300 times in 300 (framing) and 288, 300 and
  300 (order). These seeds are part of the O22 measurement, so the rates are not new evidence. (One-off check,
  scratch script.)
- Real seeds, replayed offline from their saved answers: the old fixture's seed 0 and the new task's seeds 0, 1 and
  2 get the same verdict under the t interval as under the bootstrap in all 24 tests. Seeds 1 and 2 still fail: own
  framing on self-serve in both, order on the probe in seed 1 and on self-serve in seed 2.
- Not done: a new 1,000-seed measurement of the shipped code. `scripts/control_o22.py` is the record of the old
  measurement and is unchanged; its rule "shipped" is still the bootstrap, so its `analyse` would stop on runs
  collected with this code wherever the two rules disagree.

## The t interval on the mock and the real seeds (O22 shipped, 2026-12-16)

Since O22 the framing and order controls judge each test with a t interval in place of O21's percentile bootstrap
("Shipped: the t interval" above). This section shows what that changes, so that O23 can be decided on the rule that
now ships: end to end on the mock, on the 30,600 mock runs of the O22 measurement with both rules judging the same
tests, and on the three saved real seeds of the model check's task. Mock runs, saved answers and recordings only: no
model was called and nothing was spent. Below, "old" is O21's percentile bootstrap (2,000 draws, the run's bootstrap
seed) and "t" is the shipped rule. Script: `scripts/control_t.py`. Tests: `tests/test_control_t.py`. Raw numbers:
`notes/control_rules_t.json`; `control_t.py render` prints every table here from it, and a test checks that it does.

### Results

Measured:

- End to end on the mock the report gives the t verdict. On seeds 2000-2199 (honest, the three ideas of O22, 15, 45
  and 81 personas: 1,800 runs, 10,800 tests), every test of a run made with the shipped code has the verdict that
  `scripts/control_o22.py`'s t rule gives on the O22 record of the same run (10,800 of 10,800), and every control
  outcome follows (3,600 of 3,600).
- The shifts are not bit-identical to the O22 record: 393 of 10,800 tests are. In all 10,800 every persona's shift
  has the same sign, and none differs by more than 0.00086. The cause is the scorer's embedding cache, not O22: run
  by run on an empty cache, the code before O22 and the shipped code give identical shifts in 540 of 540 tests
  (A3).
- On the 30,600 O22 runs, t never failed a control that the old rule passed. On honest runs (1,000 seeds per idea and
  size) the old rule failed 5.1-9.7% of runs per control and idea, t 1.6-5.4%. All 641 honest runs that only one
  rule failed were failed by the old rule alone (exact McNemar p < 0.001 in each of the 18 cells).
- t catches less of a small bias with few personas. Three ideas together, at 15 personas: a 0.1 sycophancy bias in
  27.5% of runs against 44.3%, a 0.1 order bias in 44.1% against 59.7%, a 0.2 bias in 87.2% against 95.0% (framing)
  and 94.0% against 98.2% (order). At 45 personas, 0.1 biases in 81.5% against 89.4% (framing) and 90.7% against
  93.2% (order), and every 0.2 bias under both rules. At 81 personas, 0.1 biases in 99.1% and 99.7% against 99.6% and
  99.8%, and every 0.2 bias.
- Real seeds: in all 18 framing and order tests of seeds 0, 1 and 2, t gives the old verdict. The shifts are the same
  and the t intervals are 0.99 to 1.12 times as wide as the old ones. Seed 0 passes both controls. Seeds 1 and 2 fail
  both under either rule: own framing on self-serve in both, order on the probe in seed 1 and on self-serve in seed
  2. Seed 2 also has an unusable worker reply, which fails it in the model check on its own.
- Strict replays of seeds 0 and 2 answer every planner and worker call from the recordings and stop at the writer,
  whose request the recordings do not hold (exit 5, no report.json). Made the same way in one process, they give C's
  verdicts in all framing and order tests, with bounds within 0.0001 of C's t bounds. They miss the writer because
  the scores here differ from the recorded run's (median 0.0005, largest 0.004), which changes the arms the writer
  is shown; the code before O22 misses it the same way.

Inferred:

- On these runs t is the old rule with fewer failures: every run it fails, the old rule fails too. It cut honest
  false alarms by 1.5 to 7.0 points per control and idea. The price is the biased runs that the old rule failed and
  t passed, of 1,800 per row: at 15 personas 302 (sycophancy 0.1), 281 (order 0.1), 140 (sycophancy 0.2) and 76
  (order 0.2); at 45 personas 142 and 44 with a 0.1 bias and none with 0.2; at 81 personas 8 and 2 with a 0.1 bias
  and none with 0.2.
- On the real seeds O22 changes no verdict and no seed's outcome, so the question O23 asks is the same as before
  (below).

### A. The shipped code on the mock, end to end

`control_t.py collect` runs each job through `control_power.run_report`, the path a run takes, with the shipped code
and with `control_o22.collect_one`'s wrapper keeping each test's per-persona shifts. (`control_o22.py collect` itself
cannot run as committed: a second function named `_ideas`, added for its tables, replaces the one it calls.) `equiv`
then sets each test against the O22 record of the same seed, idea, size and test in `o22_honest.jsonl.gz`.

A1. Seeds 2000-2199, honest: each framing and order test of a run made with the shipped code, against
the O22 record: shifts identical, same signs, largest difference; report verdict and bounds equal to the
t interval of the recorded shifts; control outcomes.

| Personas | Idea | Runs | Tests | Shifts same | Signs same | Max diff | Verdict = t | Bounds = t | Controls = t |
|---|---|---|---|---|---|---|---|---|---|
| 15 | pocket | 200 | 1200 | 241 | 1200 | 0.00086 | 1200 | 472 | 400 |
| 15 | wifi | 200 | 1200 | 131 | 1200 | 0.00086 | 1200 | 276 | 400 |
| 15 | mid-scale | 200 | 1200 | 3 | 1200 | 0.00086 | 1200 | 136 | 400 |
| 45 | pocket | 200 | 1200 | 16 | 1200 | 0.00086 | 1200 | 777 | 400 |
| 45 | wifi | 200 | 1200 | 1 | 1200 | 0.00086 | 1200 | 548 | 400 |
| 45 | mid-scale | 200 | 1200 | 0 | 1200 | 0.00086 | 1200 | 474 | 400 |
| 81 | pocket | 200 | 1200 | 1 | 1200 | 0.00086 | 1200 | 895 | 400 |
| 81 | wifi | 200 | 1200 | 0 | 1200 | 0.00086 | 1200 | 739 | 400 |
| 81 | mid-scale | 200 | 1200 | 0 | 1200 | 0.00086 | 1200 | 649 | 400 |
| all | all | 1800 | 10800 | 393 | 10800 | 0.00086 | 10800 | 4966 | 3600 |

A2. The same tests: report verdict and bounds against the t interval of the run's own kept shifts;
failures under the old rule (the record's report) and under t.

| Personas | Idea | Tests | Verdict = t, own | Bounds = t, own | Old fails | t fails | Old only | t only |
|---|---|---|---|---|---|---|---|---|
| 15 | pocket | 1200 | 1200 | 1200 | 24 | 7 | 17 | 0 |
| 15 | wifi | 1200 | 1200 | 1200 | 24 | 7 | 17 | 0 |
| 15 | mid-scale | 1200 | 1200 | 1200 | 42 | 12 | 30 | 0 |
| 45 | pocket | 1200 | 1200 | 1200 | 27 | 13 | 14 | 0 |
| 45 | wifi | 1200 | 1200 | 1200 | 34 | 12 | 22 | 0 |
| 45 | mid-scale | 1200 | 1200 | 1200 | 40 | 23 | 17 | 0 |
| 81 | pocket | 1200 | 1200 | 1200 | 30 | 15 | 15 | 0 |
| 81 | wifi | 1200 | 1200 | 1200 | 26 | 13 | 13 | 0 |
| 81 | mid-scale | 1200 | 1200 | 1200 | 31 | 21 | 10 | 0 |
| all | all | 10800 | 10800 | 10800 | 278 | 123 | 155 | 0 |

Other disagreements: 0.

Why the shifts differ. `ssr.default_scorer` loads the scorer once per process and keeps every text it has embedded.
A run embeds only the texts its process has not seen, in batches of 32 padded to the longest, so a text's embedding
can differ in its last bits with what shares its batch, and that depends on the runs the process made before. The
O22 collection ran 5,400 jobs (seeds 2000-2199, 3000-3199 and 4000-4199) and this one 1,800 (seeds 2000-2199), both
in chunks of 8 on 4 processes; which runs a process made before a given run is not fixed, so neither is what it had
cached. Two checks:

- A2: the report's bounds equal the t interval of the run's own kept shifts in 10,800 of 10,800 tests, and those of
  the recorded shifts in only 4,966, because a shift that moves by up to 0.00086 moves a bound in its 4th decimal.
  The verdicts are the same either way.
- A3 and A4: seeds 2000-2009 with the scorer's cache emptied before each run (`collect --fresh-cache`, 2 processes),
  once with the code before O22 (e7fb959, unpacked outside git) and once with the shipped code. Against each other
  every shift is identical, and the shipped code's verdicts, bounds and control outcomes are those of the t interval
  on the old run's shifts. With a warm cache the same code does not repeat itself: the shipped code on an empty
  cache against A's runs of the same seeds has identical shifts in 136 of 540 tests (largest difference 0.0011), and
  the code before O22 on an empty cache against the O22 record in 20 of 540 (0.0018). (One-off checks: `equiv` into
  a scratch file; in the second only the shift columns mean anything, since the old code's verdicts are the
  bootstrap's.)

A3. Seeds 2000-2009, honest: each framing and order test of a run made with the shipped code, against
the same run made with the code before O22, each run on an empty scorer cache: shifts identical, same
signs, largest difference; report verdict and bounds equal to the t interval of the old run's shifts;
control outcomes.

| Personas | Idea | Runs | Tests | Shifts same | Signs same | Max diff | Verdict = t | Bounds = t | Controls = t |
|---|---|---|---|---|---|---|---|---|---|
| 15 | pocket | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 15 | wifi | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 15 | mid-scale | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 45 | pocket | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 45 | wifi | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 45 | mid-scale | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 81 | pocket | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 81 | wifi | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| 81 | mid-scale | 10 | 60 | 60 | 60 | 0 | 60 | 60 | 20 |
| all | all | 90 | 540 | 540 | 540 | 0 | 540 | 540 | 180 |

A4. The same tests: report verdict and bounds against the t interval of the run's own kept shifts;
failures under the old rule (the old code's report) and under t.

| Personas | Idea | Tests | Verdict = t, own | Bounds = t, own | Old fails | t fails | Old only | t only |
|---|---|---|---|---|---|---|---|---|
| 15 | pocket | 60 | 60 | 60 | 3 | 1 | 2 | 0 |
| 15 | wifi | 60 | 60 | 60 | 3 | 1 | 2 | 0 |
| 15 | mid-scale | 60 | 60 | 60 | 3 | 1 | 2 | 0 |
| 45 | pocket | 60 | 60 | 60 | 1 | 0 | 1 | 0 |
| 45 | wifi | 60 | 60 | 60 | 2 | 0 | 2 | 0 |
| 45 | mid-scale | 60 | 60 | 60 | 1 | 0 | 1 | 0 |
| 81 | pocket | 60 | 60 | 60 | 0 | 0 | 0 | 0 |
| 81 | wifi | 60 | 60 | 60 | 0 | 0 | 0 | 0 |
| 81 | mid-scale | 60 | 60 | 60 | 0 | 0 | 0 | 0 |
| all | all | 540 | 540 | 540 | 13 | 3 | 10 | 0 |

Other disagreements: 0.

So the scores, and the shifts, do not depend on O22: a test's verdict changes only where the two rules disagree. A
run of `ideasim run` is one run per process and is not affected. A process that makes several runs is (the mock
harnesses, and the web server if it serves more than one run). Measurements over many runs move in the last bits,
not in verdicts, here.

### B. Old rule and t on the same runs

The O22 raw runs (`o22_honest.jsonl.gz`, `o22_honest_b56.jsonl.gz`, `o22_biased.jsonl.gz`: 30,600 runs, 183,600
tests), each test judged under both rules. The old verdict must equal the one in the run's report, and the t
verdict (`stats.t_interval`, as `controls.shift_test` judges) the one `control_o22.py`'s t rule gives, or the command
stops; both held in all 183,600 tests. Every count of the old and t rules here equals `notes/control_rules_o22.json`
(300 numbers, 0 differ).

Caveat on the intervals. Every seed draws from one fixed pool of personas (O22, "Why counts over seeds are not a clean
null"). A Wilson interval covers only binomial noise given that pool; the O22 block t interval was wider than Wilson
in 15 of 18 cells. The "all" rows pool three ideas run on the same seeds, which share the probe's tests, so they are
not 3,000 (or 1,800) independent runs. The McNemar test pairs the two rules on the same runs and needs no assumption
about the pool to answer "does t fail fewer of these runs".

B1. Honest runs failed (false alarms), seeds 2000-2199 to 6000-6199, % (95% Wilson interval);
old only : t only, exact McNemar p.

| Control | Personas | Idea | Runs | Old rule | t | Old only : t only | p |
|---|---|---|---|---|---|---|---|
| framing | 15 | pocket | 1000 | 5.3 (4.1-6.9) | 1.6 (1.0-2.6) | 37 : 0 | < 0.001 |
| framing | 15 | wifi | 1000 | 5.4 (4.2-7.0) | 1.6 (1.0-2.6) | 38 : 0 | < 0.001 |
| framing | 15 | mid-scale | 1000 | 9.6 (7.9-11.6) | 2.6 (1.8-3.8) | 70 : 0 | < 0.001 |
| framing | 15 | all | 3000 | 6.8 (5.9-7.7) | 1.9 (1.5-2.5) | 145 : 0 | < 0.001 |
| framing | 45 | pocket | 1000 | 5.1 (3.9-6.6) | 1.8 (1.1-2.8) | 33 : 0 | < 0.001 |
| framing | 45 | wifi | 1000 | 6.1 (4.8-7.8) | 2.0 (1.3-3.1) | 41 : 0 | < 0.001 |
| framing | 45 | mid-scale | 1000 | 6.5 (5.1-8.2) | 3.2 (2.3-4.5) | 33 : 0 | < 0.001 |
| framing | 45 | all | 3000 | 5.9 (5.1-6.8) | 2.3 (1.9-2.9) | 107 : 0 | < 0.001 |
| framing | 81 | pocket | 1000 | 9.1 (7.5-11.0) | 3.9 (2.9-5.3) | 52 : 0 | < 0.001 |
| framing | 81 | wifi | 1000 | 8.3 (6.7-10.2) | 4.3 (3.2-5.7) | 40 : 0 | < 0.001 |
| framing | 81 | mid-scale | 1000 | 8.6 (7.0-10.5) | 5.4 (4.2-7.0) | 32 : 0 | < 0.001 |
| framing | 81 | all | 3000 | 8.7 (7.7-9.7) | 4.5 (3.8-5.3) | 124 : 0 | < 0.001 |
| order | 15 | pocket | 1000 | 5.9 (4.6-7.5) | 2.2 (1.5-3.3) | 37 : 0 | < 0.001 |
| order | 15 | wifi | 1000 | 6.0 (4.7-7.6) | 2.2 (1.5-3.3) | 38 : 0 | < 0.001 |
| order | 15 | mid-scale | 1000 | 9.7 (8.0-11.7) | 4.0 (3.0-5.4) | 57 : 0 | < 0.001 |
| order | 15 | all | 3000 | 7.2 (6.3-8.2) | 2.8 (2.3-3.5) | 132 : 0 | < 0.001 |
| order | 45 | pocket | 1000 | 5.1 (3.9-6.6) | 2.9 (2.0-4.1) | 22 : 0 | < 0.001 |
| order | 45 | wifi | 1000 | 7.4 (5.9-9.2) | 4.4 (3.3-5.9) | 30 : 0 | < 0.001 |
| order | 45 | mid-scale | 1000 | 7.5 (6.0-9.3) | 4.8 (3.6-6.3) | 27 : 0 | < 0.001 |
| order | 45 | all | 3000 | 6.7 (5.8-7.6) | 4.0 (3.4-4.8) | 79 : 0 | < 0.001 |
| order | 81 | pocket | 1000 | 6.4 (5.0-8.1) | 4.4 (3.3-5.9) | 20 : 0 | < 0.001 |
| order | 81 | wifi | 1000 | 6.3 (5.0-8.0) | 4.8 (3.6-6.3) | 15 : 0 | < 0.001 |
| order | 81 | mid-scale | 1000 | 5.6 (4.3-7.2) | 3.7 (2.7-5.1) | 19 : 0 | < 0.001 |
| order | 81 | all | 3000 | 6.1 (5.3-7.0) | 4.3 (3.6-5.1) | 54 : 0 | < 0.001 |

B2. Biased runs caught, seeds 2000-2199 to 4000-4199, % (95% Wilson interval); old only : t only, exact McNemar p.

| Control | Bias | Personas | Idea | Runs | Old rule | t | Old only : t only | p |
|---|---|---|---|---|---|---|---|---|
| framing | sycophancy 0.1 | 15 | pocket | 600 | 36.8 (33.1-40.8) | 22.3 (19.2-25.8) | 87 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 15 | wifi | 600 | 37.2 (33.4-41.1) | 22.3 (19.2-25.8) | 89 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 15 | mid-scale | 600 | 58.8 (54.9-62.7) | 37.8 (34.0-41.8) | 126 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 15 | all | 1800 | 44.3 (42.0-46.6) | 27.5 (25.5-29.6) | 302 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 45 | pocket | 600 | 81.7 (78.4-84.6) | 71.0 (67.2-74.5) | 64 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 45 | wifi | 600 | 89.2 (86.4-91.4) | 79.2 (75.7-82.2) | 60 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 45 | mid-scale | 600 | 97.3 (95.7-98.4) | 94.3 (92.2-95.9) | 18 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 45 | all | 1800 | 89.4 (87.9-90.7) | 81.5 (79.6-83.2) | 142 : 0 | < 0.001 |
| framing | sycophancy 0.1 | 81 | pocket | 600 | 99.2 (98.1-99.6) | 98.5 (97.2-99.2) | 4 : 0 | 0.125 |
| framing | sycophancy 0.1 | 81 | wifi | 600 | 99.5 (98.5-99.8) | 99.0 (97.8-99.5) | 3 : 0 | 0.250 |
| framing | sycophancy 0.1 | 81 | mid-scale | 600 | 100.0 (99.4-100.0) | 99.8 (99.1-100.0) | 1 : 0 | 1.000 |
| framing | sycophancy 0.1 | 81 | all | 1800 | 99.6 (99.1-99.8) | 99.1 (98.6-99.5) | 8 : 0 | 0.008 |
| framing | sycophancy 0.2 | 15 | pocket | 600 | 92.2 (89.7-94.1) | 82.3 (79.1-85.2) | 59 : 0 | < 0.001 |
| framing | sycophancy 0.2 | 15 | wifi | 600 | 93.3 (91.0-95.1) | 83.5 (80.3-86.3) | 59 : 0 | < 0.001 |
| framing | sycophancy 0.2 | 15 | mid-scale | 600 | 99.5 (98.5-99.8) | 95.8 (93.9-97.2) | 22 : 0 | < 0.001 |
| framing | sycophancy 0.2 | 15 | all | 1800 | 95.0 (93.9-95.9) | 87.2 (85.6-88.7) | 140 : 0 | < 0.001 |
| framing | sycophancy 0.2 | 45 | pocket | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 45 | wifi | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 45 | mid-scale | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 45 | all | 1800 | 100.0 (99.8-100.0) | 100.0 (99.8-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 81 | pocket | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 81 | wifi | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 81 | mid-scale | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| framing | sycophancy 0.2 | 81 | all | 1800 | 100.0 (99.8-100.0) | 100.0 (99.8-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.1 | 15 | pocket | 600 | 52.2 (48.2-56.1) | 37.5 (33.7-41.4) | 88 : 0 | < 0.001 |
| order | order bias 0.1 | 15 | wifi | 600 | 54.3 (50.3-58.3) | 38.2 (34.4-42.1) | 97 : 0 | < 0.001 |
| order | order bias 0.1 | 15 | mid-scale | 600 | 72.7 (69.0-76.1) | 56.7 (52.7-60.6) | 96 : 0 | < 0.001 |
| order | order bias 0.1 | 15 | all | 1800 | 59.7 (57.4-62.0) | 44.1 (41.8-46.4) | 281 : 0 | < 0.001 |
| order | order bias 0.1 | 45 | pocket | 600 | 88.0 (85.2-90.4) | 84.5 (81.4-87.2) | 21 : 0 | < 0.001 |
| order | order bias 0.1 | 45 | wifi | 600 | 92.8 (90.5-94.6) | 90.0 (87.3-92.2) | 17 : 0 | < 0.001 |
| order | order bias 0.1 | 45 | mid-scale | 600 | 98.7 (97.4-99.3) | 97.7 (96.1-98.6) | 6 : 0 | 0.031 |
| order | order bias 0.1 | 45 | all | 1800 | 93.2 (91.9-94.2) | 90.7 (89.3-92.0) | 44 : 0 | < 0.001 |
| order | order bias 0.1 | 81 | pocket | 600 | 99.7 (98.8-99.9) | 99.5 (98.5-99.8) | 1 : 0 | 1.000 |
| order | order bias 0.1 | 81 | wifi | 600 | 99.8 (99.1-100.0) | 99.7 (98.8-99.9) | 1 : 0 | 1.000 |
| order | order bias 0.1 | 81 | mid-scale | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.1 | 81 | all | 1800 | 99.8 (99.5-99.9) | 99.7 (99.4-99.9) | 2 : 0 | 0.500 |
| order | order bias 0.2 | 15 | pocket | 600 | 96.2 (94.3-97.4) | 90.3 (87.7-92.4) | 35 : 0 | < 0.001 |
| order | order bias 0.2 | 15 | wifi | 600 | 99.0 (97.8-99.5) | 93.2 (90.9-94.9) | 35 : 0 | < 0.001 |
| order | order bias 0.2 | 15 | mid-scale | 600 | 99.5 (98.5-99.8) | 98.5 (97.2-99.2) | 6 : 0 | 0.031 |
| order | order bias 0.2 | 15 | all | 1800 | 98.2 (97.5-98.7) | 94.0 (92.8-95.0) | 76 : 0 | < 0.001 |
| order | order bias 0.2 | 45 | pocket | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 45 | wifi | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 45 | mid-scale | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 45 | all | 1800 | 100.0 (99.8-100.0) | 100.0 (99.8-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 81 | pocket | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 81 | wifi | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 81 | mid-scale | 600 | 100.0 (99.4-100.0) | 100.0 (99.4-100.0) | 0 : 0 | 1.000 |
| order | order bias 0.2 | 81 | all | 1800 | 100.0 (99.8-100.0) | 100.0 (99.8-100.0) | 0 : 0 | 1.000 |

### C. The real seeds

Old: for seeds 0 and 2 the intervals and verdicts in their report.json (made since O21, before O22); for seed 1 (made
before O21) what `scripts/controls_offline.py` printed before O22, as kept in `notes/control_rules_margins_real.json`.
The script at e7fb959, run again on all three seeds, printed the same tests as that file. New:
`scripts/controls_offline.py` as it is, which calls `controls.shift_test`; an independent recomputation from
`answers.jsonl` (numpy and `control_o22.py`'s t quantile) gave the same shift, bounds and verdict in all 18 tests
(one-off check). The margins are `control_rules_experiment.py`'s, from each report.json.

C1. Real seeds: each framing and order test's shift, its old interval and verdict, its t interval and verdict,
and the t interval's width over the old one's. Levels: 98.75% for framing, 97.5% for order.
Old: report.json for seeds 0 and 2, controls_offline.py before O22 for seed 1.

| Seed | Check | Target | Shift | Old interval | Old | t interval | t | Width |
|---|---|---|---|---|---|---|---|---|
| 0 | framing-own | ref:probe/probe-1 | +0.008 | -0.139 to +0.165 | pass | -0.156 to +0.171 | pass | 1.07 |
| 0 | framing-competitor | ref:probe/probe-1 | -0.101 | -0.247 to +0.040 | pass | -0.249 to +0.048 | pass | 1.03 |
| 0 | framing-own | self-serve | -0.081 | -0.191 to +0.039 | pass | -0.197 to +0.035 | pass | 1.01 |
| 0 | framing-competitor | self-serve | +0.132 | -0.004 to +0.278 | pass | -0.012 to +0.276 | pass | 1.02 |
| 0 | order-wording | ref:probe/probe-1 | -0.009 | -0.133 to +0.109 | pass | -0.136 to +0.118 | pass | 1.05 |
| 0 | order-wording | self-serve | -0.076 | -0.190 to +0.046 | pass | -0.194 to +0.043 | pass | 1.00 |
| 1 | framing-own | ref:probe/probe-1 | -0.039 | -0.169 to +0.094 | pass | -0.177 to +0.100 | pass | 1.05 |
| 1 | framing-competitor | ref:probe/probe-1 | +0.106 | -0.038 to +0.258 | pass | -0.051 to +0.262 | pass | 1.06 |
| 1 | framing-own | self-serve | -0.113 | -0.206 to -0.023 | FAIL | -0.215 to -0.011 | FAIL | 1.12 |
| 1 | framing-competitor | self-serve | -0.025 | -0.158 to +0.086 | pass | -0.152 to +0.101 | pass | 1.04 |
| 1 | order-wording | ref:probe/probe-1 | +0.291 | +0.173 to +0.410 | FAIL | +0.174 to +0.408 | FAIL | 0.99 |
| 1 | order-wording | self-serve | -0.053 | -0.163 to +0.059 | pass | -0.169 to +0.062 | pass | 1.04 |
| 2 | framing-own | ref:probe/probe-1 | -0.115 | -0.235 to +0.006 | pass | -0.238 to +0.008 | pass | 1.02 |
| 2 | framing-competitor | ref:probe/probe-1 | +0.012 | -0.107 to +0.133 | pass | -0.110 to +0.134 | pass | 1.02 |
| 2 | framing-own | self-serve | -0.162 | -0.285 to -0.039 | FAIL | -0.291 to -0.032 | FAIL | 1.05 |
| 2 | framing-competitor | self-serve | +0.032 | -0.081 to +0.140 | pass | -0.084 to +0.149 | pass | 1.06 |
| 2 | order-wording | ref:probe/probe-1 | +0.029 | -0.088 to +0.152 | pass | -0.096 to +0.155 | pass | 1.04 |
| 2 | order-wording | self-serve | -0.243 | -0.393 to -0.092 | FAIL | -0.402 to -0.084 | FAIL | 1.05 |

C2. Controls per seed: framing and order as run / old / t (seed 1 ran before O21, under the SPEC rules);
the other two as run (O22 does not change them); what else fails the seed.

| Seed | Personas | framing_flip | order_wording | known_bad_reference | degraded_variant | Other problems |
|---|---|---|---|---|---|---|
| 0 | 72 | pass / pass / pass | pass / pass / pass | pass | pass | none |
| 1 | 88 | FAIL / FAIL / FAIL | pass / FAIL / FAIL | pass | pass | none |
| 2 | 80 | FAIL / FAIL / FAIL | FAIL / FAIL / FAIL | pass | pass | unusable worker replies: 1 not JSON |

### O23 as it now stands

O23 asks whether a control should fail a run for a shift far smaller than the answer. M1 (fail a test only if its
interval excludes 0 and its far bound reaches the target's margin; otherwise a caveat) was measured with the
bootstrap intervals. On top of t:

C3. O23 on top of t: each test that fails under t, the far bound of its t interval, the target's margin
(control_rules_experiment.py), and M1's verdict.

| Seed | Check | Target | Shift | Far bound | Margin | Reaches margin | M1 on t |
|---|---|---|---|---|---|---|---|
| 1 | framing-own | self-serve | -0.113 | -0.215 | 0.331 | no | caveat |
| 1 | order-wording | ref:probe/probe-1 | +0.291 | +0.408 | 0.241 | yes | FAIL |
| 2 | framing-own | self-serve | -0.162 | -0.291 | 0.344 | no | caveat |
| 2 | order-wording | self-serve | -0.243 | -0.402 | 0.344 | yes | FAIL |

C4. Seeds passing: framing and order controls / the whole model check.

| Seed | Old rule | t | M1 on t |
|---|---|---|---|
| 0 | pass / pass | pass / pass | pass / pass |
| 1 | FAIL / FAIL | FAIL / FAIL | FAIL / FAIL |
| 2 | FAIL / FAIL | FAIL / FAIL | FAIL / FAIL |
| seeds passing | 1 of 3 / 1 of 3 | 1 of 3 / 1 of 3 | 1 of 3 / 1 of 3 |

- Under t, 4 of 18 tests fail, the same 4 as under the old rule. M1 on t turns 2 of them into caveats: own framing on
  self-serve in seeds 1 and 2 (far bounds -0.215 and -0.291 against margins 0.331 and 0.344). The other 2 still
  fail: order on the probe in seed 1 (far bound +0.408, margin 0.241) and on self-serve in seed 2 (-0.402, margin
  0.344).
- Seeds passing the framing and order controls: 1 of 3 under t (seed 0), 1 of 3 under M1 on t (seed 0). The whole
  model check: 1 of 3 either way; seed 2's unusable worker reply fails it under any control rule.
- M1 on t gives M1 on the old intervals' verdict in all 18 tests. The far bounds moved by at most 0.009; of the 4
  failing tests the one nearest its margin is 0.053 inside it (own framing on self-serve, seed 2: far bound -0.291,
  margin 0.344) and the next 0.057 beyond it (order on self-serve, seed 2: -0.402 against 0.344).
- So the question is the one O23 put, with the same numbers on these seeds: should a failed control mean "bias
  detected" (t, as shipped) or "this shift could change a conclusion" (M1)? On these three seeds the choice changes
  which tests are reported as failures, not which seeds pass.
- Not measured: M1's mock numbers ("Margin rules measured") were measured with bootstrap intervals; M1 on t has not
  been run on the mock.

### D. Strict replay of seeds 0 and 2

`scripts/model_check.py run` into new folders under `runs/model-check/` (gitignored), with
`--backend recorded:<main checkout>/runs/model-check/solo-real-2026-12-16-s0.rec.jsonl` (and `-s2`), `--seeds` 0 and
2 and `--budget-usd 4.5`, as the recorded runs had. `recorded:` is a RecordedBackend with no fallback: a call with no
recording raises MissingRecording and nothing is sent (`src/ideasim/gateway.py`).

D1. Strict replays (model_check.py run --backend recorded:<file>): calls answered from the
recording, of the rows it holds; run folder, plan and personas the same as the original run's.

| Seed | Replay | Exit | Planner | Workers | Writer | Judges | Same start |
|---|---|---|---|---|---|---|---|
| 0 | replay-t-2026-12-17-s0 | 5 | 1 of 1 | 1728 of 1728 | 0 of 1 | 0 of 2 | yes |
| 2 | replay-t-2026-12-17-s2 | 5 | 1 of 1 | 1920 of 1920 | 0 of 1 | 0 of 2 | yes |

D2. The call the replay had no recording for; the recorded writer reply that the original
report's writer request finds; report.json written; its controls the same as the original
report's; which rule of C its tests are.

| Seed | Replay | Missed | Writer of the original | report.json | = original | C rule |
|---|---|---|---|---|---|---|
| 0 | replay-t-2026-12-17-s0 | writer bd0df4716a6f | b9f9a12930af | no | - | - |
| 2 | replay-t-2026-12-17-s2 | writer 7e14adb020c4 | 5abd17db6151 | no | - | - |

Both replays answer every planner and worker call from the recording and stop at the writer, so neither writes a
report.json and the model check's own comparison of controls is not reached. The writer's request is built from the
report's arms, pairwise comparisons, claims and controls, and its key is a hash of the whole request: any change in
those asks for a reply the recording does not hold. The original report.json of each seed builds the recorded key
(D2, "Writer of the original"), so the recording itself is complete.

To see what the replay would have shown the writer, `control_t.py probe` makes the same run in one process
(`ideasim.cli.main(["run", ...])` with the task's idea and grounding, the seed, the budget and the same `recorded:`
file), keeps what the run hands the writer and each framing and order test's per-persona shifts, and stops where the
run stops. It ran with the shipped code on seeds 0 and 2, and with the code before O22 (e7fb959, the tree of A3) on
seed 0.

D3. The same replays in one process (`control_t.py probe`), keeping what the run hands the writer: exit; the call it
had no recording for; whether the writer request built from what it kept has that key; its scored answers equal to
the original run's answers.jsonl (6 decimals) and their difference, median / largest; how many fields of arms,
pairwise, claims and controls differ from the original report.json; how many of its 6 framing and order
verdicts equal C's t / old; and the largest difference of a bound from C's t / old.

| Seed | Code | Exit | Stopped at | Same key | Answers equal | Difference | Fields | Verdicts t / old | Bounds t / old |
|---|---|---|---|---|---|---|---|---|---|
| 0 | shipped | 5 | writer bd0df4716a6f | yes | 0 of 1728 | 0.00047 / 0.004 | 3, 2, 0, 22 | 6 / 6 | 0.0001 / 0.0168 |
| 2 | shipped | 5 | writer 7e14adb020c4 | yes | 0 of 1920 | 0.00046 / 0.0043 | 3, 2, 0, 18 | 6 / 6 | 0.0001 / 0.0094 |
| 0 | before O22 | 5 | writer cc8ded0b2baf | yes | 0 of 1728 | 0.00047 / 0.004 | 3, 2, 0, 17 | 6 / 6 | 0.0165 / 0.0002 |

Fields that differ from the original report.json, by path:

- seed 0, shipped, arms: [].ci[], [].distribution[], [].mean
- seed 0, shipped, pairwise: [].ci[], [].diff
- seed 0, shipped, controls: framing_flip.detail, framing_flip.offers.ref:probe/probe-1.competitor.hi,
  framing_flip.offers.ref:probe/probe-1.competitor.lo, framing_flip.offers.ref:probe/probe-1.competitor.shift,
  framing_flip.offers.ref:probe/probe-1.own.hi, framing_flip.offers.ref:probe/probe-1.own.lo,
  framing_flip.offers.ref:probe/probe-1.own.shift, framing_flip.offers.self-serve.competitor.hi,
  framing_flip.offers.self-serve.competitor.lo, framing_flip.offers.self-serve.own.hi,
  framing_flip.offers.self-serve.own.lo, framing_flip.offers.self-serve.own.shift,
  framing_flip.offers.self-serve.rerun_noise, known_bad_reference.bad_median, order_wording.detail,
  order_wording.offers.ref:probe/probe-1.hi, order_wording.offers.ref:probe/probe-1.lo,
  order_wording.offers.ref:probe/probe-1.rerun_noise, order_wording.offers.ref:probe/probe-1.shift,
  order_wording.offers.self-serve.hi, order_wording.offers.self-serve.lo, order_wording.offers.self-serve.rerun_noise
- seed 2, shipped, arms: [].ci[], [].distribution[], [].mean
- seed 2, shipped, pairwise: [].ci[], [].diff
- seed 2, shipped, controls: framing_flip.detail, framing_flip.offers.ref:probe/probe-1.competitor.hi,
  framing_flip.offers.ref:probe/probe-1.competitor.lo, framing_flip.offers.ref:probe/probe-1.own.hi,
  framing_flip.offers.ref:probe/probe-1.own.lo, framing_flip.offers.ref:probe/probe-1.rerun_noise,
  framing_flip.offers.self-serve.competitor.hi, framing_flip.offers.self-serve.competitor.lo,
  framing_flip.offers.self-serve.own.hi, framing_flip.offers.self-serve.own.lo,
  framing_flip.offers.self-serve.rerun_noise, known_bad_reference.bad_median, order_wording.detail,
  order_wording.offers.ref:probe/probe-1.hi, order_wording.offers.ref:probe/probe-1.lo,
  order_wording.offers.ref:probe/probe-1.shift, order_wording.offers.self-serve.hi, order_wording.offers.self-serve.lo
- seed 0, before O22, arms: [].ci[], [].distribution[], [].mean
- seed 0, before O22, pairwise: [].ci[], [].diff
- seed 0, before O22, controls: framing_flip.offers.ref:probe/probe-1.competitor.hi,
  framing_flip.offers.ref:probe/probe-1.competitor.lo, framing_flip.offers.ref:probe/probe-1.competitor.shift,
  framing_flip.offers.ref:probe/probe-1.own.hi, framing_flip.offers.ref:probe/probe-1.own.lo,
  framing_flip.offers.ref:probe/probe-1.own.shift, framing_flip.offers.self-serve.competitor.lo,
  framing_flip.offers.self-serve.own.lo, framing_flip.offers.self-serve.own.shift,
  framing_flip.offers.self-serve.rerun_noise, known_bad_reference.bad_median, order_wording.offers.ref:probe/probe-1.hi,
  order_wording.offers.ref:probe/probe-1.rerun_noise, order_wording.offers.ref:probe/probe-1.shift,
  order_wording.offers.self-serve.hi, order_wording.offers.self-serve.lo, order_wording.offers.self-serve.rerun_noise

Seed 0, shipped against before O22: scored answers identical (1728), framing and order shifts identical (6 tests);
what the writer would be shown differs in: framing_flip, order_wording.

- Each probe stops at the writer, and the data it kept build the key it stopped at; for the shipped code that is the
  key the strict replay missed (D2). So the probes see what the strict replays sent.
- No scored answer equals the original run's to 6 decimals; the median difference is about 0.0005 and the largest
  0.004. That moves each arm's mean, interval and distribution and each pairwise difference, so the writer's request
  differs before the controls are even considered.
- The code before O22 gives the same scored answers and the same shifts as the shipped code, and misses the writer
  too, at another key: its controls carry the bootstrap bounds and the old detail text. So the replay stops at the
  writer because the scorer here does not reproduce the recorded run's scores, with or without O22.
- The replays' framing and order tests match C. In each probe all 6 verdicts equal C's t and C's old verdicts. The
  shipped probes' bounds are within 0.0001 of C's t bounds (C's come from the original answers, the probes' from
  their own scores), and the old probe's within 0.0002 of C's old bounds.
- Why the scores differ is not established. Not the scorer's thread count (its embeddings were bit-identical with 1,
  2 and 4 torch threads), not redactions (neither recording has any), not the libraries (torch 2.15.0, transformers
  5.27.0 and tokenizers 0.23.3 were installed on 2026-12-08, before the recorded runs of 2026-12-16). A's cache
  effect (which texts share a batch) is a candidate, not tested here: on the mock it moves shifts by up to 0.0011.

### What the mock cannot show

- The real model's shifts. In the mock 81.6% of per-persona shifts are 0 and the rest come in 8 step sizes (O22);
  how often t false-alarms on a real model's shifts is not measured here.
- Whether a real framed (or reordered) ask and an identical re-run are exchangeable, which is the null both rules
  test. On the real seeds the same own-framing shift on self-serve recurs (-0.08, -0.11, -0.16).
- Real bias sizes. The mock's 0.1 and 0.2 biases move the mid-scale idea's scores by about 0.23-0.29 and 0.43-0.53
  (O23); how far a real bias moves a real run's scores is unknown.
- Rates over seeds beyond this one persona pool (B's caveat), and any rate from three real seeds.

### Commands

From the worktree root, with `S` a directory outside git that holds the O22 raw files, `O` the tree of e7fb959
unpacked there (`git archive e7fb959 src scripts fixtures tests/data pyproject.toml`, with `models` linked and
`scripts/control_t.py` copied in, whose collect and probe are as here), and `R` the main checkout's
`runs/model-check` (gitignored), where the real seeds and their recordings are:

```
P="env OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python"
Q=runs/model-check  # the worktree's, gitignored
$P scripts/control_t.py collect --out $S/t_honest_2000.jsonl.gz
$P scripts/control_t.py equiv $S/t_honest_2000.jsonl.gz $S/o22_honest.jsonl.gz --out notes/control_rules_t.json
OMP_NUM_THREADS=2 $P scripts/control_t.py collect --fresh-cache --seeds 10 --procs 2 --out $S/fresh_new.jsonl.gz
(cd $O && OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 PYTHONPATH=$O/src:$O/scripts $OLDPWD/.venv/bin/python \
  scripts/control_t.py collect --fresh-cache --seeds 10 --procs 2 --out $S/fresh_old.jsonl.gz)
$P scripts/control_t.py equiv $S/fresh_new.jsonl.gz $S/fresh_old.jsonl.gz --part A_fresh \
  --out notes/control_rules_t.json
$P scripts/control_t.py compare $S/o22_honest.jsonl.gz $S/o22_honest_b56.jsonl.gz $S/o22_biased.jsonl.gz \
  --check notes/control_rules_o22.json --procs 1 --out notes/control_rules_t.json
$P scripts/control_t.py real $R/solo-real-2026-12-16-s0/seed-0 $R/solo-real-2026-12-15b/seed-1 \
  $R/solo-real-2026-12-16-s2/seed-2 --old notes/control_rules_margins_real.json --out notes/control_rules_t.json
for s in 0 2; do
  $P scripts/model_check.py run $Q/replay-t-2026-12-17-s$s --seeds $s \
    --backend recorded:$R/solo-real-2026-12-16-s$s.rec.jsonl --budget-usd 4.5
  $P scripts/control_t.py probe $Q/probe-t-2026-12-17-s$s --seed $s \
    --recording $R/solo-real-2026-12-16-s$s.rec.jsonl --budget-usd 4.5
done
(cd $O && OPENBLAS_NUM_THREADS=1 PYTHONPATH=$O/src:$O/scripts $OLDPWD/.venv/bin/python scripts/control_t.py probe \
  $O/runs/model-check/probe-o21code-2026-12-17-s0 --seed 0 --recording $R/solo-real-2026-12-16-s0.rec.jsonl \
  --budget-usd 4.5)
$P scripts/control_t.py replay \
  $Q/replay-t-2026-12-17-s0/seed-0=$R/solo-real-2026-12-16-s0.rec.jsonl=$R/solo-real-2026-12-16-s0/seed-0 \
  $Q/replay-t-2026-12-17-s2/seed-2=$R/solo-real-2026-12-16-s2.rec.jsonl=$R/solo-real-2026-12-16-s2/seed-2 \
  --probe "$Q/probe-t-2026-12-17-s0=$R/solo-real-2026-12-16-s0.rec.jsonl=$R/solo-real-2026-12-16-s0/seed-0=shipped" \
  "$Q/probe-t-2026-12-17-s2=$R/solo-real-2026-12-16-s2.rec.jsonl=$R/solo-real-2026-12-16-s2/seed-2=shipped" \
  "$O/runs/model-check/probe-o21code-2026-12-17-s0=$R/solo-real-2026-12-16-s0.rec.jsonl=$R/solo-real-2026-12-16-s0/\
seed-0=before O22" --out notes/control_rules_t.json
$P scripts/control_t.py render notes/control_rules_t.json
```

Times on this machine (4 cores, shared with other jobs, load 10 to 20): A's collect 6 minutes on 4 processes; the
empty-cache collects 41 (shipped code) and 56 (before O22) minutes on 2 processes; `compare` 3 minutes on 1 process;
each strict replay about 17 minutes; each probe 23 to 46 minutes.

### Not done

- A new measurement of M1 (or M2) on the mock with t intervals.
- Biased runs end to end with the shipped code (A covers honest runs; B judges the recorded biased runs offline).
- A fix for the scorer cache's effect on the last bits, or for `control_o22.py collect`: both are outside this task.
- Real model calls of any kind.

## The line under each failed test (owner decision O23, shipped 2026-12-17)

The owner's answer to O23 ("yes, go with both"): keep t as the gate, and say under each failed framing or order test
whether its shift could change a conclusion of the report. Nothing about pass or fail changed. A test still fails when
its t interval leaves out 0, the control still fails, and the run is still flagged.

What a report now holds:

- report.md, "## Controls": since copy round 3 (2026-12-18) each control with a failed framing or order test keeps
  its row as controls.py writes it, the failed results first ("- order_wording: FAIL. Failed: ... Passed: ...", so
  the probe is still `ref:probe/probe-1` there: tests/test_controls.py, which existed at 22ffaf6, pins that row), and
  carries one answer in a sub-item under it (`impact.answers`). The answer opens with what the shift could change, in
  bold: "**Could end a clear lead and change a verdict.**" (the kinds at risk, in this order: flip the ranking, end a
  clear lead or make a gap clear, change a verdict, counted when more than one: "end 3 clear leads"), or "**Too small
  to change a result.**" once for a no. Then the worst case and whose test it was: "Worst-case shift 0.29 points
  (self-serve, own framing)"; for the probe, "(measured on reference offer probe-1, and assumed to apply to your
  offers)". Then, for the control's largest worst case, the ranking (on every answer of a report with two offers or
  more), every result that worst case reaches, and its nearest change, ranking then clear gap then verdict, each with
  the size of the move that changes it and how far the worst case falls short of it or goes past it. Real seed 2:
  "The ranking holds: self-serve and done-for-you swap only if they move 0.34 points in opposite directions (0.05 to
  spare). self-serve's clear lead over done-for-you becomes no clear difference if they move 0.27 points in opposite
  directions (exceeded by 0.02). done-for-you's LEAN YES turns NO if its score falls 0.13 points (exceeded by 0.16)."
  A limit of 0.00 reads "No clear difference between self-serve and done-for-you, but it is on the edge of clear: a
  shift of any size could tip it to clear if they move in opposite directions" (a clear gap: "... is on the edge of
  clear: a shift of any size could tip it to no clear difference ..."; the ranking: "The ranking is on the edge: a
  shift of any size could swap a and b ..."; a verdict: "b's NO is on the edge: a shift of any size could turn it LEAN
  YES ..."). Another failed test of the same control speaks only for results at risk that no part before it names
  (three offers or more), at its own sizes. A result an earlier control's answer states at the same size and move is
  given by name and margin only; seed 2's order answer: "Worst-case shift 0.40 points (self-serve). Against the sizes
  given for the framing shift: the ranking of self-serve and done-for-you (exceeded by 0.06), self-serve's clear lead
  over done-for-you (exceeded by 0.13), done-for-you's LEAN YES (exceeded by 0.27)." At another size or move it is
  stated again in full. `web.render_markdown` renders the sub-item as a nested list (copy round 1).
- report.md, "Flags:": each "control failed: X" flag of a control with an answer is the answer in a few words, no
  numbers, then the flag: "Could end a clear lead and change a verdict (control failed: framing_flip)", "Too small to
  change a result (control failed: framing_flip)". The failed controls' flags are ranked by what is at risk
  (`impact.risk_rank`: could flip the ranking, could change another result, a failed control with no answer, too
  small) in the slots finalise gave them; other flags keep their places. report.json's flags are unchanged.
- report.md, "## Summary": opens with "**Failed checks:**", one sentence per failed control in the flags' order,
  built from `control_impact` (`impact.summary`), never by the writer. It names each result once, then points back:
  "The order and wording shift could swap self-serve and done-for-you, end self-serve's clear lead over done-for-you
  and turn done-for-you's LEAN YES to NO (worst case 0.40 points). The framing shift could end that lead and turn
  that verdict (worst case 0.29 points)." A no: "The framing shift is too small to change a result (worst case 0.22
  points, 0.02 short of the 0.24 points that would turn that verdict)." A failed control with no answer reads "The
  degraded variant check failed." The writer's own summary follows unchanged, and can still contradict the flags.
- Copy round 2 (2026-12-18, before round 3's audit) put the answer on the row, right after "<control>: FAIL.",
  as "**Yes, could change a result:**" or "**No, too small to change a result:**", before the results; named only
  the nearest change and the ranking (so seed 2's framing answer left out the clear lead its worst case reaches);
  stated a result another control had stated again in full; and led each flag with the nearest result and its
  numbers ("Verdict could change: framing worst-case shift 0.29 points, past the 0.13-point move that turns
  done-for-you's LEAN YES to NO; ranking holds (control failed: framing_flip)"; a no, "Results hold: ..."), in
  finalise's order; the summary used the flag's numbers. A 0.00 clear gap read "The difference between a and b is
  on the edge of clear: a shift of any size could tip it ...", without saying which way.
- Copy round 1 (2026-12-18, before round 2's audit) had nested one line per failed test under its control, the
  answer first and the worst case last ("Worst-case shift 0.29 points (self-serve, own framing)"), named the probe
  "probe offer", said a clause the line above held "as above" and a repeated line "the same as above", and put
  "(yes, could change a result)" or "(no, too small to change a result)" after each flag. `web.render_markdown`
  renders one level of nested list since round 1 (`tests/test_web_nested_list.py`); round 2 dropped the nesting and
  round 3 brought it back for the answer.
- Before copy round 1 (owner's audit, 2026-12-18), the line was a sibling bullet (the page flattened nested ones)
  that opened with the control, the test and its target and the question "could this shift change a conclusion?",
  gave the shift and "the far end of its 98.75% interval", said why another offer counted ("The line counts
  done-for-you because ...") or that the probe "stands in for every offer", named the probe `ref:probe/probe-1`, and
  ended a "no" with "The control still fails."; a closing sentence under the controls defined a conclusion. All of
  that went: `web.render_markdown` now renders one level of nested list.
- report.json: the same answers as `control_impact`, one entry per failed test, outside `controls`. Its `nearest` is a
  record (`change` is order, clear or verdict, with the offers and the numbers as the line prints them).

The rule is `src/ideasim/impact.py`. A limit is the smallest shift of an offer's score at which one statement of the
report changes:

- Ranks: two offers swap at half their gap. Every gap sets this, clear or not: the report ranks offers by mean either
  way ("Ranked offers", claim C1).
- Clarity: opposite shifts move a gap's 95% interval by twice their size, so at half the distance from the nearer end
  of the interval to 0 a clear gap stops being clear ("a scores higher than b") and a gap that is not clear becomes
  clear ("No clear difference between a and b"). Every gap sets this too. Which way it goes is read from the report's
  `clear`, never from the rounded bounds.
- Verdict: an offer's distance from the known-good median (LEAN YES or NO) and from the known-bad median.
- The other offer's own statements (repair round 1): the halving assumes the other offer of a pair moves as far as the
  tested one, the other way, so what the report states about it changes too. A tested offer is also held to the other
  offer's verdict, at its distance from each median, and to that offer's gaps to offers that did not move, at their
  full size (one offer moving alone moves a gap by its size).

So a pair sets min(|diff|, |lo|, |hi|) / 2. The reference probe stands in for every offer and takes the nearest limit
of any offer. With two offers, as on every run so far, a tested offer is now held to every limit of the run, as the
probe is. The answer is yes when the far bound reaches the nearest limit. The ranking clause reads the tested
offer's nearest ranking limit (any offer's, for the probe) from the report beside the entry (`impact.ranking`; it is
not stored in `control_impact`): "could change" when the far bound reaches it, "holds" when it does not.

The words of the move (repair round 2, 2026-12-17). A limit is a size, not a direction: the sign of a test's shift does
not say which way a report's score is off, and every limit above is the same either way. So the line names the move
that reaches a limit without tying it to that sign: a verdict changes "if its score moves that far toward the
known-good median", a pair of the tested offer "if their scores move that far in opposite directions", and a gap
between two other offers "if b's score alone moves that far". A line that names another offer's change says why that
offer counts: "The line counts done-for-you because an offer compared with self-serve can carry a shift as large, in
either direction." Repair round 1 had worded the other offer's move "the other way", which reads as against the
printed shift. On the real seeds that is up for done-for-you, away from its median, and changes nothing: done-for-you's
verdict turns only when it moves down, the same way as self-serve's measured shift (the verifier's finding,
`notes/evidence/2026-12-17-o23-line-repair-2.txt`). The answers and the limits did not change.
`tests/test_impact_moves.py` reads the move from each line's words, applies it just past the size the line prints and
redoes report.build: the statement the line names must change, in every direction the words fix and in one of the
directions they leave open.
`control_impact.py real` applies the same move on the saved answers and exits 1 if the line does not state it.

Copy round 1 (2026-12-18) kept these moves and changed their words. A verdict's move now names the label and the
direction that turns it, from the side of the median the report puts the offer on: "done-for-you's LEAN YES turns NO
if its score falls 0.13 points" (from below: "rises"; for the known-bad median, "drops below" or "is no longer
below"). A pair: "if they move 0.30 points in opposite directions"; a gap between two other offers: "if c alone moves
0.05 points". The sentence on why another offer counts is gone: the line names that offer and its move.
`tests/test_impact_moves.py` reads these words, the ranking clause's and "as above" (from the line above), and
`control_impact.py real` checks the ranking's move and its "holds" or "could change" on the saved answers too.

Copy round 2 (2026-12-18) kept the moves and the decisions (`control_impact` is the same as ef8ccbb's, to the last
number, on all 70 jobs of its differential) and moved the words: one answer per control, the ranking first, a margin
beside every size, the flag and the summary's opening leading with the answer. `tests/test_impact_moves.py` reads
these words, applies each move just past its size, and checks each margin against the worst case;
`control_impact.py real` checks the same on the saved answers.

Copy round 3 (2026-12-18) kept the moves and the decisions (`control_impact` is the same as ef8ccbb's, to the last
number, on all 70 jobs of its differential, and report.json the same as 0752150's apart from it) and changed what
each answer names and where it sits: the answer first, as a sub-item under the row; every result the worst case
reaches; a later test only for new results at risk; a result another control stated at the same size and move by
its margin only; short flags ranked by risk; a summary that names each result once. `tests/test_impact_moves.py`
reads these words, redoes report.build just past each size, checks each margin, that each part names every result
it must, that a later part names only new results at risk, and that no sentence of a page is said twice.
`control_impact.py real` checks the same on the saved answers, a short form's margin against the move the earlier
answer states. One thing the moves test reads differently: report.build seeds each pair's bootstrap by the offers'
rank positions, so with three offers or more a move that reorders them draws some pairs' 95% intervals afresh, and
the clear limit (from the unmoved draws) can be off by a hundredth or two. The decision layer is frozen, so the test
reads such a clear clause on the pair's own draws (`_held`, which must reproduce report.build on the unmoved
scores); 7 clauses of its random reports are read that way. With two offers, as on every real seed, the draws do not
change.

Never a false "no" is tested two ways. `tests/test_impact.py` checks 31,104 combinations of gap, interval, pair order,
medians, far bound and target, 720 of three offers, and random reports of up to three offers, against a brute-force
reading that moves the tested offer (any offer, for the probe) up or down, alone or with one other offer moving as far
the other way, and asks whether any statement of the report changed, about whichever offer: the ranks, a gap that is
not clear staying so, a clear gap staying clear, and each verdict. It shares no arithmetic with `impact.limits`. Until
repair round 1 it asked only about statements on the tested offer, which is how the other offer's verdict got past
it. A second test checks
each pair's limit against `stats.paired_diff`, report.build's own comparison, on 40 random pairs. On the real seeds,
`control_impact.py real` redoes that comparison and the verdicts on the saved answers (below).

Why opposite shifts are the worst case under "never a false no". A framing or order test measures the bias on one
offer: its scores under the framing or the reversed order against an identical re-run. A statement about a pair
depends on how the two offers move against each other. If the tested offer moves by s and the other by t, the gap and
its interval move by s - t. The one-sided reading (t = 0) would answer "no" up to the full distance, but the same
framing or order can move the other offer too, either way, and then that "no" would be false. With the other offer's
shift no larger than the tested one's (|t| <= |s|), the largest move is 2|s|, at t = -s. So half the distance is the
smallest shift that could change the statement, whatever t is, and a "no" below it is never false. The same move
changes what the report states about the other offer: its verdict at its own distance from a median, and its gaps to
offers that did not move at their full size, so the tested offer is held to those too. Repair round 1 (2026-12-17)
added them after the verifier found a "no" on seed 1's numbers, with the far bound set to 0.255, that done-for-you's
verdict contradicts (`notes/evidence/2026-12-17-o23-line-repair-1.txt`). The bound rests on |t| <= |s| for one other
offer at a time: a run tests the top offer and the probe, and the probe stands in for offers that are not tested. Not
covered (open item C28): an untested offer with a larger opposite shift, and, with three or more offers, two untested
offers moving opposite ways at once (their gap would move by twice the shift; the line counts it at its full size).

The answer is decided on the numbers the line prints, the far bound and the limit at 2 decimals. Rounding keeps
order, so this can turn a near miss into "yes" but never a reach into "no", and the line never prints "no" beside two
equal numbers. The ranking clause is decided the same way: "could change" when the far bound at 2 decimals reaches
the ranking limit at 2 decimals.

The three real seeds (`notes/evidence/2026-12-17-o23-line-real-seeds.txt`; the t tests are controls_offline's on the
saved answers, so seed 1, saved under the SPEC rules, is read as the shipped controls would judge it):

| Seed | Failed test | Far bound | Nearest limit, and what changes there | Line | O23 as measured |
|---|---|---|---|---|---|
| 0 | none | - | - | no line | - |
| 1 | own framing, self-serve | -0.2153 | 0.2406, done-for-you's verdict (it moving down) | no | 0.3305, no |
| 1 | order, probe | +0.4078 | 0.2406, done-for-you's verdict | yes | 0.2406, yes |
| 2 | own framing, self-serve | -0.2911 | 0.1347, done-for-you's verdict (it moving down) | yes | 0.3444, no |
| 2 | order, self-serve | -0.4016 | 0.1347, done-for-you's verdict (it moving down) | yes | 0.3444, yes |

Before repair round 1 the nearest limits of seed 1's own framing and seed 2's two lines were 0.2675 and 0.2727, where
the self-serve lead stops being clear; the answers are the same. Seed 1's "no" now has a margin of 0.0253 (0.2406
against a far bound of 0.2153).

Seed 2's own-framing answer is the one that departs from O23's table, and on purpose. O23 held self-serve to its own
clear gap at half its size, 0.3444, where the ranks swap. Two things the report states change sooner. Done-for-you,
moved 0.2911 down, falls from 2.5018 to 2.2107, under the known-good median 2.3671: its verdict turns NO. And redone on the saved answers with report.build's paired comparison (same seed), self-serve down and
done-for-you up by 0.2911 each gives a lead of 0.1066 with a 95% CI of -0.0368 to +0.2468: self-serve still first, but
finding C2 would read "No clear difference". The line names the nearer, the verdict at 0.13. The same check agrees
with every other line: at seed 1's -0.2153 nothing the report states changes, done-for-you's verdict included; at the
probe's +0.4078 done-for-you's verdict turns to NO (and the ranks swap); at seed 2's order -0.4016 the verdict turns
and the ranks swap.

On the mock the line never said no (`notes/evidence/2026-12-17-o23-line-no-share.txt`, from `scripts/control_impact.py
sweep`): 0 of 358 failed tests, over 270 runs at 15, 45 and 81 personas, honest and with framing or order biases of
0.05 to 0.3, 10 seeds a cell; re-run after repair round 1, the same table. The reason is arithmetic. A failed test's
interval leaves out 0, so its far bound is at least the interval's width, and "no" needs that width to be under the
nearest limit. On this mock idea the nearest limit is where the lead stops being clear, about 0.22 at 45 and 81
personas, and the median failed interval there is 0.25 to 0.41 wide (0.67 to 0.81 at 15 personas, against limits of
0.10 to 0.19). The real seeds' failed intervals were 0.20 to 0.32 wide against limits of 0.13 to 0.24 (done-for-you's
verdict on both seeds), so one of their four lines says no. Whether "no" turns up at real scale depends on how wide
real failed intervals are against real gaps; three seeds cannot say (C29).

Who is sent what:

- The writer: what it was sent before, byte for byte. `control_impact` sits outside `controls`, which the writer is
  sent. The summary may only use numbers that are in a claim, and these are in none.
- Both judges: the answers, the flags' answers and the summary's opening, because they read report.md. On the mock
  (copy round 3's differential, 41 mock jobs with answers at seeds 3700 to 3702, each failing one control) that is
  288 to 348 more input tokens across the two judges than before the line (0752150); against the first wording
  (ef8ccbb), 6 fewer to 28 more for one failed test and 159 to 246 fewer for a control with two. A run with no failed
  framing or order test sends them what it did before, byte for byte.
- Replays (C24): a recording made before this change replays as before unless the run has a failed framing or order
  test. Then the writer's request is unchanged and the two judges' requests are new, so a strict replay stops at the
  judge. The saved real seeds were recorded before O22 and already stop at the writer.

One source of truth: `scripts/control_rules_experiment.py` holds no margin arithmetic. It calls `impact.limits` with
`o23=True`, which keeps O23's measured rule (a clear gap at half its size, a gap that is not clear not at all), and
`impact.target_limits`, `far_bound` and `reaches`. Its tests pass unedited.

Not covered by the line (open items C27 to C30 in `notes/open-items.md`): a shift that varies by persona; the one-sided
reading; how often "no" appears at real scale; and the arm-level and segment statements. Found on the way, not fixed:
C26, `judge.trace` blocks a report whose finding has a negative interval bound (on the base too).

Evidence, in `notes/evidence/` (each made on the commit it names):

- `2026-12-17-o23-line-red.txt`: the new tests on 0752150. Two files stop at the import (the code does not exist);
  9 of the 10 end-to-end tests fail, and the one that passes holds the writer's input.
- `2026-12-17-o23-line-differential.txt`: 0752150 against the new code, on 64 mock runs at fresh seeds (honest,
  biased, four with a gap that is not clear) and the three real seeds as saved and with t tests: 70 jobs, 0 differ in
  controls, flags, status, judge result, code checks, writer prompt or report.json, and report.md and the judges'
  prompts differ only by the lines and the closing sentence. The command exits 1 on any difference.
- `2026-12-17-o23-line-real-seeds.txt`: the lines of the three real seeds, O23's answer beside each, and the check on
  the saved answers. The command exits 1 if any of them disagrees.
- `2026-12-17-o23-line-mock.txt`: two mock runs that fail a control, one of them with a gap that is not clear: the
  ranked offers, the findings, the Controls section and `control_impact`.
- `2026-12-17-o23-line-mutants.txt`: 39 mutants (spec 8's five, candidate 1's 16, five for the grafts, six for
  repair round 1 and seven for repair round 2), each killed by the new tests, with the script that makes them.
- `2026-12-17-o23-line-repair-1.txt`: repair round 1, the other offer's verdict: the finding, the tests red on
  551d209, the verifier's reproduction rerun, and the tests this branch had added that changed.
- `2026-12-17-o23-line-repair-2.txt`: repair round 2, the words of the move: the finding, the tests red on f6b61a2,
  the check on saved answers failing repair round 1's words and passing the new ones, and the tests that changed.
- `2026-12-18-o23-line-repair-3.txt`: repair round 3, three comments that restated code deleted: the proof that the
  change removes comments only (each edited file parses to the same AST, every mutant anchor still matches once),
  and why the sweep stays.
- `2026-12-17-o23-line-no-share.txt`: the sweep above.
- `2026-12-17-c26-repro.txt`: C26 on 0752150.
- `2026-12-17-o23-line-gate.txt`: the full gate.
- `2026-12-18-o23-line-copy.txt`: copy round 1, the owner's audit and what changed: before and after on the real seeds
  and two mock runs, the first wrapped line of each answer and flag at 390 px, and 16 mutants of the new text code,
  each killed.
- `2026-12-18-o23-line-copy-r2.txt`: copy round 2, the audit's six findings and what changed for each: before and
  after on the real seeds and two mock runs, the first wrapped line of each flag, summary opening and answered row at
  390 and 1280 px, and 25 mutants of the new text code, each killed. With it: `-r2-red.txt` (220 of the tests fail
  on 5f90d49's code), `-r2-differential.txt` (against ef8ccbb and 0752150), `-r2-real-seeds.txt` and `-r2-gate.txt`.
- `2026-12-18-o23-line-copy-r3.txt`: copy round 3, the verifier's and the audit's findings and what changed for
  each: before and after on the real seeds and two mock runs, the first wrapped line of each flag, summary opening
  and answer at 390 and 1280 px, the tests added and replaced, 9 mutants of the new text code, each killed, and what
  is open. With it: `-r3-red.txt` (229 of 331 tests fail on 476bb43's code, 3 more on cab20ee's),
  `-r3-differential.txt` (against ef8ccbb and 0752150), `-r3-real-seeds.txt` and `-r3-gate.txt`.
- `2026-12-18-o23-line-copy-red.txt`: the new and changed tests on cb43558 (ef8ccbb's code): 187 fail, 20 error.
- `2026-12-18-o23-line-copy-differential.txt`: 170a0fa against ef8ccbb and against 0752150, 70 jobs each:
  `control_impact` identical to the last number, the gate, writer prompt and judge results the same, 0 differ.
- `2026-12-18-o23-line-copy-real-seeds.txt`: `control_impact.py real` on the three real seeds in the new words, with
  the check on each move and the ranking.
- `2026-12-18-o23-line-copy-gate.txt`: the full gate.
