# Scorer hill-climb (SSR mapping of free-text purchase intent to a 1-5 distribution)

Written before the sealed result was seen; the result is appended below the line.

## Why

The built-in hashing scorer missed the bar fixed in advance (Spearman >= 0.75 with labels and strictly rising level
means on the blind set `tests/data/ssr_blind.jsonl`): 0.7465, with level 4 and 5 means reversed. The owner chose to
install a local neural embedder (2026-12-08). Tuning on the blind set would be cheating, so fresh data was built.

## Data (private/ssr_data/, not in git)

20 batches x 40 answers, written by Haiku agents that never saw the repo, the blind set, the anchors or the lexicon:
14 "designed" batches (writer assigns a target level, 8 per level) and 6 "natural" batches (Haiku answers as the
persona, no target). Each answer was labelled blind by a Sonnet and an Opus annotator reading only the texts file.
Gold: the intended level for designed items (dropped only if both annotators are 2+ away: none were), the rounded
mean of the annotators for natural items (dropped if they are 2+ apart: none were). Annotators matched the intended
level 97-99% of the time and each other 94-96%.

Splits by batch, so offers never cross splits: dev 400 (batches 0-6, 14-16), validation 160 (7-9, 17),
sealed 240 (10-13, 18-19). Sealed label statistics were never printed before the final run.

## Protocol

Metric: Spearman with the gold level (primary); strictly rising level means; MAE of the expected score (secondary,
because reports use the whole distribution). Dev uses 5-fold CV by batch for anything learned; validation is scored
by a model fit on all of dev. Noise: validation 95% CI half-width about 0.04 on Spearman. Every attempt is logged in
`private/ssr_data/lab_log.jsonl`.

Round 1 (11 embedders: hashing, MiniLM-L6/L12, mpnet, bge-small/base/large, e5-base, gte-base, mxbai-large,
gte-modernbert; methods: SSR anchors with temperature and intent-lexicon blend, per-level prototypes from dev, a
multinomial logistic head). Best: prototypes on mxbai-embed-large-v1, dev 0.910 / val 0.918, MAE 0.64.
Anchor-only SSR stayed at 0.71-0.81 on validation for every model.

Round 2 (one category at a time on the round-1 winner's embedder): converged logistic head (Adam), ordinal
cumulative-logit head, prototype temperature, two-model feature concat, three-model ensemble. Kept: converged
logistic head, L2 1e-4: dev 0.919 / val 0.930, MAE 0.36. Paired bootstrap against round-1 best: Spearman +0.009 dev
(CI -0.005 to +0.022), +0.012 val (CI -0.004 to +0.031), not significant; MAE -0.26 dev (CI -0.30 to -0.23),
-0.28 val (CI -0.33 to -0.24), significant on both. Kept for calibration with ranking no worse.

Stopped after round 2: about 100 configurations had been scored on validation, so further gains there would be
mostly selection. Frozen: `FROZEN` in scripts/ssr_lab.py, refit on dev + validation (560 items) and shipped as
`src/ideasim/data/ssr_head-mxbai-logreg-l2e-4-v1.npz` with `src/ideasim/data/scorer.json`. Then the sealed set and
the pre-committed blind bar were scored once through the product code path (`ssr.default_scorer`, `ssr.qualify`),
recorded in `private/ssr_data/final_ledger.json`, which refuses a second sealed run without a written reason.

## Known limits

- All training and test text is agent-written. Real persona-worker answers may differ; the blind set (written by a
  different agent, Sonnet, at a different time) is the out-of-distribution check.
- The head is tied to one embedding model snapshot and refuses to load against another.
- mxbai-embed-large-v1 is a 335M-parameter model (about 640 MB on disk), downloaded once by scripts/fetch_models.py.

---

## Sealed result
Scored once, 2026-12-08T22:13Z (`private/ssr_data/final_ledger.json`), scorer
`hf:mixedbread-ai/mxbai-embed-large-v1@b33106f5:cls+head:mxbai-logreg-l2e-4-v1`:

| Set | n | Spearman | Level means 1..5 | Bar |
|---|---|---|---|---|
| Blind (pre-committed bar; Sonnet-written) | 60 | 0.943 | 1.38, 2.10, 2.97, 3.90, 4.59 | pass |
| Sealed, all | 240 | 0.920 | 1.58, 2.25, 3.07, 3.71, 4.57 | pass |
| Sealed, designed | 160 | 0.958 | 1.45, 2.15, 3.08, 3.73, 4.69 | pass |
| Sealed, natural (Haiku answering as the persona) | 80 | 0.834 | 1.77, 2.44, 3.03, 3.67, 4.17 | pass |

For comparison, the hashing scorer on the blind set: 0.747 with level 4 and 5 reversed. The natural subset is the
closest to real worker output and is the number to quote; it is lower than the designed subset, as expected.
