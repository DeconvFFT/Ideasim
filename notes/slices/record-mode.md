# Slice: record mode never changes the experiment (2026-12-15)

## Answer first

- The first real model check (`runs/model-check/real-2026-12-15`, one seed, $1.86 notional) failed partly on a
  bug in record mode, not because of the model.
  - The order-and-wording control compares answers to reworded questions with an **identical re-run**. That re-run
    sent a byte-identical request, so under `--backend record:<file>` the recording answered it with the base reply
    (144 calls, 0.0 s each).
  - The re-run flip rate was therefore 0 by construction, so any perturbation flip failed the 1.5x limit.
- Two more gaps came out of the same run:
  - **Replay stopped at the judge.** The report named the backend `record` live and `recorded` on replay; the judges
    read the report, so their prompt changed and the replay found no recording (exit 5).
  - **Seeds shared samples.** A second seed on the same recording got the first seed's planner reply and some
    persona answers, because the planner's prompt does not depend on the seed.
- The fix keeps one rule: **a recording key names the sample**, so a recording only ever answers the same sample
  again (a resume or a replay), never stands in for a fresh one.
  - `Request` has `seed` (the run's seed) and `draw` (the k-th repeat of the same request within a run). Both enter
    `key()` only when nonzero, so every key and recording made before is unchanged; neither is sent to a model.
  - `Context.ask` numbers repeats itself, in job order, so the re-run is draw 1, the degraded control's re-ask of
    the reference is a new draw too, and any later repeat is covered without tagging call sites. Planner, writer,
    judges and the backtest's single-call baseline pass the run's seed.
  - A reply answered from a recording carries `replayed`; the cost log marks it (and a repeat's `draw`), and
    `scripts/model_check.py` counts replayed calls per role but times only calls that reached a model.
  - The CLI names both `record:` and `recorded:` `claude-cli+recording` (`cli.backend_label`).

## Evidence

- Diagnosis by three read-only agents (no real calls): the 144 duplicate keys were exactly the re-runs (72 personas
  x 2 targets); an offline replay with the old labels stopped at the judge; with the label made equal it reproduced
  report.json, report.md, answers.jsonl, plan.json and personas.jsonl byte for byte. Every figure of the run was
  recomputed from cost.jsonl and matched, except "2,308 calls": 2,164 reached a model and 144 were replays
  ($0.105 and 300,934 tokens of the notional total).
- `tests/test_record_mode.py` (written first; every test failed before the fix):
  - pinned pre-change keys, and nine distinct keys for seed x draw;
  - seed and draw never reach the CLI argv or the local server's request body;
  - a `record:` run sends every call to the model, re-run included, on `Gateway` and `RoutedGateway`;
  - a `record:` run gives the same controls as calling the model directly (MockSim with sampling noise);
  - a replay with controls and judge on reproduces report.json, report.md and answers.jsonl under the CLI's labels;
  - a run with another seed on the same recording is an independent sample, planner included;
  - a resumed run marks every replayed call; repeats within one ask and across asks are numbered in order.
- Mutants: 17 of 17 caught (one survived at first, the judge's seed, because the report text shows the seed; the
  replay test now checks that every call of a run names its seed).

## What it means for runs already made

- `runs/model-check/real-2026-12-15.rec.jsonl` stays valid: seed 0 and draw 0 keys did not change. Resuming the
  model check with `record:` on that file calls the model only for what is new: the 144 re-runs and the writer and
  judges, whose prompts change with the report.
- Its order_wording result is void; its other three controls stand.

## Still open

- The recording file is written without `redact()`, unlike the cost log. It holds reply text only (no prompts) and
  lives under the gitignored `runs/`. Listed in notes/open-items.md.
