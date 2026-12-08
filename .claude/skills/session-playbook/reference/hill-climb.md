# Hill climbing

Setup (write to `hillclimb/config.json`, run with `scripts/hillclimb.py`):
- metric name, direction (max/min), noise floor, stop condition, iteration cap
- frozen command that prints the metric for the train split and the held-out split (JSON: {"train": x, "test": y})
- regression gate command (tests must stay green)

Before climbing, health-check the eval:
- a stronger model or higher effort scores higher
- the best current score is well below the ceiling (headroom)
- run the baseline 3x; spread (noise) must be below the smallest gain you'd act on
- no ambiguous or unsolvable items

Each round:
1. One hypothesis, one root-cause change. Write it down before running.
2. Run the frozen command and the gate.
3. Keep only if train and test both improve by more than the noise floor and the gate is green. Train up while test is flat = overfit: revert.
4. Revert fully otherwise (git checkout of the touched files).
5. Log every attempt in `hillclimb/log.jsonl`, kept or not.

Stop: target reached, iteration cap, or 2 rounds without a kept change. On a plateau, switch hypothesis category or combine near-misses before stopping.
Never: paste eval answers or failing transcripts into prompts, edit the harness or the held-out set mid-run, relax the done-predicate.
Graders: code graders first. LLM judge = different model, binary criteria, blind ordering, run twice.
