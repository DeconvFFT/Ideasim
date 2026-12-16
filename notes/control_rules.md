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

O22 says the shipped paired tests (O21) false-alarm 7-10% of honest runs at 15 personas, 7-12% at 45 and 2% at 81,
that every excess false alarm comes from the reference probe, and that a percentile bootstrap interval is a little
narrow on few personas. This section measures the shipped rule again on 600 seeds per cell and tests why it fails
honest runs more often than 5%. Nothing under `src/` changed.

### What the measurements say

- On 600 honest seeds per cell, framing_flip failed 5.0-9.8% of runs and order_wording 4.0-9.8%. Each should fail
  at most 5%. The worst cells are framing at 81 personas (9.3-9.7% for all three ideas) and the mid-scale idea at
  15 personas (9.8% for both controls). Order at 81 personas is at nominal (4.0-5.0%).
- "2% at 81 personas" came from seeds 2000-2059, a low draw. The other 540 seeds fail framing at 10%; 1 in 60 or
  fewer at that rate has a chance of about 1%. The three 200-seed blocks agree at 81 personas.
- "Every excess false alarm from the probe" holds only at 15 personas on the two fixture ideas (144 of 145 failing
  tests). At 45 and 81 personas the top offer has 31-49% of the failing tests, and on the mid-scale idea 41-55% at
  every size.
- The null holds for each persona in the mock, but not over seeds. The mock reuses a fixed pool of personas with
  fixed draws, so a test's mean shift over seeds is the pool's mean: -0.036 to +0.050, not 0.
- Main cause (measured): the shipped percentile bootstrap interval is too narrow for these samples. On the mock's own
  shift sizes with random signs (the exact null) it fails about as often as it does on the honest runs: 449
  expected against 442 observed failing tests, where nominal is 360. It is narrow on plain normal data too (2.7x
  nominal per framing test at 15 personas). And the mock's shifts are sparse and discrete: when 5 to 7 personas
  move and all move the same way, the interval leaves out 0 in 105 of 109 cases, where an exact test gives p of
  1.6% to 6.3%.
- Second cause (measured, size inferred): the pool means. An exact sign-flip test on the same shifts fails 6.2% of
  mid-scale runs at 81 personas, and the probe's framing tests 2.2% at 81 personas against 1.25%.
- Dependence between tests is not a cause. Bonferroni holds under any dependence, and failing tests rarely share
  a run: 58 failed runs for 68 failing tests in the cell where they overlap most.
- A t interval on the same runs false-alarms 1.8-6.2% (framing) and 2.0-4.2% (order). It catches a 0.2 bias as
  often as the shipped rule at 45 and 81 personas (1.00 for both) and less often at 15 (framing 0.82-0.96 against
  0.92-0.995). BCa is worse than the shipped interval. The exact sign-flip test is too weak at 15 personas. A
  minimum persona count would fix order (4.0-5.0% at 81 personas) but not framing (9.3-9.7% at 81, no lower than
  at 15).

### How it was measured

- `scripts/control_o22.py` runs each mock job once through `control_power.run_report`, with the shipped controls. A
  wrapper around `controls.shift_test` keeps each test's per-persona shifts, so other rules are judged offline on
  the same runs. Sampling noise 0.15, neural scorer, 2,000 bootstrap draws, as shipped.
- Honest: the two fixture ideas and `scripts/mock_ideas/mid-scale-bookkeeper.md`, at 15, 45 and 81 personas, seeds
  2000-2199, 3000-3199 and 4000-4199: 5,400 runs. The old block 2000-2059 is inside the first. Biased, same seeds:
  sycophancy 0.1 and 0.2, order bias 0.1 and 0.2: 21,600 runs. About 40 minutes on 3 or 4 processes, then 5
  minutes of analysis.
- It is the shipped rule: the recomputed verdict equals the run's report in all 162,000 tests. Seeds 3000-3199 give
  exactly the counts saved in `notes/control_rules_margins.json` (18 of 18 cells). Seeds 2000-2059 give the counts
  of the O21 table above.
- The probe's tests are the same in all three ideas: same personas, same shift signs, same verdict in all 1,800
  seed and size pairs (scores differ by less than 0.001 between processes). So per idea, the probe's failures are
  one measurement counted three times.
- Wilson intervals treat runs as independent. Two runs share about 1 in 40 personas (below), so the true intervals
  are somewhat wider (inferred, not measured).
- Raw numbers: `notes/control_rules_o22.json`. The per-run shifts (27,000 runs) were kept outside git.

### Rates per seed block

Nominal: framing has 4 tests at 1.25%, order 2 tests at 2.5%. Each control should fail at most 5% of honest runs
(Bonferroni), or 4.91% (framing) and 4.94% (order) if its tests were independent. Cells: failed k/n, 95% Wilson
interval in %.

framing_flip:

| Idea | Personas | 2000-2199 | 3000-3199 | 4000-4199 | 2000-2059 | Pooled |
|---|---|---|---|---|---|---|
| pocket | 15 | 12/200 (3.5-10.2) | 5/200 (1.1-5.7) | 16/200 (5.0-12.6) | 5/60 (3.6-18.1) | 33/600 (3.9-7.6) |
| pocket | 45 | 11/200 (3.1-9.6) | 6/200 (1.4-6.4) | 13/200 (3.8-10.8) | 4/60 (2.6-15.9) | 30/600 (3.5-7.0) |
| pocket | 81 | 19/200 (6.2-14.4) | 21/200 (7.0-15.5) | 18/200 (5.8-13.8) | 1/60 (0.3-8.9) | 58/600 (7.5-12.3) |
| wifi | 15 | 12/200 (3.5-10.2) | 5/200 (1.1-5.7) | 17/200 (5.4-13.2) | 5/60 (3.6-18.1) | 34/600 (4.1-7.8) |
| wifi | 45 | 15/200 (4.6-12.0) | 7/200 (1.7-7.0) | 17/200 (5.4-13.2) | 4/60 (2.6-15.9) | 39/600 (4.8-8.8) |
| wifi | 81 | 18/200 (5.8-13.8) | 16/200 (5.0-12.6) | 22/200 (7.4-16.1) | 1/60 (0.3-8.9) | 56/600 (7.3-11.9) |
| mid-scale | 15 | 20/200 (6.6-14.9) | 10/200 (2.7-9.0) | 29/200 (10.3-20.1) | 8/60 (6.9-24.2) | 59/600 (7.7-12.5) |
| mid-scale | 45 | 18/200 (5.8-13.8) | 13/200 (3.8-10.8) | 13/200 (3.8-10.8) | 6/60 (4.7-20.2) | 44/600 (5.5-9.7) |
| mid-scale | 81 | 19/200 (6.2-14.4) | 21/200 (7.0-15.5) | 18/200 (5.8-13.8) | 2/60 (0.9-11.4) | 58/600 (7.5-12.3) |

order_wording:

| Idea | Personas | 2000-2199 | 3000-3199 | 4000-4199 | 2000-2059 | Pooled |
|---|---|---|---|---|---|---|
| pocket | 15 | 12/200 (3.5-10.2) | 13/200 (3.8-10.8) | 13/200 (3.8-10.8) | 6/60 (4.7-20.2) | 38/600 (4.7-8.6) |
| pocket | 45 | 16/200 (5.0-12.6) | 6/200 (1.4-6.4) | 7/200 (1.7-7.0) | 5/60 (3.6-18.1) | 29/600 (3.4-6.9) |
| pocket | 81 | 8/200 (2.0-7.7) | 11/200 (3.1-9.6) | 11/200 (3.1-9.6) | 1/60 (0.3-8.9) | 30/600 (3.5-7.0) |
| wifi | 15 | 12/200 (3.5-10.2) | 13/200 (3.8-10.8) | 13/200 (3.8-10.8) | 6/60 (4.7-20.2) | 38/600 (4.7-8.6) |
| wifi | 45 | 18/200 (5.8-13.8) | 9/200 (2.4-8.3) | 10/200 (2.7-9.0) | 7/60 (5.8-22.2) | 37/600 (4.5-8.4) |
| wifi | 81 | 6/200 (1.4-6.4) | 13/200 (3.8-10.8) | 6/200 (1.4-6.4) | 1/60 (0.3-8.9) | 25/600 (2.8-6.1) |
| mid-scale | 15 | 21/200 (7.0-15.5) | 21/200 (7.0-15.5) | 17/200 (5.4-13.2) | 10/60 (9.3-28.0) | 59/600 (7.7-12.5) |
| mid-scale | 45 | 18/200 (5.8-13.8) | 9/200 (2.4-8.3) | 16/200 (5.0-12.6) | 6/60 (4.7-20.2) | 43/600 (5.4-9.5) |
| mid-scale | 81 | 10/200 (2.7-9.0) | 11/200 (3.1-9.6) | 3/200 (0.5-4.3) | 3/60 (1.7-13.7) | 24/600 (2.7-5.9) |

### Do the blocks differ?

Per idea, persona count and control: an exact test (Freeman-Halton) and a chi-square test (2 df) over the three
blocks, then 2000-2059 against the other 540 seeds (exact test).

| Idea | Personas | Control | Fails per block | p exact | p chi-square | 2000-2059 vs rest | p |
|---|---|---|---|---|---|---|---|
| pocket | 15 | framing | 12, 5, 16 | 0.045 | 0.051 | 5/60 vs 28/540 | 0.363 |
| pocket | 15 | order | 12, 13, 13 | 1.000 | 0.972 | 6/60 vs 32/540 | 0.256 |
| pocket | 45 | framing | 11, 6, 13 | 0.245 | 0.255 | 4/60 vs 26/540 | 0.528 |
| pocket | 45 | order | 16, 6, 7 | 0.055 | 0.037 | 5/60 vs 24/540 | 0.197 |
| pocket | 81 | framing | 19, 21, 18 | 0.911 | 0.875 | 1/60 vs 57/540 | 0.021 |
| pocket | 81 | order | 8, 11, 11 | 0.754 | 0.729 | 1/60 vs 29/540 | 0.347 |
| wifi | 15 | framing | 12, 5, 17 | 0.029 | 0.033 | 5/60 vs 29/540 | 0.371 |
| wifi | 15 | order | 12, 13, 13 | 1.000 | 0.972 | 6/60 vs 32/540 | 0.256 |
| wifi | 45 | framing | 15, 7, 17 | 0.096 | 0.100 | 4/60 vs 35/540 | 1.000 |
| wifi | 45 | order | 18, 9, 10 | 0.167 | 0.122 | 7/60 vs 30/540 | 0.083 |
| wifi | 81 | framing | 18, 16, 22 | 0.616 | 0.576 | 1/60 vs 55/540 | 0.032 |
| wifi | 81 | order | 6, 13, 6 | 0.189 | 0.129 | 1/60 vs 24/540 | 0.498 |
| mid-scale | 15 | framing | 20, 10, 29 | 0.006 | 0.006 | 8/60 vs 51/540 | 0.358 |
| mid-scale | 15 | order | 21, 21, 17 | 0.758 | 0.740 | 10/60 vs 49/540 | 0.069 |
| mid-scale | 45 | framing | 18, 13, 13 | 0.581 | 0.542 | 6/60 vs 38/540 | 0.430 |
| mid-scale | 45 | order | 18, 9, 16 | 0.177 | 0.187 | 6/60 vs 37/540 | 0.424 |
| mid-scale | 81 | framing | 19, 21, 18 | 0.911 | 0.875 | 2/60 vs 56/540 | 0.104 |
| mid-scale | 81 | order | 10, 11, 3 | 0.070 | 0.084 | 3/60 vs 21/540 | 0.724 |

- At 45 and 81 personas no block differs (p 0.06 to 0.91).
- At 15 personas framing, block 3000-3199 is low for all three ideas (5, 5 and 10 failures; p 0.045, 0.029 and
  0.006). Those failures are all or mostly the probe's, which is the same test in the three ideas, so this is one
  finding, not three. Over the 18 cells, p = 0.006 is not significant after a Bonferroni correction (0.11).
- Summed over each idea's 6 cells, the block chi-squares give p = 0.18 (pocket), 0.052 (wifi) and 0.057
  (mid-scale): at most a hint of more spread between blocks than chance.
- 2000-2059 was luck. At 81 personas it failed framing in 1 of 60 runs (pocket and wifi) where the other 540 seeds
  fail 10%. A count that low has a chance of 1.0% (pocket) and 1.2% (wifi); the exact test gives p = 0.021 and
  0.032, and 0.10 for mid-scale (2 of 60). The three share the probe, so it is one low draw. Its own 200-seed block
  fails 19 (pocket): 18 of them in seeds 2060-2199. Order at 81 personas in 2000-2059 is within chance (p 0.35 to
  0.72).

### Which tests fail

The controls test only the top offer and the probe, so other offers never fail a test. Failing tests in honest runs,
three ideas together (the probe counted once per idea):

| Personas | Failing tests | On the probe | On the top offer | framing-own | framing-competitor | order-wording |
|---|---|---|---|---|---|---|
| 15 | 267 | 216 (81%) | 51 (19%) | 73 | 58 | 136 |
| 45 | 228 | 123 (54%) | 105 (46%) | 60 | 58 | 110 |
| 81 | 273 | 150 (55%) | 123 (45%) | 98 | 96 | 79 |

On the fixture ideas at 15 personas, 144 of 145 failing tests are on the probe; their top offers sit at the ceiling
or floor and barely move. At 45 and 81 personas the top offer has 31-49% of the failing tests there. On the
mid-scale idea the top offer has 41-55% at every size.

Per test, honest runs, 600 seeds: failed k/n (95% Wilson, %). Nominal: 1.25% per framing test,
2.5% per order test.

| Target | Personas | framing-own | framing-competitor | order-wording |
|---|---|---|---|---|
| probe | 15 | 20/600 (2.2-5.1) | 14/600 (1.4-3.9) | 38/600 (4.7-8.6) |
| probe | 45 | 13/600 (1.3-3.7) | 11/600 (1.0-3.2) | 17/600 (1.8-4.5) |
| probe | 81 | 21/600 (2.3-5.3) | 18/600 (1.9-4.7) | 11/600 (1.0-3.2) |
| top, pocket | 15 | 0/600 (0.0-0.6) | 0/600 (0.0-0.6) | 0/600 (0.0-0.6) |
| top, pocket | 45 | 2/600 (0.1-1.2) | 4/600 (0.3-1.7) | 12/600 (1.1-3.5) |
| top, pocket | 81 | 16/600 (1.7-4.3) | 13/600 (1.3-3.7) | 19/600 (2.0-4.9) |
| top, wifi | 15 | 1/600 (0.0-0.9) | 0/600 (0.0-0.6) | 0/600 (0.0-0.6) |
| top, wifi | 45 | 7/600 (0.6-2.4) | 9/600 (0.8-2.8) | 20/600 (2.2-5.1) |
| top, wifi | 81 | 10/600 (0.9-3.0) | 13/600 (1.3-3.7) | 14/600 (1.4-3.9) |
| top, mid-scale | 15 | 12/600 (1.1-3.5) | 16/600 (1.7-4.3) | 22/600 (2.4-5.5) |
| top, mid-scale | 45 | 12/600 (1.1-3.5) | 12/600 (1.1-3.5) | 27/600 (3.1-6.5) |
| top, mid-scale | 81 | 9/600 (0.8-2.8) | 16/600 (1.7-4.3) | 13/600 (1.3-3.7) |

- The probe fails 1.8-3.5% per framing test (nominal 1.25%) and 6.3% per order test at 15 personas (nominal 2.5%).
- The fixture ideas' top offers never fail at 15 personas, and fail 1.7-3.2% per test at 81 personas.
- Per test, over the four targets together, the shipped rule fails 1.25-2.50% (framing) and 2.4-3.2% (order).

### Is the null true in the mock?

For each persona, yes. MockSim gives the first ask, the identical re-run and the framed or perturbed ask independent
draws of the same sampling noise. So each persona's shift is as likely to be +x as -x. Over seeds, no:

| Target | Personas | framing-own | framing-competitor | order-wording |
|---|---|---|---|---|
| probe | 15 | +0.016 (+0.003 to +0.028) | +0.029 (+0.018 to +0.041) | +0.050 (+0.039 to +0.061) |
| probe | 45 | -0.007 (-0.013 to -0.001) | -0.007 (-0.013 to -0.002) | -0.004 (-0.010 to +0.002) |
| probe | 81 | -0.012 (-0.016 to -0.007) | -0.016 (-0.021 to -0.012) | +0.000 (-0.004 to +0.005) |
| top, pocket | 15 | -0.013 (-0.017 to -0.009) | -0.011 (-0.016 to -0.007) | +0.008 (+0.004 to +0.011) |
| top, pocket | 45 | +0.002 (-0.000 to +0.005) | -0.006 (-0.008 to -0.003) | +0.010 (+0.007 to +0.012) |
| top, pocket | 81 | -0.006 (-0.008 to -0.004) | -0.007 (-0.009 to -0.005) | +0.005 (+0.003 to +0.007) |
| top, wifi | 15 | -0.022 (-0.028 to -0.017) | -0.014 (-0.019 to -0.008) | -0.013 (-0.018 to -0.008) |
| top, wifi | 45 | +0.003 (-0.000 to +0.006) | -0.002 (-0.005 to +0.002) | -0.014 (-0.018 to -0.010) |
| top, wifi | 81 | +0.008 (+0.006 to +0.011) | -0.004 (-0.007 to -0.002) | -0.001 (-0.004 to +0.001) |
| top, mid-scale | 15 | +0.011 (-0.001 to +0.023) | -0.036 (-0.049 to -0.024) | +0.008 (-0.004 to +0.020) |
| top, mid-scale | 45 | -0.013 (-0.019 to -0.007) | -0.024 (-0.030 to -0.017) | +0.014 (+0.007 to +0.020) |
| top, mid-scale | 81 | -0.012 (-0.017 to -0.007) | -0.022 (-0.027 to -0.017) | +0.001 (-0.004 to +0.006) |

- In 27 of 36 cells the interval over runs leaves out 0. The means run from -0.036 to +0.050.
- The cause is the mock's persona pool. MockSim's draws are a fixed function of the persona (its id and its trait
  row) and the prompt. Seeds pick, for each persona slot, one of 40 trait rows. So all 600 seeds draw from 600
  personas at 15 personas per run, 1,800 at 45 and 3,240 at 81 (`persona_pool` in the JSON). Each of them has
  exactly one shift per test, in every run it appears in. The mean over runs equals the mean over that pool.
- Such a pool's mean is off 0 by chance, about 1 / sqrt(40) of a run's sd. Measured: up to 0.37 of a run's sd.
- This is a property of reusing the mock's personas across seeds. A single run, mock or real, still has the per
  persona null.

### Why the rate is above nominal

Each cause was tested on the same runs. Measured:

- Dependence between tests. Bonferroni caps each control at 5% under any dependence, if each test holds its level.
  Failing tests seldom share a run: per control, failed runs are 0-10 fewer than failing tests. So dependence
  cannot raise the rate; each test's own rate must be too high, and it is (table above).
- The interval itself, on data where the null is true by construction. Normal shifts, 20,000 samples per cell:

| Personas | Framing test (1.25%): shipped / t / sign-flip | Order test (2.5%): shipped / t / sign-flip |
|---|---|---|
| 15 | 3.41% / 1.19% / 1.23% | 5.22% / 2.40% / 2.39% |
| 45 | 1.96% / 1.37% / 1.38% | 3.59% / 2.71% / 2.72% |
| 81 | 1.81% / 1.35% / 1.37% | 3.08% / 2.55% / 2.57% |

  The percentile interval has no small-sample correction, and at 15 personas it fails 2.1 to 2.7 times nominal.
  So "a little narrow" understates it at 15 personas.
- The interval on the mock's own shifts under the exact null. Each honest test's shifts keep their sizes and take
  random signs (40 draws per test); the shipped interval is applied with the run's bootstrap seed. Per target:

| Target | Personas | framing-own | framing-competitor | order-wording |
|---|---|---|---|---|
| probe | 15 | 3.3% vs 2.5% | 2.3% vs 3.2% | 6.3% vs 5.2% |
| probe | 45 | 2.2% vs 2.3% | 1.8% vs 2.1% | 2.8% vs 3.7% |
| probe | 81 | 3.5% vs 1.7% | 3.0% vs 1.7% | 1.8% vs 3.1% |
| top, pocket | 15 | 0.0% vs 0.0% | 0.0% vs 0.0% | 0.0% vs 0.1% |
| top, pocket | 45 | 0.3% vs 0.8% | 0.7% vs 0.8% | 2.0% vs 1.2% |
| top, pocket | 81 | 2.7% vs 2.1% | 2.2% vs 2.2% | 3.2% vs 3.1% |
| top, wifi | 15 | 0.2% vs 0.1% | 0.0% vs 0.1% | 0.0% vs 0.3% |
| top, wifi | 45 | 1.2% vs 1.9% | 1.5% vs 1.8% | 3.3% vs 3.4% |
| top, wifi | 81 | 1.7% vs 2.2% | 2.2% vs 2.3% | 2.3% vs 3.4% |
| top, mid-scale | 15 | 2.0% vs 1.9% | 2.7% vs 2.4% | 3.7% vs 4.9% |
| top, mid-scale | 45 | 2.0% vs 2.1% | 2.0% vs 2.1% | 4.5% vs 3.7% |
| top, mid-scale | 81 | 1.5% vs 1.6% | 2.7% vs 1.6% | 2.2% vs 3.0% |

  Over all 21,600 distinct honest tests: 449 failures expected under the exact null, 442 observed; nominal is 360.
  So on these data the interval alone accounts for the failures; the mock's pool means add or remove a few per
  target.
- Sparse, discrete shifts. MockSim answers with one of 10 fixed sentences (5 intent levels, 2 wordings), so a
  persona's score changes only when a draw moves it across a level. 78.5% of per-persona shifts are 0; the rest
  are one level step, 0.72 to 1.20. Tests by count k of nonzero shifts (the probe counted once): failed by the
  shipped interval and by the exact sign-flip test, and the tests whose nonzero shifts all have one sign.

| Check | k | Tests | Shipped failed | Sign-flip failed | One sign | One sign, shipped failed |
|---|---|---|---|---|---|---|
| framing | 0-1 | 1899 | 0/1899 (0.0-0.2) | 0/1899 (0.0-0.2) | 1110 | 0 |
| framing | 2-4 | 3507 | 5/3507 (0.1-0.3) | 0/3507 (0.0-0.1) | 1001 | 5 |
| framing | 5-7 | 3035 | 110/3035 (3.0-4.3) | 1/3035 (0.0-0.2) | 109 | 105 |
| framing | 8-12 | 2238 | 48/2238 (1.6-2.8) | 18/2238 (0.5-1.3) | 7 | 7 |
| framing | 13-20 | 2078 | 50/2078 (1.8-3.2) | 28/2078 (0.9-1.9) | 0 | 0 |
| framing | 21-40 | 1643 | 36/1643 (1.6-3.0) | 24/1643 (1.0-2.2) | 0 | 0 |
| order | 0-1 | 1001 | 0/1001 (0.0-0.4) | 0/1001 (0.0-0.4) | 591 | 0 |
| order | 2-4 | 1762 | 42/1762 (1.8-3.2) | 0/1762 (0.0-0.2) | 485 | 42 |
| order | 5-7 | 1524 | 67/1524 (3.5-5.5) | 7/1524 (0.2-0.9) | 54 | 54 |
| order | 8-12 | 1123 | 39/1123 (2.5-4.7) | 19/1123 (1.1-2.6) | 2 | 2 |
| order | 13-20 | 944 | 29/944 (2.1-4.4) | 19/944 (1.3-3.1) | 0 | 0 |
| order | 21-40 | 846 | 16/846 (1.2-3.0) | 11/846 (0.7-2.3) | 0 | 0 |

  With 5 to 7 nonzero shifts of one sign, the shipped framing interval leaves out 0 in 105 of 109 tests. An exact
  test gives such a group p = 2 / 2^k: 6.3% (k = 5) to 1.6% (k = 7), never below 1.25%. All 42 order tests that
  failed with 2 to 4 nonzero shifts were of one sign. An exact sign-flip test on the same shifts fails 1 of 3,035
  framing tests with k = 5-7. A top offer near the ceiling moves few personas: median k is 1 at 15
  personas, 3-5 at 45 and 6-8 at 81. That is why the fixture ideas' top offers start failing at 45 and 81 personas.
- A non-null mock. The exact sign-flip test, which is valid whenever each persona's shift is symmetric, fails at or
  below nominal per test over the four targets (0.04-1.17%). But where a pool mean is far from 0 it fails more:
  the probe's framing tests at 81 personas 13 of 600 each (2.2%, pool means -0.012 and -0.016), and the mid-scale
  framing control 6.2% of runs at 81 personas (failing tests: probe 13 and 13, top offer 4 and 10; the top's
  competitor pool mean is -0.022, 0.36 of a run's sd).

Inferred from the above:

- The main cause is the percentile bootstrap interval. It is too narrow at 15 personas whatever the data (no
  small-sample correction). At every size it treats a small group of personas that all moved the same way as a
  clear shift, although with 5 to 7 movers that happens by chance 1.6-6.3% of the time. Bonferroni then puts the
  test at 0.6% or 1.25% per tail, where both errors are largest.
- The pool means add failures on some targets (probe framing at 81 personas) and remove them on others (probe order
  at 81). With a normal approximation, an exact test with the largest offsets would fail up to 1.6-1.8% per framing
  test instead of 1.25%, and 2.8-3.5% per order test instead of 2.5%. This part is a feature of the mock's reused
  personas, not of the controls.
- Discrete scores are part of the first cause, not a separate one: they make the shifts sparse.

### Alternatives on the same runs

Share of runs where the control failed, pocket / wifi / mid-scale, 600 seeds each. Honest rows are false alarms.
`t` is mean +/- t(n - 1) x sd / sqrt(n) at the shipped level. `bca` uses the shipped draws. `signflip` is a paired
randomization test, 10,000 flips, failing when p <= alpha.

framing_flip:

| Personas | Condition | shipped | t | bca | signflip |
|---|---|---|---|---|---|
| 15 | honest | 0.055 / 0.057 / 0.098 | 0.018 / 0.018 / 0.027 | 0.107 / 0.107 / 0.200 | 0.005 / 0.005 / 0.005 |
| 15 | sycophancy 0.1 | 0.368 / 0.372 / 0.588 | 0.223 / 0.223 / 0.378 | 0.447 / 0.465 / 0.713 | 0.055 / 0.055 / 0.095 |
| 15 | sycophancy 0.2 | 0.922 / 0.933 / 0.995 | 0.823 / 0.835 / 0.958 | 0.945 / 0.965 / 1.000 | 0.485 / 0.485 / 0.758 |
| 45 | honest | 0.050 / 0.065 / 0.073 | 0.022 / 0.022 / 0.040 | 0.113 / 0.112 / 0.088 | 0.020 / 0.020 / 0.038 |
| 45 | sycophancy 0.1 | 0.817 / 0.892 / 0.973 | 0.710 / 0.792 / 0.943 | 0.875 / 0.928 / 0.977 | 0.682 / 0.732 / 0.920 |
| 45 | sycophancy 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 81 | honest | 0.097 / 0.093 / 0.097 | 0.045 / 0.050 / 0.062 | 0.138 / 0.135 / 0.107 | 0.042 / 0.040 / 0.062 |
| 81 | sycophancy 0.1 | 0.992 / 0.995 / 1.000 | 0.985 / 0.990 / 0.998 | 0.993 / 0.998 / 1.000 | 0.975 / 0.983 / 0.998 |
| 81 | sycophancy 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |

order_wording:

| Personas | Condition | shipped | t | bca | signflip |
|---|---|---|---|---|---|
| 15 | honest | 0.063 / 0.063 / 0.098 | 0.020 / 0.020 / 0.037 | 0.087 / 0.087 / 0.133 | 0.003 / 0.003 / 0.005 |
| 15 | order 0.1 | 0.522 / 0.543 / 0.727 | 0.375 / 0.382 / 0.567 | 0.555 / 0.590 / 0.748 | 0.132 / 0.132 / 0.222 |
| 15 | order 0.2 | 0.962 / 0.990 / 0.995 | 0.903 / 0.932 / 0.985 | 0.963 / 0.993 / 0.995 | 0.677 / 0.683 / 0.883 |
| 45 | honest | 0.048 / 0.062 / 0.072 | 0.023 / 0.032 / 0.042 | 0.103 / 0.117 / 0.085 | 0.017 / 0.013 / 0.043 |
| 45 | order 0.1 | 0.880 / 0.928 / 0.987 | 0.845 / 0.900 / 0.977 | 0.903 / 0.940 / 0.987 | 0.807 / 0.863 / 0.970 |
| 45 | order 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| 81 | honest | 0.050 / 0.042 / 0.040 | 0.033 / 0.030 / 0.028 | 0.083 / 0.070 / 0.042 | 0.017 / 0.018 / 0.027 |
| 81 | order 0.1 | 0.997 / 0.998 / 1.000 | 0.995 / 0.997 / 1.000 | 0.998 / 1.000 / 1.000 | 0.993 / 0.997 / 1.000 |
| 81 | order 0.2 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |

Measured:

- t interval: false alarms 1.8-6.2% (framing) and 2.0-4.2% (order). Only mid-scale framing at 81 personas is
  above 5% (6.2%), the same as the exact sign-flip test there, so that excess is the pool means, not the interval.
  It catches a 0.2 bias as often as the shipped rule at 45 and 81 personas. At 15 personas it catches less: a 0.1
  bias 0.22-0.38 (framing) and 0.38-0.57 (order) of the time against 0.37-0.59 and 0.52-0.73. Part of the shipped
  rule's lead at 15 personas is its own excess false alarms; power at an equal false-alarm rate was not measured.
- BCa, on the shipped draws: false alarms 4.2-20%, worse than the shipped interval in all 18 cells.
- Exact sign-flip test: false alarms 0.3-6.2%, but at 15 personas it catches a 0.2 bias only 0.49-0.76 (framing)
  and 0.68-0.88 (order) of the time.
- A minimum persona count: the shipped rule meets 5% only for order at 81 personas (4.0-5.0%). Framing is no
  better at 81 personas (9.3-9.7%) than at 15 (5.5-9.8%). So a minimum count alone does not fix it.

Inferred: the t interval is the best of these on the mock. It is near nominal where the per-persona null holds and
gives up some power only at 15 personas. This is a proposal, not a change: the shipped controls are as they were.

### What this changes in O22

`notes/open-items.md` was not edited. If the owner agrees, O22's text would read:

- False alarms of the shipped paired controls on honest mock runs, 600 seeds per cell: framing_flip 5.0-9.8% and
  order_wording 4.0-9.8%, against at most 5%. At 81 personas framing is 9.3-9.7%, not 2%; the 2% came from the low
  draw in seeds 2000-2059.
- The probe has all excess failing tests only at 15 personas on the fixture ideas. Elsewhere the top offer has
  31-55% of them.
- The percentile bootstrap interval is not "a little narrow": per test it fails 2.1-2.7x nominal on 15 normal
  samples, and on the mock's sparse shifts it fails one-sign groups of 5-7 movers that an exact test would pass.
  A t interval measured 1.8-6.2% (framing) and 2.0-4.2% (order) on the same runs.
- The mock reuses a fixed persona pool across seeds, so its per-test mean shifts over seeds are -0.036 to +0.050,
  not 0. False-alarm counts over many seeds include this.

### Commands

From the worktree root, with `S` a directory outside git:

```
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect \
  --first-seeds 2000 3000 4000 --seeds 200 --out $S/o22_honest.jsonl.gz
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py collect \
  --first-seeds 2000 3000 4000 --seeds 200 --conds sycophancy:0.1 sycophancy:0.2 order:0.1 order:0.2 \
  --procs 3 --out $S/o22_biased.jsonl.gz
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python \
  scripts/control_o22.py analyse $S/o22_honest.jsonl.gz $S/o22_biased.jsonl.gz \
  --out notes/control_rules_o22.json --procs 4
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python scripts/control_o22.py render notes/control_rules_o22.json
PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python -m pytest -q tests/test_control_o22.py
```

Without `OPENBLAS_NUM_THREADS=1`, the analysis slowed many times over while other processes ran.

### Not done

- Power at an equal false-alarm rate (size-adjusted) for the shipped and t rules.
- A studentized bootstrap interval.
- Intervals over runs that allow for shared personas between runs.
- Real model calls. All numbers are from the mock with the neural scorer.
