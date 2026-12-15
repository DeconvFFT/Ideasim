# Control decision rules: measured, and a proposed change (owner decision)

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

## Proposed rules (implemented only in the experiment script)

- Framing: paired bootstrap CI over the same personas of mean(framed - neutral) - mean(rerun - neutral); fail if it
  excludes 0. Alpha 0.05 split (Bonferroni) over targets x 2 framings.
- Order and wording: the same paired test on the intent-score shift of reversed order + reworded questions against
  identical-rerun noise. Alpha 0.05 split over targets.

Both hold the false-alarm rate at the nominal 5% and detect a 0.2-point bias 97% of the time.

## What it gives up

The score-shift test does not look at flips. A perturbation that only adds variance (answers scatter both ways, mean
unchanged) would pass it while the SPEC flip rule might catch it. If that matters, keep a calibrated flip test
alongside (union, alpha split), at a small power cost. Shipped code still uses the SPEC rules until the owner decides.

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
