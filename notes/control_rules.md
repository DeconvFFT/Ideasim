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
