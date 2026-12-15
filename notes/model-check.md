# Model check

Use this before changing any pinned model or effort level in `src/ideasim/gateway.py` (`PINNED`, `MODEL_EFFORT`,
`ROLE_EFFORT`). Run the fixed task below on the old and the new setting at the same effort. Switch only if the new
one passes at least as often, and weigh that against the change in cost and time. This follows
`.claude/skills/session-playbook/reference/routines.md`, "Model-check task".

## The task

A full run of `fixtures/ideas/solo-bookkeeping.md` on its own grounding table,
`fixtures/grounding/solo_bookkeeping_population.csv`, with controls on, over seeds 0, 1 and 2. That is Idea Sim's
hardest path:

- the planner's tree;
- the personas the planner's segments sample (8 per weight point; about 80 in the real runs) on the worker model;
- the scorer;
- all four controls (known-bad reference, framing flip, order and wording, degraded variant);
- both judge lenses (Opus and Sonnet);
- the writer.

The task's answer is known by construction: self-serve at $12 a month, cancel any month, must beat done-for-you at
$400 a month on a 12-month contract. Its inputs are written so that a careful planner has nothing unfair to report:
one buyer (self-employed people in the United States who work alone), one market, the question scoped to the offers
as written (or neither), both offers and the degraded variant in one layout of plain facts with no judgement words,
and a table whose columns pick out the buyer and what shapes their bookkeeping. `tests/test_model_check.py` holds the
inputs to that, and `scripts/make_solo_bookkeeping_population.py` rewrites the table byte for byte. Until 2026-12-15
the task was `fixtures/ideas/pocket-bookkeeper.md` on the demo table; a real planner rightly flagged both (open-items
O17), so results before that date are for the old task.

A seed passes when:

- the run exits 0;
- its report's status is `ok`, so it has no flags (no failed control, no unqualified scorer, no unusable replies, no
  judge block and no planner problem);
- self-serve ranks first, clearly ahead of done-for-you;
- the report shows that the expected model ran each role.

## Verify command

```
.venv/bin/python scripts/model_check.py run runs/model-check/<label> \
    --expect planner=<model> --expect worker=<model> --expect judge=<model> --expect judge_b=<model> --expect writer=<model>
```

It prints one JSON summary and exits 0 only if every seed passed. The summary holds:

- `pass_rate`;
- `usd`, the notional cost at API list prices (the subscription bills by plan);
- `tokens`;
- `seconds`, the wall time;
- the backend and the models that actually ran;
- per seed, `budget_usd` (the cap) and `cap_share` (the share of it spent);
- `per_role`, from each seed's `cost.jsonl` with all seeds pooled: `calls`; `cut_off`, `refused` and `empty` replies
  and their `unusable_share`; the `efforts` that ran; `p99_seconds` and `max_seconds` per call; and `usd`. The p99 is
  by nearest rank, so with fewer than 100 calls it is the slowest call. A log written before per-call times were
  recorded gives `null` for both times. A call answered from a recording (a replay, or a resumed `record:` run) is
  counted in `replayed` and never timed, so the times are those of calls that reached a model.

To re-check a finished folder, run `scripts/model_check.py verify runs/model-check/<label>` with the same `--expect`
flags.

`tests/test_model_check.py` runs the task for real on the mock backend; only the Claude call is mocked. It shows the
check failing on each way a run can go wrong: a flag, the wrong winner, an unclear difference, an unexpected model, a
nonzero exit, one bad seed of two, mixed models, and an empty folder. Each guard in the script was removed in turn to
confirm that a test catches it.

## Old against new

1. On a scratch branch, change the pin in `PINNED`.
2. Hold effort equal. `MODEL_EFFORT` is keyed by model, so put the old model's level for each changed role in
   `ROLE_EFFORT`. For example, a new worker model compared with `claude-haiku-5-5` gets `ROLE_EFFORT["worker"] =
   "medium"`.
3. Run the task into `runs/model-check/new-<model>`, and the unchanged pins into `runs/model-check/old-<model>`.
4. Compare the two summaries: pass rate first, then cost and time.
5. Write the result here, under Results, before changing the pin on the main branch.

Each real seed can spend up to the $5 notional cap that `--budget-usd` sets, and it uses Claude subscription usage.
Ask the owner before a real run, as for any spending. Use the same seeds and budget on both sides.

## Results

| date | label | backend | models | pass rate | usd | tokens | seconds |
|---|---|---|---|---|---|---|---|
| 2026-12-15 | mock-baseline | mock | pinned set above | 2/2 (seeds 0, 1) | 0.127 | 429,211 | 42.1 |
| 2026-12-15 | real-2026-12-15 | claude-cli, recorded | pinned set above | 0/1 (seed 0) | 1.862 | 4,857,525 | 2,301.7 |

There is no real-model baseline yet. The first real run failed for two reasons, neither of them the model's:

- `order_wording` failed because record mode answered the identical re-run from the recording, so its noise floor
  was 0. Fixed; see `notes/slices/record-mode.md`. That run's other three controls passed.
- The planner flagged five true problems with this fixture and its grounding (notes/open-items.md, O17), and a
  planner problem is a flag. Until O17 is settled, a careful real planner cannot pass this task.

Its figures, for the record: 2,164 calls reached a model (worker p99 13.2 s, planner 20.2 s); none was cut off,
refused or empty; self-serve ranked first, clearly ahead (+0.64, 95% CI 0.50 to 0.78); 37 percent of the $5 cap.
Each seed needs its own recording only if it predates the seed key: from this fix on, seeds sharing a file stay
independent.
