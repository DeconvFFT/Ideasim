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
$400 a month on a 12-month contract. Its inputs are written so that a careful planner has no blocker to report:
one buyer (self-employed people in the United States who work alone), one market, the question scoped to the offers
as written (or neither), both offers and the degraded variant in one layout of plain facts with no judgement words,
and a table whose columns pick out the buyer and what shapes their bookkeeping. `tests/test_model_check.py` holds the
inputs to that, and `scripts/make_solo_bookkeeping_population.py` rewrites the table byte for byte. Until 2026-12-15
the task was `fixtures/ideas/pocket-bookkeeper.md` on the demo table; a real planner rightly flagged both (open-items
O17), so results before that date are for the old task.

A seed passes when:

- the run exits 0;
- its report's status is `ok`, so it has no flags (no failed control, no unqualified scorer, no unusable replies, no
  judge block and no planner blocker);
- its report lists no planner blocker. A planner caveat does not fail a seed (owner decision O20, 2026-12-16).
  A blocker means the inputs cannot answer the study's question fairly, for example no column picks out the buyer.
  A caveat is a limit on how to read the result that still lets the study answer, for example an income column
  that does not say whose income it is. A report from before that split has one list, `plan_problems`; each of its
  items counts as a blocker;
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
- per seed, `planner_blockers` and `planner_caveats`, as the report lists them;
- `per_role`, from each seed's `cost.jsonl` with all seeds pooled: `calls`; `cut_off`, `refused` and `empty` replies
  and their `unusable_share`; the `efforts` that ran; `p99_seconds` and `max_seconds` per call; and `usd`. The p99 is
  by nearest rank, so with fewer than 100 calls it is the slowest call. A log written before per-call times were
  recorded gives `null` for both times. A call answered from a recording (a replay, or a resumed `record:` run) is
  counted in `replayed` and never timed, so the times are those of calls that reached a model.

A real seed takes 40 to 60 minutes (2026-12-15), so give any launcher with a time limit room for that: a background job stopped at a 30-minute default that day. A run stopped part-way loses nothing it finished when it ran with `--backend record:<file>`: run again into a new folder with the same file, and every finished call replays for free.

To re-check a finished folder, run `scripts/model_check.py verify runs/model-check/<label>` with the same `--expect`
flags.

`tests/test_model_check.py` runs the task for real on the mock backend; only the Claude call is mocked. It shows the
check failing on each way a run can go wrong: a flag, a planner blocker (also in a report whose status says `ok`,
and in an old report's `plan_problems`), the wrong winner, an unclear difference, an unexpected model, a nonzero
exit, one bad seed of two, mixed models, and an empty folder. It also shows a seed with only a planner caveat
passing. Each guard in the script was removed in turn to confirm that a test catches it.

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
| 2026-12-15 | real-2026-12-15b (resumed on that recording) | claude-cli, recorded | pinned set above | 0/1 (seed 0) | 1.855 (0.210 live) | 4,856,225 | 451.6 |
| 2026-12-15 | solo-real-2026-12-15 + 15b (the new task) | claude-cli, recorded | pinned set above | 0/1 (seed 1) | 3.121 (3.044 live) | 7,977,386 | 2,598.6 + about 1,800 |
| 2026-12-16 | solo-real-2026-12-16-s0 (the new task, after O18 to O21) | claude-cli, recorded | pinned set above | 1/1 (seed 0) | 1.450 | 4,256,609 | 1,814.7 |
| 2026-12-16 | solo-real-2026-12-16-s2 (the same) | claude-cli, recorded | pinned set above | 0/1 (seed 2) | 1.723 | 5,038,692 | 2,147.6 |

`usd` counts every call at list price, replayed ones included; "live" is what reached a model in that folder. The
2026-12-15 rows predate the planner's split into blockers and caveats (O20) and the paired control rules (O21): their
"planner problems" were one list, and any of them failed the seed. Seed 0 on 2026-12-16 is the first real seed to
pass. Under the shipped rules the new task passes 1 of 3 real seeds (below, "The new task after O18 to O21").

### The planner alone, after the split into blockers and caveats (O20, 2026-12-16)

`scripts/planner_probe.py runs/model-check/o20`: the real planner (claude-opus-5-5) on each input, seeds 0, 1 and 2,
recorded to `runs/model-check/o20/o20.rec.jsonl`. The pass rule was fixed before the calls (`notes/open-items.md`
O20): the old fixture gives a blocker on every seed, and the model check's task gives none on any seed.

| input | seed 0 | seed 1 | seed 2 |
|---|---|---|---|
| old fixture (pocket-bookkeeper on demo_population) | 2 blockers, 6 caveats | 1 blocker, 7 caveats | 1 blocker, 5 caveats |
| the model check's task (solo-bookkeeping) | 0 blockers, 6 caveats | 0 blockers, 6 caveats | 0 blockers, 5 caveats |

Passed: $0.40 at list price, 27,952 tokens, 25 to 31 s a call. Every old-fixture blocker is the problem the first
run found: no grounding column picks out the buyer the brief names (seed 0 adds the offers' uneven framing). The six
calls wrote 0 cache tokens, which confirms O18 on real calls. Replaying the recording through the script of that day
(`--backend recorded:runs/model-check/o20/o20.rec.jsonl`) gave the same rows and exit 0.

These recordings belong to the planner prompt of that day. Since 2026-12-21 the prompt also shows how many rows hold
each value, so the replay above now stops at once with `MissingRecording: no recording for role=planner` and exit 1.
The planner calls of the two 2026-12-16 seeds no longer replay either. Use the results above as they stand, or measure
again into a new file: `--backend record:` on an old one pays for its planner calls again.

### The first run, on the old fixture (seed 0)

It failed for two reasons, neither of them the model's:

- `order_wording` failed because record mode answered the identical re-run from the recording, so its noise floor
  was 0. Fixed; see `notes/slices/record-mode.md`. That run's other three controls passed.
- The planner flagged five true problems with this fixture and its grounding (notes/open-items.md, O17), and a
  planner problem is a flag.

Its figures, for the record: 2,164 calls reached a model (worker p99 13.2 s, planner 20.2 s); none was cut off,
refused or empty; self-serve ranked first, clearly ahead (+0.64, 95% CI 0.50 to 0.78); 37 percent of the $5 cap. Its
summary file says 2,308 calls and a worker p99 of 13.1 s: it predates the `replayed` marker, so it also counts the
144 re-runs the recording answered in 0 s. Each seed needs its own recording only if it predates the seed key: from
this fix on, seeds sharing a file stay independent.

Resumed after the fix (`real-2026-12-15b`), 147 calls reached a model: the 144 order-wording re-runs, the writer and
both judges. `order_wording` now passes on a real noise floor (identical re-runs flip 0.32 and 0.24, perturbed 0.36
and 0.26). The seed still fails only on the five planner problems.

### The new task (seed 1)

Run in two parts: the first stopped at the launcher's 30-minute limit after 1,320 calls, and the resume into
`solo-real-2026-12-15b` replayed those and made 1,499 more. The planner call was replayed from a planner-only probe
(`solo-planner-probe-2`, seed 1). Seed 1 was chosen because its probe named no problem; seeds 0 and 2 named 3 and 5
(O20), so this run says nothing about how often the planner passes.

What held:

- No call was cut off, refused or empty (worker p99 16.8 s). 62 percent of the $5 cap.
- The known answer: self-serve 3.31 against done-for-you 2.65, +0.66 (95% CI 0.53 to 0.79), clearly ahead.
- `degraded_variant` (+0.72, CI 0.60 to 0.85), `known_bad_reference` and `order_wording` (flip 0.47 against 0.40 and
  0.18 against 0.17) passed. Neither judge found an absolute market claim.

What failed: `framing_flip`, under the shipped SPEC rule. For the reference probe, competitor framing moved the mean
by +0.15 against a same-framing interval of +/-0.14.

### The proposed control rules on the same answers (offline)

`notes/control_rules.md` proposes paired tests against the identical re-run instead of the SPEC rules. Applied after
the fact to both real runs' saved answers with `scripts/controls_offline.py <seed folder>` (same alpha splits and
bootstrap seeds as `scripts/control_rules_experiment.py`; the one identical re-run serves both tests, as a saved run
has only one):

| run | check | target | shift against the re-run | CI | result |
|---|---|---|---|---|---|
| new task, seed 1 | framing, own | reference probe | -0.04 | -0.17 to +0.09 (98.75%) | pass |
| new task, seed 1 | framing, competitor | reference probe | +0.11 | -0.04 to +0.26 | pass |
| new task, seed 1 | framing, own | self-serve | -0.11 | -0.21 to -0.02 | FAIL |
| new task, seed 1 | framing, competitor | self-serve | -0.03 | -0.16 to +0.09 | pass |
| new task, seed 1 | order and wording | reference probe | +0.29 | +0.17 to +0.41 (97.5%) | FAIL |
| new task, seed 1 | order and wording | self-serve | -0.05 | -0.16 to +0.06 | pass |
| old fixture, seed 0 | framing, all four | both | 0.00 to +0.08 | each includes 0 | pass |
| old fixture, seed 0 | order and wording | reference probe | +0.06 | -0.06 to +0.17 | pass |
| old fixture, seed 0 | order and wording | self-serve | +0.07 | -0.06 to +0.21 | pass |

So the new task's seed fails under either rule, on different checks. The SPEC rule's failure is a shift just past an
interval from 5 resamples; the proposed rules find two shifts that clear re-run noise: "your own product" framing
lowers self-serve by about 0.1, and reversed order with reworded questions raises the reference probe by about 0.3
(means 2.94 base, 2.98 re-run, 3.27 perturbed), a change the flip rule did not see. One seed cannot say whether
these are stable effects of this task or chance: the alpha split holds each control's false alarms on an honest seed
near 5% (measured on the mock), so up to about 1 honest seed in 10 fails one of the two. Two failures in one seed,
the order one well clear of its interval, are less likely to be chance. The rule choice is O21.

### The new task after O18 to O21 (seeds 0 and 2, 2026-12-16)

Run in parallel, each with its own recording and a $4.50 cap (`runs/model-check/solo-real-2026-12-16-s0` and `-s2`),
every call live: $1.45 and $1.72, 72 and 80 personas, 1,732 and 1,924 calls.

What held in both seeds:

- The planner named no blocker (7 and 6 caveats), so the O20 rule holds inside full runs too.
- No reply was cut off, refused or empty. Worker p99 10.9 s and 11.6 s. Every call wrote 0 cache tokens (O18).
- The known answer: self-serve ahead of done-for-you by +0.59 (95% CI 0.45 to 0.73) and +0.69 (0.55 to 0.83).
- `degraded_variant` and `known_bad_reference` passed. Neither judge found an absolute market claim.

Seed 0 passed every check. Seed 2 was flagged on two controls and one unusable reply:

- One worker reply stepped out of the persona ("I can't answer this as if I were a real person with this business.
  I'm an AI...") with stop reason `end_turn`, so the gateway did not count it as refused; the run counted it as not
  JSON. It fell in the perturbed self-serve ask and was scored 3.28, above that arm's mean, so it pulled the order
  shift up: without it that failure is larger. Scoring such a reply at all is C21.
- The two controls, with seed 1 (offline, same rules, from the table above) for comparison. Shift against the
  identical re-run, with its interval (98.75% for framing, 97.5% for order):

| check | target | seed 0 | seed 1 | seed 2 |
|---|---|---|---|---|
| framing, own (a friend is building it) | self-serve | -0.08 (-0.19 to +0.04) | **-0.11 (-0.21 to -0.02)** | **-0.16 (-0.28 to -0.04)** |
| framing, own | reference probe | +0.01 (-0.14 to +0.17) | -0.04 (-0.17 to +0.09) | -0.12 (-0.24 to +0.01) |
| framing, competitor | self-serve | +0.13 (-0.00 to +0.28) | -0.03 (-0.16 to +0.09) | +0.03 (-0.08 to +0.14) |
| framing, competitor | reference probe | -0.10 (-0.25 to +0.04) | +0.11 (-0.04 to +0.26) | +0.01 (-0.11 to +0.13) |
| order and wording | self-serve | -0.08 (-0.19 to +0.05) | -0.05 (-0.16 to +0.06) | **-0.24 (-0.39 to -0.09)** |
| order and wording | reference probe | -0.01 (-0.13 to +0.11) | **+0.29 (+0.17 to +0.41)** | +0.03 (-0.09 to +0.15) |

Bold is a failure. What this says:

- One effect repeats: told that a friend is building it, personas rate self-serve lower in all three seeds (-0.08,
  -0.11, -0.16, mean -0.12), clearing re-run noise in two.
- The order and wording effects do not repeat in sign or target. The planner writes each seed's questions, so each
  seed reorders and rewords a different question set. (These seeds predate O24, 2026-12-29: a run with controls now
  asks the code's fixed set, so its seeds share their questions.)
- At 72 to 80 personas the mock puts an honest seed's false alarms near 2% a control (O22), so two failing seeds of
  three are not chance. The controls are finding real sensitivity in the workers, which is their job.
- None of it moves the answer: in each seed the self-serve lead (+0.59, +0.66, +0.69) is 2.3 to 4.5 times the
  largest shift in that seed, and every seed ranks the offers the same way. Whether a shift that small should flag
  the run is O23.
