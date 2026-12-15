# Slice: the per-request output cap on the claude CLI route (O13, 2026-12-15)

## Answer first

- The owner approved O13: `ClaudeCLIBackend` now passes `req.max_tokens` to the CLI as
  `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, and the child-environment allow-list in `tests/test_security.py` names it.
- Real calls showed a side effect that the recommendation did not foresee. When a reply reaches the cap, the CLI
  asks the model to continue in more turns. It then reports **only the last turn's text**, with `is_error: false`
  and `stop_reason: end_turn`, or gives up with an error naming the cap. Unhandled, the run would score the tail of
  a reply as if it were the whole reply.
- So the backend now treats both signs as a cut-off. If `num_turns > 1` (a reply with no tools takes one turn), or
  the error names the output cap, it returns `stop="max_tokens"` and an empty text, and keeps the usage so the
  tokens are billed. Any other CLI error still raises.
- The same continuation could already happen at the CLI's own default cap before this change. It was rarer, and
  the same guard now covers it.

## Real calls (CLI 2.1.347, `claude-haiku-5-5`, stripped environment as the backend builds it)

Prompt: "Write the numbers from 1 to 300 in words, one per line, nothing else." About 3,100 output tokens.

| `CLAUDE_CODE_MAX_OUTPUT_TOKENS` | Extra flag | `is_error` | `stop_reason` | `num_turns` | Output tokens | `result` |
|---|---|---|---|---|---|---|
| 4000 | none | false | end_turn | 1 | 3,122 | all 300 lines |
| 1800 | none | false | end_turn | 3 | 3,981 | 35 lines: 266 to 300 only |
| 1800 | `--max-turns 1` | false | end_turn | 2 | 2,925 | 113 lines: 188 to 300 only |
| 64 | none | true | stop_sequence | 4 | 256 | "API Error: Claude's response exceeded the 64 output token maximum. ..." |

`--max-turns 1` does not stop the continuation, so the guard reads `num_turns` and does not rely on a flag. The
same runs confirm that the CLI's JSON carries `stop_reason`, which the harness audit had left unconfirmed.
With one earlier one-word call, these probes cost $0.0135 (the CLI's own `total_cost_usd`).

## Tests

- `tests/test_security.py::test_claude_cli_child_caps_its_output_at_the_request_max_tokens` (red before): the child
  gets the request's cap. A cap set in the parent's environment does not leak through.
- `tests/test_harness.py::test_a_cli_reply_continued_past_the_output_cap_is_a_cut_off_and_its_tail_is_not_used`
  (red before). It replays the shapes of the real replies above: a continued tail and a capped error each give `""`,
  are counted as `cut_off`, and their output tokens are billed.
- `tests/test_harness.py::test_a_cli_error_that_is_not_the_output_cap_still_raises`: a pin, so that the new path does
  not swallow other errors.

## Callers that cannot go on without the reply (review fix, 2026-12-15)

The independent review found that turning the CLI's cap error into an empty reply broke two callers that need the
text:
- the planner: `ideasim run` ended as an unexpected `PlanError` (exit 6, with a traceback) where it used to stop with
  exit 5 and name the cap;
- the dream pass: the cut-off showed up as "the drafter reply is not {"proposals": [...]}".

`Gateway.call(..., strict=True)` (and `RoutedGateway.call`) now raises a `GatewayError` that names the cause ("the
planner reply was cut off at its output cap (32000 tokens)", "was a refusal", "was empty") once the reply is billed and
logged. The planner and both dream calls use it; workers, the writer and the judges keep counting incidents, because
the run has a place for each of those outcomes. A continued reply (num_turns > 1) now also stops the planner with
exit 5, where before this change its tail failed to parse (exit 6). The cap pattern also accepts a thousands
separator ("32,000"), which the 64-token probe could not show.

Tests (each red before): `tests/test_cli.py::test_a_planner_reply_cut_off_at_its_output_cap_stops_the_run_and_names_the_cap`
(the CLI gave up, and the CLI continued), `tests/test_dream.py::test_a_dream_reply_cut_off_at_its_output_cap_is_reported_as_cut_off_not_as_malformed`,
`tests/test_harness.py::test_a_strict_call_raises_on_an_unusable_reply_after_billing_and_logging_it` (both gateways,
three kinds) and `::test_a_cli_cap_error_with_a_thousands_separator_is_still_a_cut_off`.

Not yet checked against real calls (the first real run, O15, will show them):
- whether a cap of 32,000 (planner and dream) is above what the CLI or model allows, which would make every such call
  an API error (still raised, since it is not the cap message);
- whether the CLI ever takes more than one turn for a reply that was not cut off (a retried refusal, say), which this
  guard would count as a cut-off.

## What this changes for the owner

A reply that reaches its role's backstop on the claude route is now a counted cut-off with no text, not a silent tail.
The role backstops in `gateway.MAX_TOKENS` leave room for thinking. How often each role hits its backstop is one of the
O15 measurements (share of `cut_off` per role).
