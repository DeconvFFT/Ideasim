# Slice: the planner returns blockers and caveats (owner decision O20, 2026-12-16)

## Answer first

- The planner's reply now has two lists instead of one list of `problems`:
  - `blockers`: the inputs cannot answer the study's question fairly. Example: no grounding column picks out the
    buyer the brief names, or the offers cannot be compared as written.
  - `caveats`: limits on how to read the result that still let the study answer its question.
- A blocker flags the run exactly as a planner problem did: the same flag line ("the planner reports a problem with
  this study: ..."), so the report's status is `flagged`.
- A caveat never flags the run. report.md lists it in the Caveats section as "The planner notes: ...", next to the
  fixed caveats.
- report.json keeps both lists as `plan_blockers` and `plan_caveats`. They replace `plan_problems`. plan.json has
  `blockers` and `caveats`.
- A reply that still uses the old `problems` key fails closed: each item counts as a blocker. If a reply has both
  keys, its `problems` items are added to its blockers. The ten-item cap holds for the joined list.
- The dream drafter's and the backtest probe's own `problems` channels did not change.
- No real model call was made. The O20 measurement on real planners is still to run.

## Why

- A careful real planner nearly always names some problem with any study. Under the old rule every problem flagged
  the run, so most real seeds failed even on fair inputs.
- Evidence, from the planner-only probes of 2026-12-15 (notes/open-items.md, O17 and O20):
  - On the old fixture (fixtures/ideas/pocket-bookkeeper.md) every seed named true blocking problems: no grounding
    column picks out the buyer, the offers are written unevenly, the brief says it is a test fixture.
  - On the new task (fixtures/ideas/solo-bookkeeping.md on fixtures/grounding/solo_bookkeeping_population.csv) two
    rounds of three seeds named 4, 4, 3 and then 3, 0, 5 points. They were finer each time: business bank accounts,
    whether `income_band` is household or business income, whether tax filing is included, a tax preparer against a
    bookkeeper. Points like these limit how to read the result; they do not stop the study answering.

## What changed

- `src/ideasim/plan.py`, `PLANNER_TEMPLATE`: the `problems` bullet is replaced by a `blockers` bullet and a `caveats`
  bullet, each with one short example and what the report does with it, then one sentence with the test between
  them: "A point is a blocker when a study run on these inputs as they are could not answer its question fairly, and
  a caveat when it could but the reader should know the limit." No emphasis words and no scripted steps. The rest of
  the template and `PLANNER_SYSTEM` are unchanged.
  - The task named `PLANNER_SYSTEM`, but the request for problems was in `PLANNER_TEMPLATE` (the planner's user
    prompt). `PLANNER_SYSTEM` is two sentences about the planner's role and never asked for problems, so it stays.
  - The caveat example (age bands ten years wide) is not taken from the model-check task, so the prompt does not hint
    at that task's answers.
- `plan.validate`: one redacted line per item, at most 10 items of at most 300 characters in each list, as before.
  `problems` is removed from the plan after it is folded into `blockers`.
- `src/ideasim/report.py`: `build` writes `plan_blockers` and `plan_caveats`; `finalise` flags only blockers;
  `render_md` adds the planner's caveats to the Caveats section.
- `src/ideasim/sim.py`: MockSim answers the planner with `"blockers": []` and `"caveats": []`.
- `scripts/model_check.py`: a seed fails on any planner blocker, even if the report's status says `ok`. Each
  `plan_problems` item of a report from before the split also counts as a blocker. A caveat does not fail a seed.
  Each seed's row lists `planner_blockers` and `planner_caveats`, so the O20 measurement can be read from the
  summary.
- `notes/model-check.md`: the pass rule, the summary fields and the test list now say the above. A line under
  Results says that every result there predates the split.

## Recordings

- A recording key hashes the role, the model, the system prompt and the prompt (`gateway.Request.key`). The planner's
  prompt changed, so no planner recording made before this change can answer a new run.
- So the planner-only probe recordings of 2026-12-15 replay inside a full run only when the prompt is identical, and
  it no longer is. A run with `--backend record:<file>` on such a file simply calls the planner again and records
  the new reply. Nothing breaks and nothing old is reused by mistake.
- The persona workers' prompts carry the plan's questions, and the personas come from the plan's segments. A new
  planner reply usually changes both, so a resumed model-check seed from before this change will replay little or
  nothing. Budget a fresh seed of the new task at about $3 live (seed 1 cost $3.04 live, notes/model-check.md).

## Tests

Written first; each failed for the right reason before the change (missing keys, or the old prompt).

- `tests/test_harness.py`:
  - `test_a_planner_blocker_flags_the_run_and_the_report_keeps_it`: a full mock run; the planner prompt asks for
    `blockers` and `caveats` and not `problems`; the blocker is a flag, the status is not `ok`, and report.json holds
    it. A clean run has no planner flag and two empty lists.
  - `test_a_planner_caveat_is_shown_with_the_result_s_limits_and_never_flags_the_run`: a full mock run with controls
    and judges on stays `ok` with no flags; the caveat is in report.json's `plan_caveats`, not in the fixed
    `caveats`, and appears in report.md only inside the Caveats section.
  - `test_a_planner_reply_with_only_the_old_problems_key_counts_each_as_a_blocker`: unit and full run; also a reply
    with both keys.
  - `test_the_mock_planner_answers_with_blockers_and_caveats`.
  - `test_the_planner_s_lists_are_capped_and_each_item_stays_one_line_of_the_report`, for `blockers`, `caveats` and
    `problems`: 10 items of 300 characters, one line each; blockers give 10 flags, caveats none.
  - `test_the_blockers_and_the_old_problems_together_are_still_capped_at_ten`.
  - `test_a_planner_item_given_in_another_shape_is_still_reported_not_dropped`, for each key.
  - `test_a_planner_item_is_redacted_and_cannot_drive_the_owner_s_terminal`, for each key.
  - `test_the_planner_prompt_separates_blockers_from_caveats_with_one_example_each`. The existing
    `test_no_prompt_uses_boosters_scripted_reasoning_or_effort_wording` covers the new wording too.
- `tests/test_model_check.py`:
  - `test_a_planner_caveat_does_not_fail_a_seed_and_the_seed_lists_it`.
  - `test_a_planner_blocker_fails_a_seed_even_if_the_report_says_ok`, for `plan_blockers` and the old
    `plan_problems`.
  - `test_a_mock_run_of_the_task_has_no_planner_blocker_or_caveat`.
- Tests replaced, because this change deliberately alters what they pinned (the `problems` key and the report's
  `plan_problems`). Each replacement keeps every old check and applies it to the new lists:
  - `test_the_planner_can_report_a_broken_task_and_the_report_shows_it` became
    `test_a_planner_blocker_flags_the_run_and_the_report_keeps_it`. Its `'"problems"' in planner_prompt` check is
    now `'"blockers"'` and `'"caveats"'` in the prompt and `'"problems"'` not in it.
  - `test_the_planner_s_problems_are_capped_and_each_stays_one_line_of_the_report` became the capped test above.
  - `test_a_planner_problem_given_in_another_shape_is_still_reported_not_dropped` became the other-shape test above.
  - `test_a_planner_problem_is_redacted_and_cannot_drive_the_owner_s_terminal` became the redaction test above.
- Mutants: 13 of 13 caught. Each was one edit, run against the planner tests or the model-check tests: old
  `problems` ignored; `problems` left in the plan; the joined blockers not capped; caveats not one-lined; caveats
  flagging the run; blockers not flagging it; caveats not rendered; caveats read from the blockers; MockSim in the
  old shape; the prompt still asking for problems; the model check ignoring blockers; ignoring old `plan_problems`;
  failing on caveats.

## Still open

- The O20 measurement: planner-only probes, 3 seeds on each fixture, about $0.40 (O20). It should show blockers on
  the old fixture and caveats only on the new task. It needs the owner's go-ahead, as any spending does.
- The blocker flag keeps the old wording, "the planner reports a problem with this study: ...". It could say
  "blocker" instead; that would change only the text the owner reads.
