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
  lives under the gitignored `runs/`. Listed in notes/open-items.md. Closed by O19 (next section).

## The recording is redacted like the cost log (O19, 2026-12-15)

- The owner approved O19. `RecordedBackend.record` now passes the reply text through `gateway.redact()`, the same
  function the cost log uses, before the row is kept and written. Only the text is changed; the key, role, model,
  effort, stop reason and token counts are stored as before.
- A replay of a reply that held a secret-shaped string now shows `[REDACTED]` in its place. The replay is the same
  whether it comes from the file or from the rows kept in memory during the same run.
- A reply with nothing to redact is stored and replayed byte for byte. Every test in `tests/test_record_mode.py`
  passes unchanged.
- `redact()` catches five shapes only (`gateway.SECRET_RE`): `sk-ant-`, `ghp_`, `github_pat_`, `AKIA` keys and
  Slack `xox[bap]-` tokens. Other secrets pass through, here as in the cost log.
- The recording run itself still gets the model's own reply, as a plain live run does. So when a reply holds a
  secret, the recorded run's `answers.jsonl` and report hold it, and a replay differs from that run in that place.
- The four recordings under `runs/model-check/` (5,139 rows in all) hold no string that `redact()` changes, so
  their replays are unchanged. Rows written before this change are replayed as they are; loading does not redact.

Tests (in `tests/test_security.py`, so `tests/test_record_mode.py` stays as it was):
- `test_a_recording_redacts_a_secret_that_a_model_echoes_and_its_replay_shows_the_redaction` (red before: all three
  fake secrets were in `rec.jsonl`). It records one reply through record mode's fallback and one through `record()`,
  scans the folder for each secret, a slice of it and its base64 forms, and replays both from memory and from the
  file. It also pins that the recording run gets the model's unredacted reply.
- `test_a_reply_with_nothing_to_redact_is_recorded_and_replayed_byte_for_byte`: a guard, green before and after.
  The text holds near misses of every secret shape, JSON escapes, other scripts, an emoji joiner and a trailing
  space; it is stored as its exact JSON encoding and replays equal to the recorded reply in every field.
- Mutants: 3 of 3 caught (no redaction; redacted on disk but not in memory; the recording run handed the redacted
  text).

### Other places that write model reply text under runs/ (listed, not changed)

None of these pass the text through `redact()` unless the line says so.
- `src/ideasim/run.py:195` `plan.json`: the planner's plan (segments, questions, hypotheses). Its `problems` are
  redacted, one line each (`src/ideasim/plan.py:161`).
- `src/ideasim/run.py:197` `personas.jsonl`: segment names the planner wrote; the traits come from the grounding.
- `src/ideasim/run.py:220` `answers.jsonl`: every worker answer, raw. A reply that is not JSON is kept whole as the
  intent answer (`src/ideasim/run.py:165`).
- `src/ideasim/run.py:221` `report.json`: the writer's summary (`src/ideasim/run.py:208`), objection quotes from
  worker answers (`src/ideasim/report.py:81`), hypotheses and segment names (`src/ideasim/report.py:113` and
  `:114`). The judges' notes are redacted one-liners (`src/ideasim/judge.py:174`).
- `src/ideasim/run.py:222` `report.md`: the same text through `printable()`, which makes it safe for a terminal but
  does not redact it.
- `src/ideasim/backtest.py:1456`: `backtest evaluate` runs each item under `<out>/runs/<predictor>`, so all five
  files above are written there too.
- `src/ideasim/backtest.py:1799` and `src/ideasim/cli.py:256` `leakage.jsonl`: the probe models' evidence and
  problems, already redacted one-liners (`src/ideasim/backtest.py:624` and `:626`).
- `src/ideasim/backtest.py:1798` `predictions.jsonl`: no reply text; its error strings are redacted
  (`src/ideasim/backtest.py:1465` and `:1489`).
- `scripts/model_check.py:88` `run.log`: the `ideasim run` output. Its flags carry the planner's problems
  (redacted), but a plan error can quote a segment name and column the planner wrote, unredacted
  (`src/ideasim/plan.py:147`).
- Outside `runs/` (the `--memory` folder, off by default for `run`): the transcript events
  (`src/ideasim/memory.py:157`) hold every worker answer, raw.

## The recording survives a full disk, a stop and a second run (2026-12-22)

- A reply is one line, and it is saved once the disk has the whole line (`disk.append`: written, flushed, or cut off
  again). Text after the last newline is a reply that was never whole: it is left out on load and cut off, under the
  lock, before the next reply is added. Any other bad line is an error that names the file and the line.
- A command with `record:<file>` holds the file from its start to its end (`cli.recording_held`), and a second one is
  refused before it asks anything. The lock is the operating system's, so it is gone when the process is, also after
  `kill -9`. Not tried: two machines that share the file over a network drive may not see each other's lock.
- Less than 10 MB free on the recording's disk stops a run before the next paid call.
- What a stop can still cost: the reply that could not be saved, or on `kill -9` the calls in flight (at most
  `RunConfig.max_workers`). Those are asked, and paid for, again.
- Tests: `tests/test_recording_file.py`, `tests/test_what_was_paid.py`.
