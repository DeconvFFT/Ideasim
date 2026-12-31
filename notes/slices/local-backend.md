# Slice: local-backend

SPEC 4.1 item 4 (`--local`: persona workers on a local OpenAI-compatible server), SPEC 4.4 (privacy), and the
diversity hypothesis ("at least two model families when available"). Files: `src/ideasim/gateway.py` (523 lines
added, 0 removed or changed; existing behaviour untouched) and `tests/test_local_backend.py` (new: 52 test
functions, 121 cases, one of them a strict xfail for a fix in `run.py`, see "Library path" below).

Done-predicate: with workers routed locally, a full mocked run (controls and both judges on) sends every worker
prompt only to a real loopback server, and no persona text reaches the non-local backend: no prompt, no profile, no
answer of any length, in raw, quoted or JSON-escaped form. Evidence comes from the egress guard's log and from
requests recorded on both sides. Also: only loopback addresses are ever connected to (URL policy, resolver tricks,
redirects); a down, hung or misbehaving server fails cleanly; costs and pins are recorded per role and per call.
**Met for the CLI.** One library-level gap remains (`run.run` with `memory_dir` and a local gateway), which the CLI
already refuses; its fix is one check in `run.py`, written out below and pinned by a strict xfail.

## What I built

`LocalBackend(base_url, model, timeout=120, api_key=None, strict_model=True, max_response_bytes=8 MiB,
temperature=None, seed=None)` is a Backend. It sends POST `{base}/chat/completions` using urllib only.
- **Loopback only, at the URL and at every connect.** `loopback_base_url` accepts plain `http` to a loopback IP
  literal or the exact name `localhost`. It refuses everything else before any socket opens: other names,
  `localhost.`, decimal or octal IPs, `0.0.0.0`, `::ffff:10.x`, link-local, credentials in the URL, query or
  fragment, other paths, https, other schemes, bad ports and control characters. Each connection
  (`_LoopbackConnection.connect`) then resolves the host itself and drops every non-loopback address before a
  socket is created. It connects only to the loopback sockaddrs it got, with no second lookup. If none is left it
  raises `NotLoopback`. So a resolver or `/etc/hosts` that maps `localhost` elsewhere gets no packet at all, not even
  a TCP handshake. (The first version checked the peer after the handshake; see "Review round 1".)
- **Nothing in urllib can redirect the prompt.** The opener is built by hand: plain HTTP plus error handling only.
  It has no ProxyHandler, so `http_proxy`/`ALL_PROXY` are ignored (a corporate proxy cannot capture persona text),
  no redirect handler (every 3xx is an error and never a second request, for the chat POST and the preflight GET),
  and no file, ftp or data schemes.
- **Pins are explicit.** The local model id is required and validated. `local`, any PRICES key and any `claude*` id
  are refused, so a local model cannot pose as a cloud pin. A Request pinned to another model is refused before any
  network. A reply whose `model` field names another model is refused (`strict_model=False` for servers that report
  a fixed name).
- **Tokens come from `usage`.** `prompt_tokens`/`completion_tokens` are used and cost is 0. A reply without valid
  usage is an error, not a silent zero, because the token budget could not be enforced.
- **Clean failures, all as `GatewayError`.** Covered: down server ("unreachable", well under 2 s), timeout, HTTP
  status, non-JSON, a reply over the size cap, and a 3xx. Error text is passed through `redact()`, has the API key
  masked, and never contains the prompt.
- `preflight()` calls GET `/models` and checks the pinned model is served. It sends no prompt.
- A leading `<think>…</think>` block (Qwen3 or DeepSeek-R1 on Ollama) is dropped.
- An optional `api_key` is sent as a Bearer header and is never shown in repr or errors. A key with whitespace or
  control characters, which could inject headers, is refused at construction.
- `parse_local("MODEL@URL")` parses the CLI form.

`Route(backend, model)` is one place a role's calls can go. `.local` means the backend is a LocalBackend.

`RoutedGateway(Gateway)` adds two fields: `routes` (role -> LocalBackend or Route, one or more) and `private_roles`.
- Unrouted roles (planner, writer, judge, judge_b, ...) stay on the default backend with their usual pins. What
  they receive in `--local` mode is listed under "What still goes to the cloud with --local".
- **Two or more families:** each persona goes to one route by `sha256(system prompt)`. A persona keeps one family
  across every question, framing and control, because mixing families inside a persona would confound the order
  and wording controls (they compare a persona with itself). `model_for("worker")` returns `"a+b"`.
- **Private roles cannot leak by construction.** A private role must have routes, all of them local, or the
  constructor refuses. `call` has a last-line check too.
- **Persona taint guard.** Text sent to or received from private-role calls is fingerprinted (`PersonaTaint`) and
  scrubbed from every later request to a non-local backend. Two kinds of match, both literal, each raw,
  JSON-escaped, and JSON-escaped twice:
  - *Whole answer values of any length, as quoted tokens* (`"<value>"` becomes `"[persona text withheld: local
    mode]"`). That is how the prompt builders quote answers: report.md writes `- "<text>" (`, the judge
    `json.dumps` each answer. So `Pen and paper.` or `4` is caught where it is quoted, and the same word
    elsewhere is left alone. A value is what `run.py` keeps: the reply itself (kept whole when it is not JSON), or
    `str()` of each value of each JSON object in it (`4` kept as `"4"`, `null` as `"None"`). The objects are read
    by decoding at every `{` and, as well, by `gateway.reply_json`, the parser `plan.extract_json` uses, so the
    taint holds the object the run keeps whatever precedes it. Every parser stops at `gateway.MAX_JSON_DEPTH`
    (100) levels: a deeper reply is not JSON and is kept whole, the same on every Python version. Empty values
    are skipped (`""` is in every JSON document).
  - *Pieces of 16 characters or more* (whole strings, lines and sentences of answers; system-prompt lines; whole
    worker prompts) anywhere, quoted or not. Worker prompts are fingerprinted whole only, never split, because
    their parts (offer, questions) are the cloud's own text.
- **Accounting.** Each call is priced by the model it actually ran on (local: 0). The budget estimate is keyed by
  (role, model), so a free local call cannot hide the cost of the next paid one. Local tokens count toward
  `spent_tokens` and the token budget.
- `by_role()` adds `model`, `local_calls` and a per-model breakdown. Cost-log rows add `local` and, for local
  calls, `endpoint` (and `withheld` when anything was scrubbed). Prompts are never logged.
- `privacy()` reports private roles, every route, and the number of withheld spans per non-local role.
  `preflight()` checks every local route.

## Finding: persona answers left the machine through the judges

With workers local but no guard, persona **answers** still reach the cloud. `judge.py` gives the full-lens judge up
to 40 raw answers, and both judges get `report.md`, which quotes the top objections verbatim. The positive-control
tests show this: `test_without_the_privacy_promise_the_judge_would_see_persona_answers` (MockSim answers) and
`test_without_the_privacy_promise_short_answers_would_reach_both_judges` (answers under 16 characters, including
non-ASCII, an embedded quote, a newline, a backslash, and the non-string values 4, true, null and a list). The
gateway now enforces SPEC 4.4 whatever the prompt builders do. The cost is that in `--local` mode the full-lens
judge sees redacted answers. That is an owner decision (open question 1).

Update 2026-12-15 (owner approved O7 and the P1 fix): the judges' inputs are now built with persona values replaced
at the source (`judge.withhold_persona_text`): every objection quote in the draft report and every sampled answer's
text is the marker before the prompt exists, and `rep["judge"]["withheld"]` counts both. The gateway's scrub stays
as the backstop. Alone it could be beaten by a persona that writes the layout around other quotes (P1: the longer
layout piece was replaced first and took the opening quote of the short answers after it) and it never
fingerprinted an answer of only whitespace (P2). Both are pinned by
`test_a_persona_writing_the_quote_layout_or_answering_in_whitespace_exposes_no_answer`, with a positive control.
In the table below, "spans withheld" for the judges is now counted at the source.

## What still goes to the cloud with --local (and why)

Measured on a `--local` run shaped like the CLI's (no memory; script
`/tmp/claude-0/s/211866069032/scratchpad/lbfix/flows.py`, re-run on the final code with output in
`/tmp/claude-0/s/211866069032/scratchpad/lbfix2/flows.out`). The cloud backend received exactly four requests, in
this order:

| Role | What it gets | Why it must go |
|---|---|---|
| planner (before any worker call) | `PLANNER_SYSTEM`; the idea brief; every offer's text and the names of degraded variants; up to 20 distinct values per grounding column (8 columns in the demo table); the memory block, which is `(none)` under `--local` because the CLI refuses `--memory` | The planner designs the study: segments as filters on grounding columns, the question set and hypotheses. It cannot do that without the brief, the offers and the column values. SPEC 4.4 lists this flow ("the idea brief, relevant seed excerpts and MEMORY.md content"). |
| writer | `{arms, pairwise, claims, controls}` as JSON: means, CIs, n, ranks, score distributions, claim sentences built by local code from those numbers, control pass/fail and numeric details. No answer text (0 spans withheld). | It writes the 2-4 sentence summary from the claims. |
| judge (full lens) | The draft report.md with objection quotes replaced by the marker, plus up to 40 base answers as JSON lines that keep persona id, offer name and question id, with each answer's text replaced by the marker (42 spans withheld in the demo run). | It checks the report for absolute market claims (since O14 code decides the other two checklist items). With answers withheld it judges the report alone (open question 1). |
| judge_b (output-only lens) | The draft report.md with objection quotes replaced by the marker (2 spans). | Second, independent lens on another model. |

Not sent to any cloud role with `--local`: worker prompts, persona system prompts and profiles, persona answers,
seed documents, and MEMORY.md. Persona ids (`<segment slug>-NN`) and segment names do appear in the report. They
are built locally from the planner's own segment names, so they carry nothing the planner did not write.

**Memory and the dream pass.** A run with `--memory` writes every persona answer to `memory/transcripts` (1152
answer events in the reviewer's e2 run), and a later `ideasim dream` sends quoted answers to the cloud `dream` role
(reviewer's e3). The CLI therefore refuses `--local` together with `--memory` (exit 2, nothing written, no model
called). That is `cli.py` lines 61-65, applied by the orchestrator and tested in
`tests/test_cli.py::test_run_local_stops_cleanly_on_a_down_or_non_loopback_server_and_refuses_memory`, which passes.
So under `--local` no seed text or memory text is read, and no answer is kept for a later pass.

### Library path: one check for `run.py` (owner: orchestrator)

`run.run(cfg, gw)` itself does not refuse `memory_dir` with a local gateway. The reviewer's e2 and e3 go this way and
still send seed text and MEMORY.md to the planner, and a stored answer to `dream`. Only the CLI builds a
RoutedGateway today, so this is defence in depth. Exact change in `src/ideasim/run.py`:
```python
from .gateway import Gateway, GatewayError          # was: from .gateway import Gateway

def run(cfg: RunConfig, gw: Gateway) -> RunResult:
    if cfg.memory_dir and getattr(gw, "private_roles", None):  # --local: persona text stays on this machine
        raise GatewayError("this gateway keeps persona text on this machine (--local), but a memory store would keep "
                           "persona answers for later cloud calls (the dream pass quotes them, and the planner reads "
                           "MEMORY.md); run without memory_dir")
    ctx = Context(cfg, gw)
```
Then delete the `xfail` marker on `test_a_local_run_refuses_a_memory_store_through_the_library_too`. Checked on a
scratch copy of `src/` and `tests/`. That test XPASSes, and since it is strict the marker must go. With the marker
removed, `test_local_backend`, `test_run`, `test_cli`, `test_security`, `test_dream`, `test_gateway` and
`test_egress` give 222 passed and 3 xfailed. The 3 xfails are other slices' existing markers. The reviewer's e2 and
e3 then stop with `GatewayError` before anything is written or sent.

## Review round 1: what was wrong and what changed

An independent check (31 mutants, 6 experiments) found three gaps. All three are fixed, and each fix is pinned by
a test that fails on the old code. The first fix pass made these changes but returned no result, so a second pass
re-verified every claim below on the final code. See "Re-verification" at the end of this section.

1. **Answers under 16 characters reached both judges** (L1, L2a). The piece fingerprints skipped them, and the bar
   test's oracle did too (`len(x) >= 16`). With answers `Costs too much!` and `Pen and paper.`, the first reached
   the judge 15 times and judge_b twice, the second the judge 14 times. Fixed by the quoted whole-value fingerprints
   above. New tests:
   - `test_taint_scrubs_whole_answers_of_any_length_where_they_are_quoted` covers report.md quotes, judge JSON
     lines, both re-escaped once more, and a dict keyed by answer text. The same words unquoted are left alone.
   - `test_taint_reads_a_reply_the_way_the_run_does` covers a fenced reply after a stray `{`, a non-JSON reply,
     and an empty value.
   - `test_short_whole_answers_stay_on_this_machine_in_a_full_local_run` is the bar with short answers, checked by
     two oracles built from the server's log. One searches for the distinctive strings *unquoted*, anywhere, raw
     or JSON-escaped, so it does not share the gateway's matching rule. The other checks every whole value as a
     quoted token. Its positive control is the no-promise test named above.
   - Both existing bar tests (one family, two families) gained the whole-value assertion.
   - Red on the pre-fix code: 14 short-answer leaks in the full run; the unit tests fail at
     `assert (0 >= 7)` and on `- "Too dear."` left unscrubbed.
2. **A resolver trick reached a non-loopback host** (L3). `localhost` resolving to this machine's 192.0.2.2 got a
   completed TCP handshake there outside the egress guard. The old check ran after `connect()`. Fixed by resolving
   and filtering before any socket (above). New tests, run inside the egress guard, which records every connect
   attempt:
   - `test_a_name_that_resolves_off_this_machine_gets_no_connection_at_all[chat|preflight]`: `localhost` resolves
     to 203.0.113.7 and 10.0.0.5. The call gets NotLoopback and zero connect attempts.
   - `test_only_the_loopback_addresses_a_name_resolves_to_are_connected`: resolves to 203.0.113.7 then 127.0.0.1.
     Exactly one connect, to 127.0.0.1.
   - Red on the pre-fix code: connects attempted to 203.0.113.7 and 10.0.0.5. The reviewer's e4 against the new
     code: `NotLoopback: localhost resolves to 192.0.2.2, not loopback; no connection was made`, 0 connections
     accepted (was 1).
3. **Redirect refusal was untested beyond 307 on POST** (L3). urllib's handler would follow 301, 302 and 303 on POST
   (as a GET carrying the Bearer key) and every code on GET. `test_no_redirect_is_followed_by_a_chat_call_or_the_
   preflight` runs codes 301, 302, 303, 307 and 308 on both paths, with the Location on a second loopback server so
   a follow would be seen. The behaviour did not change (e5 output identical before and after); the test pins it.
4. **The note did not list cloud flows** (L2b): now the table above. **The dream path** (L2c): closed in the CLI as
   described, plus the library-level check written out for `run.py`.

### Mutation testing (round 2)

Each mutant is a copied `src/` with one defect in `gateway.py`, run through `PYTHONPATH` against
`tests/test_local_backend.py`, so the shared tree was never touched. Harness:
`/tmp/claude-0/s/211866069032/scratchpad/lbfix2/tools/` (`mutants.py`: the reviewer's mutants plus new ones;
`mutants_r0.py`: round-0 mutants the reviewer did not repeat, plus one new one). Output on the final code:
`/tmp/claude-0/s/211866069032/scratchpad/lbfix2/mutants.out` and `mutants_r0.out`. The control gave
`119 passed, 1 xfailed` before the audit-event test was added (now 120 passed, 1 xfailed).

**51 of 51 killed**, each by the test meant for it. The reviewer's 30 that still apply are all killed. The 31st,
the old peer check, no longer exists. The two reviewer survivors are now killed:
- `redirects_followed`: 8 redirect cases (chat 301/302/303, preflight all five).
- `peer_check_removed` is replaced by `dns_filter_removed` (3 DNS tests) and `dns_any_loopback_ok` (the mixed
  test).

Three connect mutants were added in the re-verification pass:
- `second_lookup`: filter, then connect with `socket.create_connection(host)`, which looks the name up again.
  Killed by the mixed-resolution test (a connect to 203.0.113.7 is attempted).
- `connect_timeout_dropped`: killed by the hung-server test.
- `audit_event_dropped`: our `connect` replaces http.client's own, so it re-raises the `http.client.connect`
  audit event (PEP 578) that http.client raises. Hooks that watch HTTP connections then still see each local
  connection. This mutant survived the first run, so
  `test_each_connection_still_raises_the_standard_http_client_audit_event` was added. It is now killed.

New taint mutants, each killed:
- `quoted_off` (3 tests including the short full run).
- `quoted_raw_dropped`, `quoted_ascii_json_dropped`, `non_str_values_skipped` (unit test and short full run).
- `quoted_escaped_forms_dropped`, `quoted_no_strip` (unit test).
- `json_first_to_last_brace` (the old reply parsing), `empty_values_fingerprinted`, `quoted_mark_unquoted` (the
  reply-parsing test).

Round-0 mutants, re-run, each killed by its original test: `think_kept`, `size_cap_ignored`, `key_not_masked`,
`worker_prompt_split`, `names_as_loopback`. A sixth, `no_json_escaped_pieces`, survived the first round-2 run
because the new quoted fingerprints also covered the old test's cases. Nothing then pinned the escaped forms of a
sentence taken from inside a longer answer, and the docstring promised twice-escaped piece forms that the code did
not make. Both are fixed: `_add` makes twice-escaped forms, and
`test_taint_scrubs_a_sentence_of_a_longer_answer_in_every_escaping` kills `no_json_escaped_pieces` and the new
`no_twice_escaped_pieces`.

A first round-2 run had one more survivor, `whole_reply_not_value`. It was an equivalent mutant: the whole reply
also reached the quoted fingerprints through `strings`. I removed that redundancy, so the mutant no longer
applies.

### Re-verification (second pass of round 1)

Every check below ran on the final code. Scratch files are under `/tmp/claude-0/s/211866069032/scratchpad/lbfix2/`.
- `.venv/bin/pytest tests/test_local_backend.py tests/test_gateway.py tests/test_egress.py`: 142 passed,
  1 xfailed (the strict xfail for `run.py`). `git diff --numstat HEAD -- src/ideasim/gateway.py`: 523 added,
  0 removed.
- Red, re-checked: the round-0 `gateway.py` was rebuilt from the reviewer's two one-line mutants of it
  (`lbrev/keep/{peer,redirect}`, each undone), in `round0/`. The current test file against it gives 7 failed and
  113 passed (`round0.out`). The failures are the 3 DNS tests (connects attempted to 203.0.113.7 and 10.0.0.5),
  the 3 new taint unit tests, and the short-answer full run (14 leaks to the judge). The redirect and audit-event
  tests pass there: that behaviour did not change, and those tests pin it.
- I copied the reviewer's six experiments to `exp/`, changing only their temp folder, and kept their output in
  `exp/e*.out`:
  - e1 (answers `Costs too much!` and `Pen and paper.`): no answer in any cloud request (it was 15 + 2 + 14 hits).
    `privacy()`: judge 42 spans withheld, judge_b 2.
  - e4 (`localhost` resolved to this machine's 192.0.2.2, where a server listens): `NotLoopback`, 0 connections
    accepted and 0 bytes received, both outside and inside the egress guard. The reviewer saw 1 connection outside
    the guard.
  - e5: all five redirect codes, on the chat POST and the preflight GET, end in `GatewayError`. The target gets no
    request.
  - e6: every URL accepted names a loopback literal or `localhost`.
  - e2 and e3 call `run.run` with `memory_dir` directly, the library path. They still leak: seed text and
    MEMORY.md reach the planner, and a stored answer reaches `dream`. The CLI refuses this combination. With the
    `run.py` check below applied to a scratch copy (`runfix/`), both stop with `GatewayError` before anything is
    written or sent.
- CLI, by hand: `ideasim run <idea> --local qwen3:8b@http://127.0.0.1:9/v1 --memory DIR` exits 2 with the refusal,
  and DIR is not created. `--local qwen3:8b@http://10.0.0.5:8000/v1` exits 5 ("refusing non-loopback host").
  `pytest tests/test_cli.py -k local`: 2 passed.
- The `run.py` check, on a scratch copy of `src/` and `tests/`: the xfail test XPASSes (strict, so it fails until
  the marker goes). With the marker removed, `test_local_backend`, `test_run`, `test_cli`, `test_security`,
  `test_dream`, `test_gateway` and `test_egress` give 222 passed and 3 xfailed. The 3 xfails are other slices'
  markers.
- Every model call site in `src/` was listed (`grep -n "\.call("`). A run makes only worker, planner, writer, judge
  and judge_b calls. Backtest and dream are separate commands, and `--local` does not apply to them. Only the dream
  pass reads stored answers, and it reads them from the memory store's transcripts, which `--local` never writes.
  `web.py` serves report files on 127.0.0.1 only.
- Full gate, `bash scripts/check.sh` on the shared tree: 518 passed, 4 xfailed, rc 0 (`gate.out`). The xfails are
  this slice's `run.py` marker and three markers from other slices (backtest wiring, web-security x2).

## Red, then green (round 0, kept for the record)

Red (tests written first): `AttributeError: module 'ideasim.gateway' has no attribute 'Route'`. Green:
`97 passed`. The header-injection keys came later: red on the CR-LF, tab and NUL cases, then `101 passed`. The round-0
mutation run killed 20 of 20 mutants. The six of them the reviewer's list did not repeat were re-run against the
current code (see "Mutation testing (round 2)"). Two harness lessons from round 0 still apply:
- `ssr.py` and `controls.py` find `tests/data`, `fixtures` and `models` relative to the package, so a copied `src/`
  needs those symlinked in. Always run an unmutated control.
- socketserver's default listen backlog of 5 drops SYNs under 8 concurrent workers (1 s retransmit each). The test
  server uses a backlog of 128, `TCP_NODELAY` and a 0.05 s poll. Real servers (uvicorn/vLLM, Ollama) have large
  backlogs, so the backend itself needed no change.

## What the bar tests assert

`test_full_local_run_keeps_every_worker_prompt_and_answer_on_this_machine` runs a real loopback server with
MockSim's worker as the model, the cloud side as MockSim behind a recorder, controls and both judges on, inside
`egress.guard(allow_hosts=set(), allow_exec=set())`. It asserts:
- The guard blocked nothing, every lookup and connect was loopback, and there was exactly one `socket.connect` per
  request the server logged, so no other connection happened.
- Every worker call reached the server pinned to the local id: 384 calls, equal to `by_role.worker.calls`.
- The cloud saw only planner, writer, judge and judge_b.
- An independent oracle, built from the server's own log, finds none of these in any cloud request, raw or
  JSON-escaped: whole prompts, system prompts, PROFILE_JSON lines, replies, or answer values. A second oracle checks
  every whole answer value, of any length, as a quoted token.
- The judge's prompt carries the withheld marker, so the judge knows text was withheld rather than silently
  getting less.
- `report.json` has `models.worker == PIN`, worker usd 0, worker tokens equal to the server's usage sums, and cost
  rows with `local`/`endpoint`.

The other run tests cover:
- Short answers (above).
- Two families: personas split disjointly across both servers and every persona was covered. The guard and both
  oracles stay clean, and the cost breakdown per model matches each server's request count.
- Transparency: arms, pairwise, segments, objections, controls, verdicts, claims, summary, status, flags and the
  judge verdict are identical to an all-MockSim run.
- Failures: a down server stops the run at preflight with zero cloud calls. A server that dies mid-run raises
  `GatewayError`: the cloud saw only the planner, no `report.json` was written, and the cost log holds only the
  planner row.

## CLI wiring (applied by the orchestrator in `cli.py`)

`_gateway` builds a `RoutedGateway(private_roles={"worker"}, routes={"worker": [parse_local(s, api_key=key) ...]})`
and calls `preflight()`. The key is `IDEASIM_LOCAL_API_KEY` from `.env`, never argv. `cmd_run` refuses `--local`
with `--memory` (exit 2) and maps `GatewayError` to exit 5. `backend_name` gets `+local`. The `--local` help text
says the flag cannot be combined with `--memory`. This replaces round 1's proposed help text, which claimed "No
persona text leaves the machine" without that condition. Tested in `tests/test_cli.py` (two `run --local` tests,
both passing).

Suggested follow-ups in files outside this slice:
- `run.py`: the library-level check above.
- `run.py`, before `report_mod.finalise(rep)`: `if hasattr(gw, "privacy"): rep["privacy"] = gw.privacy()`.
- `report.py`: add a caveat when `rep.get("privacy", {}).get("private_roles")` is set, for example: "Local mode:
  persona workers ran on {models} on this machine; {n} persona-text spans were withheld from the cloud judges, so
  the full-transcript lens judged with answers redacted."
- `PRICES["local"]` is not used by this slice. The pin is the served model id, priced 0 through its route.

## Limits (stated plainly)

- **Literal matching.** The gateway catches whole answers where quoted (any length) and pieces of 16 or more
  characters anywhere. Not caught: a short answer pasted unquoted, a quote cut mid-sentence, or a paraphrase made
  by local code. No current prompt builder does any of these. The short-answer test searches unquoted, so a builder
  that started pasting short answers bare would fail it.
- **Over-scrubbing.** A short answer equal to a quoted token the cloud's own text uses is withheld there too, for
  example an arm name such as `"a"` or a question id. `privacy()["withheld_spans"]` counts it per role, so it is
  visible. In the demo runs the writer had 0 withheld spans.
- **Library path:** `run.run` with `memory_dir` and a local gateway (above), until the `run.py` check lands.
- The family split is a hash, so it is balanced only in expectation (400 personas: 35 to 65%). With very few
  personas, one family can get all of them; `by_role.worker.models` shows the split.
- `timeout` applies per socket operation, not to the whole call. An unclosed `<think>` block (thinking that runs
  out of `max_tokens`) is not stripped: run Qwen3 with thinking off.
- The DNS tests use a patched `socket.getaddrinfo` inside the egress guard, which records every connect attempt. A
  real listener on a non-loopback local address exists only on some machines. It was checked by hand here with the
  reviewer's e4 (192.0.2.2: 0 connections) and is not in the suite.
- NAT rules on this machine that redirect loopback traffic elsewhere are out of scope; that is an OS firewall
  matter (egress.py says so too).
- Only MockSim answered behind the loopback server (no downloads allowed). Real local-model answer quality, and
  whether a second family helps (M4), are untested.
- `strict_model=True` may reject old llama.cpp builds that report a fixed model name. The CLI has no flag for it.
- `RecordedBackend` cannot wrap a private route, because a private route must be a LocalBackend. Recorded replay of
  local runs would need that.

## Open questions for the owner (batched)

1. In `--local` mode the cloud judges get persona answers redacted (the default I built). Alternatives: route the
   judge locally too (weaker judge), or let answers reach the judge (breaks "no persona text leaves"). Recommended:
   keep redaction and state it in the report caveats.
2. `--local` and `--memory` together are refused today. If you want both, the follow-up (in `run.py`, `memory.py`,
   `dream.py`) is to tag answer events from local runs `local_only` and keep them out of dream model prompts and
   MEMORY.md. Seed excerpts and MEMORY.md would then reach the cloud planner as SPEC 4.4 allows. Recommended: keep
   the refusal until then.
3. Keep `strict_model` on by default? Recommended: yes, since the pin is the point. Add `--local-loose` only if a
   server needs it.

## Integration (12-15): what landed from this note

Done by the integration unit. The open list is `notes/open-items.md` (O7-O10, C8-C10).

- **Library path:** `run.run` raises `GatewayError` at its top when `cfg.memory_dir` is set and the gateway has
  `private_roles`. The change is exactly the one written above. The strict xfail on
  `tests/test_local_backend.py::test_a_local_run_refuses_a_memory_store_through_the_library_too` is deleted; the test
  passes with no assertion changed. Red (`--runxfail` before the change): "DID NOT RAISE GatewayError".
- **Follow-up 2 (privacy in the report) and follow-up 3 (the caveat):** done in `run.py`, not `report.py`. With
  `private_roles`, `rep["privacy"] = gw.privacy()`, and the caveats list gains "Local mode: worker calls ran on
  <models> on this machine, and <n> persona-text spans were withheld from cloud models, so the cloud judges read this
  report with persona answers redacted." The last clause appears only when a judge ran. This answers open question
  1's "state it in the report caveats".
- **Final-check item 3 (losing `private_roles={"worker"}` in cli.py went unnoticed):**
  `tests/test_integration.py::test_run_local_with_controls_and_judges_on_withholds_every_persona_answer_from_the_cloud`
  drives `run --local` through `cli.main` with controls and judges on. It asserts:
  - no answer from `answers.jsonl` appears in any cloud prompt;
  - the judge prompt carries the withheld marker;
  - `privacy.private_roles == ["worker"]`, with withheld judge spans above 0;
  - report.md has the Local mode caveat.
  The mutant `private_roles=set()` fails it: answers reach the cloud judge.
- **Final-check item 4 (three unpinned taint layers):** each layer now has a test. Each drives one private worker
  call through a loopback `FakeOpenAI`, then a cloud call that carries the form:
  - `test_a_line_of_a_persona_system_prompt_is_withheld_from_a_cloud_role` (`add_lines(system)`);
  - `test_a_whole_worker_prompt_is_withheld_but_its_parts_are_the_clouds_own_text` (`add_whole(prompt)`);
  - `test_a_short_answer_quoted_as_json_without_ascii_escapes_is_withheld` (`json.dumps(s, ensure_ascii=False)`,
    with the value `Naïve "no"`).
- **Mutation check** (scratch copies, `integ/spec_i5.json`): 10 of 10 caught. That covers the library refusal
  removed or moved after `Context`, the CLI's `private_roles` dropped, the caveat dropped, and each taint layer
  removed or weakened, including the whole prompt split into lines.
- **Still open:** questions 2 and 3, `RecordedBackend` for private routes, and `PRICES["local"]` (open-items O8,
  O9, C8, C10). `--local` in the backtest is O10.

### Lone surrogates (2026-12-15, fourth check of the problem-channel round)

A worker can write a lone surrogate as a JSON escape. `plan.extract_json` (what `run.py` keeps) and the taint's
`_json_objects` (what `add_answer` fingerprints) both decode through `gateway.no_lone_surrogates`, so both hold the
same U+FFFD text, and the scrub still matches. (Corrected in the fifth round: the gateway replaces lone surrogates in a
prompt before it routes and scrubs, since no fingerprint holds one; after the scrub, raw persona text was missed. The
taint also fingerprints the exact object `gateway.reply_json` gives, which `plan.extract_json` keeps: a fence inside a
JSON string had hidden it from the taint's scan, and the kept answers reached both judges. Test:
`test_answers_the_run_keeps_from_a_fence_inside_a_json_string_stay_on_this_machine`.) Tests: `tests/test_local_backend.py::test_answers_with_a_lone_surrogate_stay_on_this_machine_and_do_not_stop_the_run`
(a mutant that decodes the taint raw leaks) and its positive control.
