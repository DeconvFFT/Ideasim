# Open items (integration unit, 2026-12-15)

One list of what is still open after the slice, harness and audit units were joined up. Sources:
`notes/slices/backtest.md`, `dream.md`, `local-backend.md`, `web-security.md`, `notes/audit/harness-audit.md`, and
the final checks' problem lines. Each item is either done, with the test that shows it, or open, with who decides and
a recommended answer.

## Answer first

- **M4 and M5 now run end to end through the CLI on the plain mock backend.** The commands are below. The checks
  were run on scratch copies; the mock makes no network call. The probe drops nothing, and the sealed test scores
  once and refuses a second plain run. The dream pass files a pattern, `approve` applies it, MEMORY.md lists it, and
  a second approve is refused (exit 2).
- **No strict xfail is left in `tests/`.** Two markers were deleted because their defects are fixed: the plain-mock
  probe, and the library-level `--local` memory refusal.
- **What is left is mostly yours:** the real backtest set (T4.2), real runs on your subscription (T4.3 and the
  measurements), two statistics choices that depart from SPEC 5.3, three `--local` questions, the TLC jar, and the
  M6 stop.
- **Code items left open are small and none blocks M4 or M5.** Each has a recommendation below.

## How to run M4 and M5 (checked on the mock backend, 2026-12-15)

Swap `--backend mock` for `claude-cli` (or `record:<file>`) only after you decide to spend. Exit codes: 0 ok, 1 gate
closed, 2 usage or refused review action, 5 refused or stopped, 6 an unexpected error (never a closed gate).

```
# M4 (backtest), on a copy of fixtures/backtest/synthetic-v1
ideasim backtest split set                                   # frozen and unchanged; sealed test: not scored yet
ideasim backtest selfcheck --n-pos 20 --n-neg 20             # the gate's power at your planned size; no model
ideasim backtest probe set --backend mock --out out          # "no model named an outcome correctly", rc 0
ideasim backtest evaluate set --backend mock --split dev --out out ...     # gate CLOSED (dev split; synthetic), rc 0
ideasim backtest evaluate set --backend mock --split test --out out ...    # scores the sealed test once, rc 0
ideasim backtest gate out/backtest/set-test --set set        # "ledger recorded this file as scoring attempt 1", rc 1
ideasim backtest evaluate set --split test ...               # refused: already scored, needs --force-reason, rc 5

# M5 (dream)
ideasim ingest --memory mem <seed docs>
ideasim run <idea> --backend mock --memory mem               # twice, with different --seed
ideasim dream --backend mock --memory mem --now <ISO time>   # "waiting for review: pattern-offer-self-serve-..."
ideasim proposals --memory mem --status all
ideasim approve --memory mem <id> --now <ISO time>           # "applied"; MEMORY.md lists the note; a 2nd approve: rc 2
```

Transcripts: `/tmp/claude-0/s/211866069032/scratchpad/integ/smoke/m4.txt` and `m5.txt`. The same flows are tested
through `cli.main` in `tests/test_integration.py` and `tests/test_cli.py`.

## Decisions for the owner

| # | Decision needed | Recommended answer | Why, and what it costs |
|---|---|---|---|
| O1 | **T4.2: the real backtest set.** Build `items.jsonl` (`synthetic: false`, source URLs, an `outcome_definition` per item), probe the candidates, then freeze once. | Aim for the top of SPEC's size range or beyond. Run `backtest selfcheck` at the planned split size first. Back up `SEALED_LEDGER.jsonl` with every copy of the set. Built and probed, 140 items; before freezing, settle the split: 0.2 / 0.2 / 0.6 is recommended if the swarm will be tuned on validation, 0.2 / 0.1 / 0.7 if not (corrected 2026-12-22, crates-frame.md, section 12). | Power is low at realistic sizes. At 20/20, a real AUROC gain of 0.08 passes each gate comparison about 26% of the time. Losing the ledger's tail silently reopens the sealed test (backtest.md, Limits). |
| O2 | **The paired test departs from SPEC 5.3.** It is DeLong with conservative t degrees of freedom, not a paired bootstrap. | Keep DeLong. | The bootstrap broke the gate's 0.1 false-open bound (0.136 at 7/5). DeLong keeps it (0.045-0.055 in the reviewer's world). backtest.md has the tables. |
| O3 | **Gate level: 0.06 per baseline**, against SPEC's 0.1 for validation. | Keep 0.06. | It keeps the false-open rate at or under 0.1. Raising it, or going back to Welch df, buys power and loses the bound. |
| O4 | **T4.3: real backtest runs on your subscription.** | Start with the dev split and `--backend record:<file>`, and set `--budget-usd-total`. The exact commands, rehearsed on 2026-12-22, are in crates-frame.md, section 12: the recording starts as a copy of `probe-record.jsonl`, and the canary is a $1 cap. | About $0.17 an item that way ($0.11 to $0.29), $23 for 140 ($16 to $40); $0.53 to $2.41 an item with the self-checks, and the predictions are the same. The sealed test scores once. A forced re-score cannot open the gate. |
| O5 | **M6 stop.** PLAN.md: "Stop before M6 and ask the owner." | M6 starts only after a real sealed scoring with the gate OPEN, and your go. | The gate is CLOSED on every synthetic set by design. |
| O6 | **TLC for `specs/dream_gate.tla`.** Done 2026-12-15 (owner approved the install). | `python3 scripts/tlc_check.py`: no error with every switch off (42,921 states, as the transliteration), and all 7 mutations caught (`notes/evidence/tlc-dream-gate.txt`). | The jar lives outside the repo, so the gate does not run TLC; run the script after any change to the spec or the dream gate. |
| O7 | **`--local`, question 1: the judges get persona answers redacted** (local-backend.md). | Keep redaction. Done here: the report now says so (see D5). Owner kept it on 2026-12-15, and redaction now happens at the source (P1). | Routing the judge locally is weaker. Sending answers breaks "no persona text leaves the machine". |
| O8 | **`--local`, question 2: `--local` with `--memory`** is refused, in the CLI and now in `run.run` too. | Keep the refusal until answer events from local workers are tagged `local_only` and `dream.py` keeps them out of model prompts and MEMORY.md (C9). | Without that tagging, a later cloud dream pass quotes local answers. |
| O9 | **`--local`, question 3: `strict_model` on by default.** | Yes. Add a `--local-loose` flag only if a server needs it. | The pin is the point. Old llama.cpp builds that report a fixed model name would be refused. |
| O10 | **`--local` in `backtest evaluate`, and the second-family diversity question for M4** (web-security problem 2). | Decide after the first real M4 run. If yes: add a `hybrid_local` predictor that takes local routes, and probe the local model for leakage too. | It changes what M4 measures. It needs a local model installed (an install you approve). Only MockSim has answered behind the loopback server so far. |
| O11 | **Seed-excerpt retrieval** (web-security finding 4). `Context.memory_text` ANDed every word of title and category, so a seed excerpt almost never reached the planner. Done 2026-12-15 (owner approved): any word of title and category except stop words, apostrophe fragments, single characters and bare numbers (review fix), best bm25 match first, same cap (`MemoryStore.search_chunks(..., any_word=True)`). Note for the owner: each excerpt is labelled with its seed document's file name, so file names reach the cloud planner too (older than O11, now more often). Still open: one owner run to see which seed text reaches the cloud planner. | Switch to OR ranked by bm25, keeping the existing cap (4 chunks, 600 characters each, `run.py` `memory_text`). Then one owner run checks which seed text reaches the cloud planner. | SPEC 4.4 allows seed excerpts to reach the planner. More of your seed text would go to the cloud than today, so it is your call. |
| O12 | **Web UI: HTTP Basic with the token as password, as a third channel.** The brief names "Bearer or cookie" (web-security, Design decisions). | Keep it. | It is the only header a browser sends without script. Cross-site reuse is covered by the Sec-Fetch-Site and Origin checks, `Cross-Origin-Resource-Policy: same-origin`, no CORS, and a read-only UI. The note asks reviewers to look hardest here. |
| O13 | **L4: `CLAUDE_CODE_MAX_OUTPUT_TOKENS` in the CLI child environment.** Done 2026-12-15 (owner approved): the child gets the request's cap. Real calls showed the CLI continues a capped reply and returns only its tail as a clean end_turn; that now counts as a cut-off (`notes/slices/gateway-cli-cap.md`). | Add it: `env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(req.max_tokens)` in `ClaudeCLIBackend.__call__`, and the name in the test's allowed set. | It carries no secret. Without it, the Claude route has no per-request output backstop. It widens a pinned allow-list, so it is your call. |
| O14 | **L1: two of the three judge checks are facts of the rendered report** (controls passed, caveats present). Done 2026-12-15 (owner approved): `judge.code_checks` decides both, `rep["judge"]["checks"]` holds them, and each model lens is asked only `no_absolute_market_claims`. A lens's view on the other two is ignored. | Move both to code, and keep the model for `no_absolute_market_claims`. | The checklist is the product's judge spec. Code already flags failed controls (`report.finalise`). |
| O15 | **Measurements that need real calls** (harness audit M1-M4, Step 7, L6, residual risks). M1: effort per role (the `--effort` flag now exists, see D11). M2: share of `cut_off` per role. M3: p99 call time per role. M4: spend against the caps. Step 7: one finding at a time on the dev split. L6: escapes echoed into answers. Also a comparison against a recorded pre-change run, because explicit effort may differ from the CLI's old default. (The CLI's `stop_reason` field was confirmed by real calls on 2026-12-15, `notes/slices/gateway-cli-cap.md`.) M1-M4 now come out of `scripts/model_check.py` without extra work: each cost-log row holds the seconds the call took, and the summary gives per role the efforts that ran, the unusable share, the p99 seconds and the USD, and per seed the share of its cap spent (`notes/model-check.md`). | Batch them into one budgeted measurement session after O4 starts. Record first, compare against a recorded pre-change run, and keep the sealed test sealed. | Each one spends your subscription. |
| O16 | **The playbook diff** (`notes/audit/playbook.diff`). | Drop it. The v2 playbook superseded it (`notes/audit/playbook-audit.md`, first lines). | Re-check against v2 before proposing any finding again. |
| O17 | **The planner rightly flagged the model-check fixture** (first real run, 2026-12-15): no grounding column picked out freelancers, `company_size` 'none' meant students and travellers, the offers were worded unevenly, there were two buyers, and the brief said it was a test fixture. **Option (a) is done:** the model check now runs its own task, `fixtures/ideas/solo-bookkeeping.md` (one buyer, self-employed people in the United States who work alone; offers in one layout of plain facts; the question scoped to the offers as written, or neither), on its own table `fixtures/grounding/solo_bookkeeping_population.csv` (work status, who keeps the books and how, hours, business type, transactions, sales tax; one market). `tests/test_model_check.py` holds those inputs to that. Real planner probes (Opus, three seeds a round): round 1 found 4, 4 and 3 problems, none of the old five; round 2 found 3, 0 and 5, finer each time (no column for a separate business bank account, `income_band` not said to be household or business, neither offer says whether the tax return is filed, filters cannot OR across columns, tax preparers and monthly bookkeepers share one value). I stopped there, as planned: see O20. | Keep the new task. See O20 for the pass rule. | The pocket-bookkeeper fixture stays for the mock tests, which do not read its wording as a study. |
| O18 | **The Claude CLI wrote every input token to the 1-hour prompt cache.** Done 2026-12-16 (owner approved): the CLI child runs with `DISABLE_PROMPT_CACHING=1` (`gateway.ClaudeCLIBackend`, `tests/test_security.py`). Measured on real Haiku calls first: 0 cache writes and about 47% cheaper per call. A recount of the first run (`runs/model-check/real-2026-12-15/seed-0/cost.jsonl`, 2,308 calls) gives $1.86 as logged and $1.57 at plain input; the $1.757 written here before was stale. Caching was almost never read, not never: 88 of 176 identical re-runs in `solo-real-2026-12-15b` read their prompt from it; that run still costs less at plain input ($1.50 against $1.72). `notes/slices/gateway-cli-cap.md`. Still open: the next real run should show 0 cache tokens. | Done. | Subscription usage, not money, on your plan. |
| O19 | **The recording was written without `redact()`.** Done 2026-12-16 (owner approved): `RecordedBackend.record` redacts the reply text before it is kept or written, and a replay shows the redaction (`tests/test_security.py`). The four existing recordings hold nothing `redact()` changes. The live record run still returns the model's own reply, as a plain run does, so if a reply held a secret, that run and its replay would differ in that one place. `notes/slices/record-mode.md` lists the other files under `runs/` that hold reply text unredacted (answers, report, plan segment names). | Done. Whether the other files under `runs/` should be redacted too is open; recommended: no, they are the run's own output under a gitignored folder. | A secret-shaped string in a model's reply would sit in a file on disk. |
| O20 | **A careful real planner nearly always names some problem.** Done 2026-12-16 (owner approved option (d)): the planner returns `blockers`, which flag the run, and `caveats`, which report.md shows under Caveats without flagging it. A reply in the old shape fails closed: each `problems` item becomes a blocker. The model check fails a seed on any blocker (`src/ideasim/plan.py`, `report.py`, `scripts/model_check.py`, `notes/slices/planner-blockers.md`). Measured on real calls the same day, with the rule fixed in advance: the old fixture gave a blocker on all 3 seeds and the model check's task none on any seed (5 to 7 caveats each), $0.40 (`notes/model-check.md`, `scripts/planner_probe.py`). | Done. | Loosens what fails a run, by your decision. |
| O21 | **Which rule decides the framing and order controls.** Done 2026-12-16 (owner approved): both controls use paired tests against an identical re-run (framing: own and competitor, alpha 0.05 split over targets x 2; order: alpha split over targets), as measured in `scripts/control_rules_experiment.py`. This departs from SPEC 4.1 item 6, whose rules are kept in that script for comparison. The run no longer asks five persona resamples (8 fewer worker calls per persona). On the mock: a 0.2 bias is caught 92-100% of the time; honest runs false-alarmed 5-12% over 100 seeds (`notes/control_rules.md`, "Shipped"); over 1,000 seeds a cell it is 5.1-9.7% per control at every persona count, 8.3-9.1% (framing) and 5.6-6.4% (order) at 81 (O22). The "2% at 81" first written here was a low draw. The calibrated flip test was not shipped: it caught a 0.2 order bias only 3-17% of the time. | Done. Open: false alarms above the nominal 5% at every persona count; see O22. | Changing what fails a control changed a gate, by your decision. |
| O22 | **Paired control tests false-alarm above 5%** (O21). Done 2026-12-16; see "O22 in full". | Done. | A gate. |
| O23 | **Should a control fail a run for a shift far smaller than the answer?** Answered 2026-12-17 ("yes, go with both"): t stays the gate, and each failed framing or order test gets a line saying whether its shift could change a conclusion. See "O23 in full". | Done. | Not a gate: pass or fail is unchanged. |

### O22 in full (its row is short so that no line here is over 120 characters)

- **What shipped.** Done 2026-12-16 (owner approved): framing_flip and order_wording now judge each test with the t
  interval of the mean shift, mean +/- t(n-1) sd/sqrt(n), at the same alphas, in place of the percentile bootstrap;
  degraded_variant keeps its bootstrap (`notes/control_rules.md`, "Shipped: the t interval").
- **What was measured.** 2026-12-16 on the mock, 1,000 seeds a cell (`notes/control_rules.md`, "False alarms on
  honest runs, measured again"): 5.1-9.7% per control in all 18 cells (3 ideas, 15/45/81 personas, 2 controls); at
  81 personas framing 8.3-9.1% and order 5.6-6.4%. The earlier "2% at 81" was a low draw (seeds 2000-2059), and the
  excess does not come only from the probe. Main cause: the percentile bootstrap interval is too narrow on few,
  sparse shifts (normal null data, 15 personas: 3.4% against 1.25%). On a null the mock's fixed persona pool cannot
  skew (random signs on each test's own shifts) the bootstrap's rate is 6.1-7.2% per control; a t interval at the
  same alphas gives 2.2-4.8%, and is within 0.2 points of nominal on normal data. Its cost is power at 15 personas:
  it catches a 0.1 bias in 27.5% (framing) and 44.1% (order) of runs, against 44.3% and 59.7%; from 45 personas it
  catches 81.5-99.7% of 0.1 biases and every 0.2 bias. BCa is worse (8.6-13.1% per control). Order rates differ
  between seed blocks more than chance allows (p 0.004-0.014), cause not found. The mock cannot show the real
  model's shift shape, or whether a re-run and a framed ask are exchangeable.
- **Still open.** Measure the shipped code again on the mock over 1,000 seeds a cell; use 45 personas or more where
  small biases matter. Optional: give MockSim a run-seeded draw (off by default) so false-alarm counts over seeds are
  not conditional on one persona pool.
- **Why it was your call.** It changes what fails a control, a gate. Independent of O23.

### O23 in full (its row is short so that no line here is over 120 characters)

**The question.** On the new task the shipped paired rules (O21) failed 2 of 3 real seeds (`notes/model-check.md`, "The
new task after O18 to O21"). One effect repeats: framed as a friend's product, self-serve scores 0.08 to 0.16 lower in
all three seeds. In every seed the self-serve lead is 2.3 to 4.5 times the largest shift, and the ranking never changes.
At about 80 personas the test sees shifts near 0.1, and it would see smaller ones with more personas.

**Measured, 2026-12-16 and 2026-12-17.** Measured 2026-12-16 on the mock and the three saved seeds, nothing shipped
(`notes/control_rules.md`, "Margin rules measured"). An offer's margin is the smallest of half of each clear gap it is
in and its distance from the known-good and known-bad medians; the probe takes the run's smallest. M1 fails a test only
if its interval excludes 0 and its far bound reaches the margin, else it is a caveat; M2 uses the point shift. On a mock
idea with real-run spacing (200 seeds a cell): M1 still caught biases of 0.2 and more in all 200 runs at 45 and 81
personas, and a 0.1 bias in 191 to 198 (shipped 194 to 200); honest false alarms at 81 personas fell from 21 to 11
(framing) and 11 to 1 (order) in 200. M2 caught a 0.1 bias in only 59 to 84. Real seeds: M1 passes seed 0 only, as the
shipped rule does, and turns own framing on self-serve (seeds 1 and 2) into caveats; the order test still fails seed 1
(probe +0.29 against a margin of 0.24) and seed 2 (self-serve, interval to -0.40 against 0.34). M2 passes 2 of 3 but
lets through a shift whose interval reaches the margin. Recommended: M1 if a failed control should mean "this shift
could change a conclusion"; keep the shipped rule if it should mean "bias detected". Shipping M1 needs a caveat field in
report.json and report.md, a margin for a gap that is not clear (today the margin can jump to 1.6), and a new mock
measurement. Measured again with the t interval shipped (2026-12-17, `notes/control_rules.md`, "The t interval on the
mock and the real seeds"): the same 4 real-seed tests fail as before, M1 on t equals M1 on the old intervals in all 18,
and 1 of 3 seeds passes under every rule. M1 is not yet measured on the mock with t.

**Answered 2026-12-17.** The owner said "yes, go with both" to: add a "could this change the ranking" line to each
failed control in the report and keep t as the gate. Shipped on branch o23-line (`notes/control_rules.md`, "The line
under each failed test"; `src/ideasim/impact.py`):

- report.md has one line under each failed framing or order test: the shift, the far end of its interval with the
  level, the size at which the nearest conclusion changes, which conclusion that is, and yes or no. A "no" says the
  control still fails. One sentence under the controls says what a conclusion is. report.json keeps the same answers
  as `control_impact`, outside `controls`.
- A conclusion is what the report states: the ranking (two offers swap at half their gap), whether a gap is clear
  (either way, at half the distance from the nearer end of its 95% interval to 0), and each offer's verdict (its
  distance from the known-good and known-bad medians). So every gap counts, clear or not, at min(|diff|, |lo|, |hi|)
  / 2. This is M1's margin with the two gaps O23 left open: a gap that is not clear, and a clear gap that stops being
  clear. Repair round 1 (2026-12-17) added what the halving implies for the other offer of a pair, which moves as far
  the other way: its verdict, and its gaps to offers that did not move at their full size
  (`notes/evidence/2026-12-17-o23-line-repair-1.txt`). Repair round 2 words each move without a direction its limit
  does not hold: a verdict changes if its offer moves that far toward the median, and a line naming another offer's
  change says that offer can carry a shift as large in either direction (`...-repair-2.txt`).
- The gate is the same as at 0752150 on 64 fresh mock runs and the three real seeds, as saved and with t tests
  (`notes/evidence/2026-12-17-o23-line-differential.txt`, 0 of 70 jobs differ). The writer is sent what it was before;
  the judges read the lines. C24: a strict replay of a run with a failed framing or order test now also stops at the
  judge.
- Real seeds: seed 0 has no line; seed 1 own framing on self-serve "no" (short of done-for-you's verdict at 0.24);
  seed 1 order on the probe "yes"; seed 2 own framing on self-serve "yes" and seed 2 order on self-serve "yes" (both
  reach done-for-you's verdict at 0.13). Seed 2 own framing differs from O23's measured "no": at its far bound, 0.29,
  done-for-you moved down loses its LEAN YES and the lead stops being clear (redone on the saved answers: 95% CI -0.04
  to 0.25), while the ranks swap only at 0.34.
- On the mock the line said "no" for 0 of 358 failed tests over 270 runs (15 to 81 personas, biases 0 to 0.3), and on
  the real seeds for 1 of 4 (C29). Open: C27 to C35.

## Decisions left to code (the next coding unit can take these; none blocks M4 or M5)

| # | Item | Recommended answer | File owner |
|---|---|---|---|
| C1 | **Wiring 2: add `leak_probe` to `gateway.PINNED`** (optional). | Leave it out. The backtest pins the probe per model. Adding it would also make `--effort leak_probe=...` legal, with no caller. | gateway.py |
| C2 | **The backtest ledger after a hard kill.** A SIGKILL in the roughly 0.1 s CPU-only window between `open_sealed` and the first output write counts as a scoring. | Keep it conservative as documented. An fsynced `writing` marker would close the window, but it adds a ledger kind that the CLI's ledger reader (C3) must learn. | backtest.py |
| C3 | **`cli._bt_split` and `cli._bt_gate` read ledger entry kinds directly.** | Add a public `Ledger` helper (`status()`, `scoring_of(sha)`) and have the CLI call it, before any ledger format change. | backtest.py, cli.py |
| C4 | **The round-one 13-mutant backtest check was not re-run after round two.** | Re-run the 11 that still apply (mutants 3 and 4 targeted the replaced bootstrap). The integration unit's 14 new mutants on I1/I2 code were all caught (`integ/mut_i1_i2.txt`). | tests |
| C5 | **MEMORY.md after an approval** is re-rendered after the approval transaction commits. A crash in between leaves MEMORY.md one change behind until the next approval or pass. | Write a `memory_md_dirty` flag in `meta` inside the transaction. Clear it after the render, and re-render at store open when it is set. | dream.py; memory.py (a new method only) |
| C6 | **A mined pattern can quote "[redacted]"** when the owner redacted that line. | Skip redacted lines when mining picks quotes. The gate already holds, because the pattern still waits for approval. | dream.py |
| C7 | **Web finding 3: seed text laundered through worker answers into a promotable `run` note.** | In `MemoryStore.promote`, refuse a `run` or `owner` note whose body or any evidence quote shares a verbatim span of 40 or more characters with a `seed`, `tool` or `web` chunk. Today the owner-review gate is the only stop. | memory.py (changes an existing method, so not this unit's) |
| C8 | **`RecordedBackend` cannot wrap a private route**, so `--local` runs cannot be replayed. | Add a recorded LocalBackend wrapper when O10 is taken up. | gateway.py |
| C9 | **`local_only` tagging** (needed before O8 can be lifted). | Tag answer events from private routes in `run.py`, and filter them out of `dream.py` model prompts and the MEMORY.md renderer. Test it with the reviewer's e2 and e3 flows. | run.py, dream.py, memory.py |
| C10 | **`PRICES["local"]` is unused.** | Leave it. A local pin is priced 0 through its route. | gateway.py |
| C11 | **The egress guard blocks torch's `ldconfig`, `gcc` and `ld` launches** in a fresh process (the neural scorer's import). | Leave it. No test fails, and `assert_guarded` tolerates only blocked `subprocess.Popen`, never a socket or lookup. | egress.py |
| C12 | **Harness flags L2, L3, L5.** L2: the judge's `notes` are asked for and then dropped. L3: planner-written questions reach workers unfenced. L5: an empty system prompt would get the CLI's default. | L2: store `notes` in `rep["judge"]["lenses"]`. L3: measure first (fencing changes every worker prompt). L5: assert a non-empty system prompt in `ClaudeCLIBackend`. | judge.py, run.py, gateway.py |
| C13 | **`wiki-uncapped` is caught only by randomly generated examples** (dream.md, Limits). | Pin one `@example` with a wiki page over its cap, as was done for P3 (D7). | tests |
| C14 | **Web limits:** the timing tests (drip, cap) use 0.8-2.5 s windows; the connection cap counts connections, not clients; two `evaluate` commands started at the same moment could pick the same output folder. | Folder: create it with `mkdir(exist_ok=False)` and retry the suffix. Leave the other two documented. | cli.py, web.py |
| C15 | **Residual risks to watch, no change now:** `--system-prompt-file` is a hidden CLI option and a future CLI could drop it (it would fail loudly); a vLLM server whose `max_model_len` is under the prompt plus 8192 rejects worker calls (lower `MAX_TOKENS["worker"]` for that server); recordings made before efforts were keyed are not replayed (fails loudly); a new reply field compared with fenced input needs `plan.from_data`. | Keep watching. | - |
| C16 | **`rechecks-wrong-notes`** is the one uncaught dream mutant. | Nothing to do. It is equivalent: `_select` picks only active notes (dream.md, D2). | - |
| C17 | **`RunConfig.framing_seeds` is unused since O21** but still goes into the run id. | Remove it at the next change to the run id, so ids change once, with a note. | run.py |
| C18 | **Recordings made before O21 replay only up to the order control's re-runs**: framing's re-run is now draw 1 and order's draw 2. Since O20 the planner's prompt changed too, so an old recording replays only its first call before the run asks the model again. | Nothing to change: start new seeds as new recordings. | gateway.py, controls.py |
| C19 | **`controls_offline.py` took personas in id order.** Done with O22; see "C19 in full". | Done. | scripts |
| C20 | **Blockers keep the old flag text** "the planner reports a problem with this study". | Leave it; the report section says which list an item came from. | report.py |
| C21 | **A worker reply that steps out of the persona is scored as the intent answer.** In seed 2 (2026-12-16) one of 3,648 worker replies was a role refusal ("I can't answer this as if I were a real person...") with stop reason `end_turn`. The gateway does not count it as refused, the run counts it as not JSON (and flags the run), and `Run.ask` still scores its raw text as the intent answer (3.28 here). | Leave a reply that is not JSON out of scoring and out of each paired control (drop that persona from the pair), keep counting it, and test both on the mock with a canned refusal. | run.py, controls.py |
| C22 | **In a git worktree whose `.venv` links to the main checkout's, `scripts/check.sh` tests the main checkout's `src`**, because the editable install imports `ideasim` from there (found by the O22 verifier, 2026-12-16; the two copies were the same, so no result changed). Done 2026-12-16: check.sh puts the checkout's own `src` first on `PYTHONPATH`, ahead of any the caller set, and stops if `ideasim` would still import from anywhere else (`tests/test_check_script.py`). | Have check.sh put the checkout's own `src` first on `PYTHONPATH`, or print which `src` it imports. It changes the gate script, so it lands on its own. | scripts/check.sh |
| C23 | **The scorer's embedding cache makes a run's scores depend on what the process embedded before.** `ssr.py` embeds in padded batches of 32, and which texts share a batch moves the last bits: on the mock, shifts between an empty and a warm cache differ by up to 0.0011 to 0.0018 (found by the O22 measurement, 2026-12-17). Verdicts and signs agreed in all 10,800 tests. It touches multi-run harnesses and perhaps `ideasim serve`, not one `ideasim run`. | Add a test that embeds the same text cold and warm and wants equal bits; then time embedding each text alone (or in a fixed batch) against the batch of 32 and pick. | ssr.py |
| C24 | **A strict replay of real seeds 0 and 2 stops at the writer** (`no recording for role=writer`): replayed scores differ from the recorded run's by up to 0.004, so the writer is shown other numbers and its request key changes. Not O22: the code before O22 misses too. Ruled out: torch threads, redactions, library versions. Until fixed, the model check's own comparison of controls cannot run on a replay. | Test C23 as the cause first (it is the only candidate left); if it is, the C23 fix closes this. | ssr.py, gateway.py |
| C25 | **`scripts/control_o22.py collect` could not run**: `_ideas` was defined twice and the second shadowed the first. Done 2026-12-17: the renderer's is `_ideas_in`, and `tests/test_redefinition.py` refuses a function or class name defined twice in one module or class body in `src/`, `scripts/` or `tests/` (it failed on this file first; nothing else had one). A 3-job `collect` that failed with a TypeError before now writes its 3 rows. | Done. | scripts |
| C26 | **Fixed 2026-12-21.** `judge.trace` blocked a report whose finding has a negative interval bound ("claim C2 number 0.02 is not in its evidence"): `_nums` reads numbers without their sign and `_evidence_numbers` gave a pairwise interval's bounds only with theirs. Such a finding comes with any gap that is not clear, so close offers were blocked. Repro: `notes/evidence/2026-12-17-c26-repro.txt`. | Both are now read without the sign (`tests/test_judge.py`, the report whose gap may be zero; seen red first). | judge.py |
| C27 | **The O23 line treats a test's shift as the same for every persona.** Opposite shifts of s then move a gap's 95% interval by exactly 2s. A real framing or order effect varies by persona, which also widens the paired interval, so a clear gap could stop being clear at a smaller mean shift than \|lo\|/2. **Measured 2026-12-18 by the line's last verifier** (`notes/evidence/2026-12-18-o23-c27-persona-shift.txt`): real seed 1's only "no" (own framing, far bound 0.2153) holds for a constant shift (the lead stops being clear at 0.2676) but not for that seed's own per-persona shift scaled to the same mean (it stops at 0.1879; at 0.2153 the interval is -0.0879 to 0.5389). On a 3-arm mock fixture, 6 of 7 "no" lines checked fall the same way and 1 sits on its far bound. Under the measured shift itself (not scaled) nothing changes. So a "no" is safe only under the constant-shift reading. | Owner's call: keep the constant reading and say so in the line, or decide each answer by redoing report.build on the saved answers with each persona's own shift scaled to the far bound (the verifier's method), which needs the per-persona shifts in the report. | impact.py |
| C28 | **The O23 line takes the two-sided reading**: it halves each pair's distance, as if the other offer could move as far as the tested one the other way (why: `notes/control_rules.md`, "The line under each failed test"). The one-sided reading (only the tested offer moves) doubles each pair limit, drops the other offer's verdict, and would turn some "yes" into "no". Covered by neither: an untested offer with a larger opposite shift than the tested one, and, with three or more offers, two untested offers moving opposite ways at once (their gap moves by twice the shift; the line counts it at its full size). | Measure: on the mock, plant a bias on one offer only and on two offers in opposite directions; for each reading count how often its answer matches whether a statement changed when report.build is redone on the shifted scores. Print the one-sided answer beside each line in `control_impact.py real`. | scripts |
| C29 | **How often the O23 line says "no".** Mock, 2026-12-17 (`notes/evidence/2026-12-17-o23-line-no-share.txt`): 0 of 358 failed tests, over 270 runs at 15, 45 and 81 personas, honest and with framing or order biases of 0.05 to 0.3: a failed interval (median 0.25 to 0.81 wide) is wider than the nearest limit (about 0.22, where the lead stops being clear), and its far bound is at least its width. On the real seeds, 1 of 4. | Measure at real scale: rerun `control_impact.py sweep` on a mock idea whose failed intervals and gaps match the real seeds', and count "no" over real runs as they come in (`control_impact.py real`). | scripts |
| C30 | **The O23 line does not count arm-level or segment statements.** report.md also states each offer's mean and 95% CI (claim C1) and the segment leads (low confidence); a shift moves those too. | Measure: extend the saved-answer check in `control_impact.py real` to redo the arm intervals and segment means with the shift, and count how often one of them changes before the line's nearest limit. | impact.py |
| C31 | **The writer's summary can contradict the controls.** Real seed 1 (saved answers, re-rendered): "One of the run's quality checks did not pass ... it flagged a framing effect on a reference offer", while two controls failed and the framing one failed on self-serve, not the reference offer. Older than the O23 work: the writer is sent what it was sent before (`tests/test_report_impact.py`), so this is the writer's own paraphrase. Found by the copy audit, round 3 (`notes/evidence/2026-12-18-o23-line-copy-r3-audit.txt`, finding 1). | A check that the writer's prose names the same failed controls and offers as report.json (judge criterion or code check), shown failing on real seed 1 first. Its own change: it can move the judge's result and the run's status. | report.py, judge.py |
| C32 | **The O23 line's copy stopped at the 3-round rule with the audit still open.** Round 3 passed its verifier (decisions identical on 70 jobs, every move checked, answer first and nested under its failed test, no frozen test edited) and is merged. Each fresh audit raised new findings (13, 13, 15). Round 3's eight high or medium, in `notes/evidence/2026-12-18-o23-line-copy-r3-audit.txt`: C31; the answer sits under 9 to 12 lines of per-arm figures at 390 px (round 2 put it first on the row and its verifier failed it for not being nested, so the brief and the audit asked for opposite layouts); flags carry no numbers or names; flag and "Failed checks" say the same thing twice; internal ids (`framing_flip`, `ref:probe/probe-1`, a frozen test pins the second); a "too small" line hides a 0.02 near miss; the order line points to the framing line for its sizes; three names for one state in a mock run. | Owner's call on the layout (answer as the row's first line with the figures below it, or nested as now) and on whether flags carry numbers; then one round against a brief that names that layout. | report.py, impact.py |
| C33 | **The judge's order check catches 40 of 100 false orderings, and some true sentences could trip it.** Measured 2026-12-22 by a reviewer who wrote 266 sentences before reading the code: 0 of 166 true sentences blocked (95% interval 0 to 2.3%), 40 of 100 false ones caught (31 to 50%); the authors' own list gave 82 of 94, which is too kind. Sentences aimed at weak spots do get blocked while true: "If your real test shows the opposite (done-for-you ahead of self-serve), go with the real test", "Starter Plan led by just 0.07". Its reading rules have been through three rounds, so work on them stopped here (the 3-round rule). | Owner: keep it as it is (recommended, since the two model judges read every summary too and the writer gets one chance to rephrase), or drop it and leave false orderings to the model judges. | judge.py |
| C34 | **The code's check for market claims misses 3 in 10 false sentences, and blocks true ones that put "how many people will buy" the wrong way.** Measured 2026-12-22 on 240 sentences by two writers who had not seen the code (`notes/evidence/2026-12-22-judge-fresh-sentences.txt`): it catches 84 of 120 false ones and blocks 44 of 120 true ones. What it misses says a share without "will buy": "Expect one in four freelancers to sign up", "A 40% take-up is realistic". What it blocks wrongly is mostly "Only a real test can show how many people will buy". Three tries at a looser rule let plain false answers through, so the strict wording stands and work on these word rules stopped (the 3-round rule). A wrong block costs one more writer call (about $0.02), and the run's report only if the second summary is blocked too. In the five real runs the writer made no such claim and none of its summaries is blocked. Two model judges also read every summary, but how many of these sentences they catch has never been measured. | Measure the two model judges on the 36 false sentences that pass and on 36 true ones, each placed in a real report: $4 to $8 at list price (a judge pair cost $0.05 to $0.11 a report in the real runs). If they catch nearly all, the word rules can stay as a cheap first filter, or go. Needs the owner's yes. | judge.py |
| C35 | **Small gaps left by the recording and sealed-test round** (2026-12-22, none loses a paid reply or a result): the ledger's moved-file check, the whole-run hold in `scripts/planner_probe.py` and three smaller guards have no test (each was taken out and nothing failed); a recording copied without its final newline drops its last reply without a word, and that reply is paid for again (copy it with `cp`); a kill in the instant between marking the sealed attempt as begun and opening its first result file uses the attempt up although nothing was written. | Tests for the first two when that code is next touched; print a line when a last reply is dropped. The third errs on the safe side: leave it. | backtest.py, gateway.py, disk.py |

### C19 in full (its row is short so that no line here is over 120 characters)

**`scripts/controls_offline.py` took personas in id order**, so its bootstrap intervals differed from report.json's,
by more than the last digits (up to 0.05 on a bound in a mock run). Done 2026-12-16 with O22: it calls
`controls.shift_test`, and the t interval does not depend on persona order (exact sums), so on 120 mock runs every
shift, bound, level and verdict matched report.json (`tests/test_controls_offline.py`). Left: answers.jsonl keeps
scores to 6 decimals, so a bound within about 1e-6 of a rounding edge could still differ in its 4th decimal (none of
3,600 fields did).

## Closed in the round after M4 and M5 (2026-12-15)

Three units, each with an independent check. Evidence is in the named notes.

| Item | What changed | Where the evidence is |
|---|---|---|
| C3 | `Ledger.status()` and `Ledger.scoring_of()` are the public way to read the ledger; `cli` `split` and `gate --set` use them and read no entry kinds. | `notes/slices/backtest.md`, "Backtest-cli unit (12-15)" |
| C4 | Round-one mutants re-run: 10 of the 11 that apply were caught at once. Mutant 8 survived and now has a test. | same |
| C14, folder part | `evaluate` and `probe` claim their output folder with an atomic mkdir and retry the suffix; an empty folder is removed if the command fails. The timing windows and per-connection cap stay as documented. | same |
| Ledger-head gap | The forced re-score test checks the head that the second scoring chained to, on disk too. | same |
| C5 | MEMORY.md is marked dirty inside the approval transaction and re-rendered at store open when the mark is set. | `notes/slices/dream.md` |
| C6 | Mining never quotes a redacted line. | same |
| C7 | `MemoryStore.promote` refuses a `run` or `owner` note that shares a verbatim span of 40 or more characters with a seed, tool or web chunk (39 passes, 40 is refused). | same |
| C13 | `wiki-uncapped` is pinned by an `@example`. | same |
| C12 L2, L5 | The judge lenses' `notes` are kept in `rep["judge"]["lenses"]`. `ClaudeCLIBackend` refuses an empty system prompt, so no role can fall back to Claude Code's default prompt. Every call site in `src/` passes a system prompt. | `notes/audit/harness-audit.md` |
| F12 (billing classes) | Usage is logged and priced per billing class: uncached input, cache reads, 5-minute and 1-hour cache writes, output. The rates come from the claude-api reference bundled with CLI 2.1.339 and were rechecked against its `models.md` and `prompt-caching.md`. The backtest's shared dollar cap now uses those rates too. Before, it counted a 1M-token cache read on Opus as $4.00 instead of $0.20 and undercounted cache writes. `report.md`'s cost table shows the cache columns. | `notes/audit/harness-audit.md`, F12 and "Changes another owner applies"; `tests/test_backtest.py::test_the_shared_cap_prices_*`, `tests/test_harness.py::test_the_report_s_cost_table_shows_the_cache_classes` |

Gate on the committed tree: `bash scripts/check.sh` gave `677 passed`, exit 0, with nothing skipped and no xfail.
`scripts/smoke_cli.sh` exited 0 with all 15 steps as expected; the transcript is
`notes/evidence/2026-12-15-m4-m5-cli-smoke.txt`. An independent check confirmed each integration fix fails without
its change and that the price table matches the bundled reference.

Still open from this round:
- C12 L3: fencing planner-written questions. Measure it first, because it changes every worker prompt.
- C14's timing windows and its per-connection (not per-client) cap, as documented.

## Closed in the problem-channel round (2026-12-15)

| Item | What changed | Test (failed before the change, unless marked as a pin) |
|---|---|---|
| Harness audit item 5 | The backtest's `_cost` sums cache reads and writes per role; `metrics.md` shows them | `tests/test_backtest.py::test_the_per_role_cost_summary_shows_cache_reads_and_writes_and_reads_old_rows_as_zero`, `::test_e2e_metrics_show_the_cache_classes_by_role_and_which_items_a_probe_model_reported` |
| Harness audit item 6 (F7) | The dream drafter can report `problems`; each becomes one redacted, capped warning, shown in `ideasim dream` and kept in `dream_runs` | `tests/test_dream.py::test_each_drafter_problem_becomes_one_warning_line_and_a_reply_without_the_key_gives_none` and 9 more (`notes/slices/dream.md`, "Round 10") |
| Harness audit item 7 (F7) | The leak probe can report `problems` with an item; they go to `leakage.jsonl`, `metrics.json`/`metrics.md`, and the `backtest probe` printout | `tests/test_backtest.py::test_a_probe_problem_in_another_shape_is_kept_not_dropped`, `::test_the_probe_command_prints_each_problem_a_probe_model_reports` and more |
| `paired_spearman` pairing | Pinned: both predictors are resampled with one index | `tests/test_backtest.py::test_paired_spearman_resamples_both_predictors_with_one_index` (pin; a mutant shown) |
| Events cut for the model (dream limit) | Events cut at `EVENT_CHARS` carry `"event_cut": true` for the drafter and the judge, and the drafter's prompt says so | `tests/test_dream.py::test_an_event_shown_cut_is_marked_so_the_models_can_tell_the_cut_from_the_data` |
| Terminal control characters in model text | `gateway.one_line` shows C0/C1 and bidi control characters as U+FFFD before redacting and cutting; used by the dream pass and the probe's problems | `tests/test_gateway.py::test_one_line_text_cannot_drive_the_owner_s_terminal_and_is_redacted_before_the_cut`, `tests/test_dream.py::test_a_drafter_problem_cannot_drive_the_owner_s_terminal` |
| Check gaps | Pins for keeping every problem, summing (not assigning) cache tokens, and dropping blanks before the cap | `tests/test_backtest.py::test_probe_problems_lists_every_problem_of_every_answer_by_item_then_model` and the cases added to the two tests above (pins) |
| Second check (integration) | Model text reaching the terminal is filtered everywhere the check found it: probe evidence, planner problems (now redacted too), judge lens notes, report.md (`report.render_md`) and `ideasim report`. One shared reader handles every model's problem list (`gateway.one_line_items`). The dream pass shows a quote past the cut inside a window around it, marks missing events, and both dream prompts state these marks as facts | `tests/test_gateway.py` (every Cc and Cf character, `printable`, `one_line_items`), `tests/test_backtest.py::test_probe_evidence_is_one_line_that_cannot_drive_the_owner_s_terminal`, `tests/test_harness.py::test_a_planner_problem_is_redacted_and_cannot_drive_the_owner_s_terminal`, `::test_report_md_holds_no_control_or_format_character_but_newlines_and_tabs` (replaced in the third check, below), `tests/test_cli.py::test_cli_report_prints_no_control_character_from_an_older_report_file`, `tests/test_dream.py::test_a_quote_past_the_cut_is_shown_inside_the_window_around_it` and more |
| Third check: `--local` leak (must fix) | Round 2 filtered `report.render_md`, which the judges read. The `--local` scrub matches persona text in its raw forms, so an answer holding a format character reached both cloud judges as U+FFFD text. `render_md` is raw again; only the file (`run.py`) and `ideasim report` go through `printable` | `tests/test_local_backend.py::test_answers_with_format_characters_stay_on_this_machine_in_any_form` (failed on 56a2be9), positive control `::test_without_the_privacy_promise_answers_with_format_characters_would_reach_both_judges`; `tests/test_harness.py::test_report_md_on_disk_holds_no_control_character_and_the_judges_read_the_render_unchanged` replaces the round-2 render test: the same property, now checked on the file, plus judge_b reading the raw text |
| Third check: key cut by the dream window (must fix) | `dream._shown` redacts the whole event (and the quote) before it cuts the window, so a key that straddles either edge is redacted whole. The boundary (a quote ending exactly at character 600 stays in the first part) was already right on 56a2be9: its test is a pin, which catches a `>=` mutant | `tests/test_dream.py::test_a_key_that_straddles_either_edge_of_what_is_shown_is_redacted_whole` (failed on 56a2be9), `::test_a_quote_ending_exactly_at_the_cut_is_shown_in_the_first_part` (pin) |
| Third check: lone surrogates (should fix) | Cs joins the replaced categories, so `one_line` and `printable` output can always be printed and stored. This fixed the planner-problems path only; the fourth check found the persona-answer path still open (next rows) | `tests/test_gateway.py::test_a_lone_surrogate_from_a_json_escape_is_shown_as_u_fffd_so_printing_and_storing_it_cannot_fail` |
| Third check: over-replacement (note) | Soft hyphen, ZWNJ and ZWJ are kept (`gateway.KEPT_FORMAT`): they cannot move the cursor or reorder text, and replacing them broke emoji sequences and Persian words. Changed assertion, recorded here: the gateway tests' unsafe set is Cc, Cf and Cs minus these three; bidi controls are still replaced | `tests/test_gateway.py` (the kept characters survive; every other Cc/Cf/Cs character is replaced) |
| Third check: other notes | Probe evidence of any JSON shape is kept (`None` gives "", other values JSON); a dream `GatewayError` is one redacted line in the summary; docstrings for `_shown`, `printable` and `one_line_items` say what they do | `tests/test_backtest.py` (evidence shapes), `tests/test_dream.py::test_a_gateway_error_in_a_pass_is_one_line_in_the_summary` |
| Fourth check: lone surrogates in a default run (must fix) | A worker that writes `\ud83d` with no pair in its JSON made the default `ideasim run` (judges on) exit 6: the neural scorer's tokenizer and each judge call's cost-row hash cannot take a lone surrogate. Every model reply's JSON is now decoded through `gateway.no_lone_surrogates` (`plan.extract_json`, and the `--local` taint's `_json_objects`, so both keep the same U+FFFD text), and the gateway replaces lone surrogates in each prompt and each reply. A valid pair stays one character. (Corrected in the fifth round: the walk recursed, and normalising ran after the `--local` scrub.) | `tests/test_harness.py::test_a_lone_surrogate_in_a_persona_answer_does_not_stop_a_default_run`, `tests/test_gateway.py::test_a_lone_surrogate_a_model_writes_as_a_json_escape_is_u_fffd_once_decoded_and_a_valid_pair_is_kept`, `::test_a_lone_surrogate_in_a_prompt_or_a_reply_cannot_stop_a_call`, `tests/test_local_backend.py::test_without_the_privacy_promise_answers_with_a_lone_surrogate_would_reach_both_judges_as_u_fffd` (each failed before the change); `::test_answers_with_a_lone_surrogate_stay_on_this_machine_and_do_not_stop_the_run` (pin: fails if the taint decodes differently from the run) |
| Fourth check: mining quoted part of a key (should fix) | A mined quote is a line's first 100 characters, checked against the stored line, so it cannot be redacted. A key crossing character 100 left a part too short to match. Mining now skips a line that holds a key anywhere, as it skips a line the owner redacted | `tests/test_dream.py::test_a_mined_pattern_never_quotes_a_line_holding_a_key_even_where_the_quote_cuts_through_it` (failed before the change) |
| Fourth check: test gaps (should fix, note) | Pins: a quote holding a key is searched for in the redacted event, and the window is centred by the redacted quote's length; an item of only kept format characters has nothing visible | `tests/test_dream.py::test_a_quote_holding_a_key_is_found_in_the_redacted_event_and_the_window_is_centred_on_it`, `tests/test_gateway.py::test_an_item_of_only_kept_format_characters_has_nothing_visible_and_is_skipped` (pins; 12 of 12 mutants of the round's code caught) |
| Fifth check: a regression from the fourth round (must fix) | `no_lone_surrogates` recursed, so a valid reply nested past about 1,000 levels (json reads 9,998, in a worker thread too) stopped the run with RecursionError, where 9bde18b parsed it. The walk now uses an explicit stack and changes json's fresh lists and dicts in place. A reply deeper than json reads is "not JSON" (`PlanError`) to every parser, and `_json_objects` skips it | `tests/test_gateway.py::test_lone_surrogates_are_replaced_at_any_depth_json_can_decode_and_a_deeper_reply_is_not_json`, `tests/test_harness.py::test_model_text_that_once_stopped_a_default_run_does_not[deep_worker_json]` (both failed before the change) |
| Fifth check: `--local` taint missed a fenced object (should fix; older than this round) | `plan.extract_json` keeps a fenced block wherever its regex finds one, even inside a JSON string, while the taint decoded from each `{` and skipped past it: the kept answers reached both cloud judges. Both now use `gateway.reply_json`, and the taint fingerprints that object as well as every object it finds | `tests/test_local_backend.py::test_answers_the_run_keeps_from_a_fence_inside_a_json_string_stay_on_this_machine` (failed on f4ae138, 9bde18b and 56a2be9) |
| Fifth check: normalise before the scrub and the route (should fix) | `RoutedGateway.call` replaces lone surrogates first: the fingerprints hold none, so raw persona text in a later cloud prompt is now matched, and a role with several routes hashes the text it sends | `tests/test_local_backend.py::test_a_persona_reply_with_a_raw_lone_surrogate_is_withheld_from_a_cloud_prompt_in_either_form` (also pins `add_answer(text)`, a survivor before), `tests/test_gateway.py::test_a_lone_surrogate_in_a_system_prompt_cannot_stop_a_call_with_several_routes` (both failed before the change) |
| Fifth check: notes | A surrogate pair held as two code points (a decoder that passes surrogates through) is joined, not split into two U+FFFD. Stored transcript lines are read through `no_lone_surrogates` (`MemoryStore.read_event`/`events`, the dream pass's loader), so an older store or a hand edit cannot stop a pass. `mine_patterns`' docstring says key lines are passed over. Run-level pins for a planner question and a writer reply with a lone surrogate | `tests/test_gateway.py::test_a_surrogate_pair_held_as_two_code_points_is_joined_and_only_a_lone_one_becomes_u_fffd`, `tests/test_dream.py::test_a_stored_line_with_a_lone_surrogate_cannot_stop_the_pass` (both failed before), `tests/test_harness.py::test_model_text_that_once_stopped_a_default_run_does_not[planner_question, writer_text]` (pins). 12 of 12 mutants of the round's code caught |
| Final check: what the fifth round added | `_json_objects` stops at a reply nested deeper than json reads instead of retrying from each `{` inside it (each try cost about 10,000 levels: 13 minutes for one `--local` run). (Its stated reason, "the reply is kept and fingerprinted whole", was wrong for a too-deep part followed by a fence; superseded by the depth cap, next row.) `plan.extract_json` turns any json `ValueError` into `PlanError`, as its docstring says: a number over 4,300 digits had stopped a run (older than the round) | `tests/test_gateway.py::test_a_reply_nested_deeper_than_json_reads_is_scanned_once_not_once_per_brace`, `::test_a_reply_json_cannot_read_for_any_reason_is_not_json_to_every_parser` (both failed before the change) |
| Last diff check: one depth for every parser (must fix) | On Python 3.11, which `pyproject.toml` allows, json's nesting limit counts call frames. The taint parsed a reply one frame deeper than `run.py`, so at one exact depth the run kept a fenced object that the taint could not read, and its answers reached both judges (the scan had covered that case until it stopped at the first over-deep part). `gateway.MAX_JSON_DEPTH` (100) now caps `reply_json` and the scan, far below json's limit on every supported version, so every parser reads a reply the same way. `add_answer` always fingerprints `reply_json`'s object (back to about 1.4x the scan's cost: about 0.15 s per 1,000 worker calls). Changed assertion, recorded here: my fifth-round depth test expected a 3,000-deep reply to parse; past the cap it is now not JSON | `tests/test_gateway.py::test_every_reply_parser_reads_up_to_max_json_depth_and_none_reads_deeper`, `::test_lone_surrogates_are_replaced_at_any_depth_and_a_reply_deeper_than_the_cap_is_not_json` (both failed before), `::test_the_taint_fingerprints_the_object_a_parser_keeps_whatever_comes_before_it` (pin). On 3.11 the reviewer's case leaked 6 values on 146a9b6 and none with the cap (`notes/evidence/py311-depth-check.md`). 6 of 6 mutants caught |

Gate after the second check's fixes: `bash scripts/check.sh` gave 753 passed, exit 0, with no skip or xfail.
Gate after the third check's fixes: 759 passed, exit 0, with no skip or xfail. After the fourth: 767 passed, exit 0. After the fifth: 776 passed. After the final check's fixes: 778 passed, exit 0, with no skip or xfail.
`bash scripts/smoke_cli.sh` on an empty folder: every step exited as expected.

Open after the final check (older than this work; found by the last reviewers, not fixed, by the stopping rule I set):
- **P1, `--local` privacy. Done 2026-12-15 (owner approved): persona values are replaced at the source in the
  judges' inputs (`judge.withhold_persona_text`); the scrub is the backstop.** The scrub replaces fingerprints longest first, and a long
  piece is replaced by the bare mark. A persona string that matches the text around another answer's quote (the
  judge's answer lines, or report.md's objection layout) takes that quote's opening mark with it, and short answers
  to the same question then reach the judges in the clear. One persona's reply can expose others'. It needs a
  persona to write the layout on purpose or by echo. Recommended: build the judges' and the writer's inputs with
  persona values replaced at the source under `--local`, and keep the scrub as a backstop. That changes what the
  judges read, so it goes with O7.
- **P2, `--local` privacy (note). Done with P1.** An answer made only of whitespace (tabs, U+2002, U+3000 and the like) is never
  fingerprinted, so a whitespace pattern can carry information to the cloud judge. P1's fix covers it.
- **Code, small. Done 2026-12-15: `read_event` returns None for such a line.** `MemoryStore.read_event` raises `RecursionError` on a hand-edited line nested deeper than json
  reads, so `evidence_ok` raises where the dream pass now reads the line as damaged. Return None for such a line.
- (Closed by the depth cap: with `ulimit -s unlimited`, `str()` of a kept answer nested about 8,500 deep ended the
  process. A reply past 100 levels is now kept whole, as text.)

Left as limits (recorded, not changed):
- A probe reply with an invalid `knows` or `outcome` loses its problems, because it parses to `None`, as an
  unparseable answer.
- MEMORY.md and `notes/` export lines are approved note bodies, written to files that agents read. They are not run
  through `one_line`. The owner reviews each body first, and `describe()` now shows any control or format character
  as U+FFFD.
- A `GatewayError` message (the CLI's stderr or result text) is printed by `stopped: ...` as it is. It is the CLI's
  own text, not normally model text.
- `_check_key` does not re-check dream notes promoted before the quote window: their quotes were checked against
  the full event then, as now, so nothing promoted is unchecked; only what the judge was shown differs.
- A quote longer than the 600-character window is shown from its start; the prompts do not say the rest is cut off.
- A quote that starts or ends inside a key redacts differently from its event, so `_shown` does not find it and shows
  the first 600 characters. Only a quote that checks against the raw event can do this (the drafter sees redacted
  text, and mining now skips lines with keys), so it is rare; mapping raw to redacted positions would cover it.
- The dream pass's budget-error line is the gateway's own text; no test pins that it goes through `one_line`.
- A waiting pattern proposal filed before mining skipped key lines, whose only quotable lines hold keys, now fails
  approval with "the pattern no longer holds as written". Blocking it is right; the reason is imprecise.

## Done in this unit (with the test that shows it)

| # | Item (source) | Test |
|---|---|---|
| D1 | MockSim answers `leak_probe` (backtest wiring 1). The strict xfail on the plain-mock probe is deleted. | `tests/test_integration.py::test_mocksim_answers_the_leak_probe_without_claiming_to_know_any_outcome`, `::test_backtest_probe_and_evaluate_run_end_to_end_on_the_plain_mock_backend`, `tests/test_cli.py::test_backtest_probe_on_the_plain_mock_backend` (marker deleted) |
| D2 | A real set's first sealed scoring whose gate is closed by construction is refused before the ledger opens: `selfcheck_worlds=0`, or the predictors leave out the hybrid or a gate baseline. Also refused: `selfcheck_fpr_worlds < 1` while the self-check runs (it divided by zero). | `test_a_first_sealed_scoring_whose_gate_is_closed_by_construction_is_refused_before_the_ledger_opens[5 cases]`, `test_once_the_sealed_test_is_spent_a_forced_rescore_is_not_refused_for_a_closed_gate`, `test_the_cli_refuses_a_sealed_scoring_with_the_selfcheck_off_before_any_model_call`, `test_a_selfcheck_with_no_false_positive_worlds_is_refused_before_any_model_call` |
| D3 | Final-check nits B3 and B2: metrics record the ledger head, and the self-check gets the scored split's own predictions. | `test_metrics_record_the_ledger_head_that_the_scoring_chained_to`, `test_evaluate_gives_the_selfcheck_the_scored_splits_own_predictions` |
| D4 | `run.run` refuses `memory_dir` with a gateway that keeps persona text local (local-backend "Library path"). The strict xfail is deleted. | `tests/test_local_backend.py::test_a_local_run_refuses_a_memory_store_through_the_library_too` (marker deleted) |
| D5 | `rep["privacy"] = gw.privacy()` and a "Local mode: ..." report caveat (local-backend follow-ups 2 and 3). This was done in `run.py`, not `report.py`, because the caveat goes through the existing caveats list. | `tests/test_integration.py::test_run_local_with_controls_and_judges_on_withholds_every_persona_answer_from_the_cloud` |
| D6 | Losing `private_roles={"worker"}` in `cli.py` is now caught: `run --local` with controls and judges on, through `cli.main` (final-check item 3). | same test: no persona answer reaches a cloud prompt, the judge prompt holds the marker, and `privacy.private_roles == ["worker"]` |
| D7 | Dream mutants `p3-demote-stale` and `p3-renderer-lists-inactive` are pinned by two `@example`s on P3 (final-check item 2), and the gate machine's MEMORY.md invariant now also requires `status == "active"`. | `tests/test_dream.py::test_property_nothing_gated_applies_without_approval`; before/after table in `notes/slices/dream.md`, "Integration (12-15)" |
| D8 | Three taint layers in `RoutedGateway` are pinned (final-check item 4): `add_lines(system)`, `add_whole(prompt)`, and the `ensure_ascii=False` JSON quote form. | `test_a_line_of_a_persona_system_prompt_is_withheld_from_a_cloud_role`, `test_a_whole_worker_prompt_is_withheld_but_its_parts_are_the_clouds_own_text`, `test_a_short_answer_quoted_as_json_without_ascii_escapes_is_withheld` |
| D9 | An unexpected exception in any command exits 6 with its traceback, never 1, which means "gate closed" (final-check item 5). | `test_an_unexpected_error_exits_with_its_own_code_not_the_closed_gate_code` (evaluate, selfcheck, run) |
| D10 | Backtest wiring 3 (no change needed) and wiring 4 (the CLI). Web-security problem 1 (the plain-mock KeyError). | `tests/test_cli.py` backtest tests; D1 |
| D11 | `--effort ROLE=LEVEL` on `run`, `dream` and `backtest evaluate`. `BacktestConfig.efforts` is recorded in `metrics.json`. This is the harness audit's "changes another owner applies", item 3, and it makes M1 runnable. | `test_effort_can_be_set_per_role_from_the_command_line_for_runs_and_backtests` (5 of 5 mutants caught, `integ/mut_effort.txt`) |
| D12 | Done by earlier units, checked here: security findings 1 (system prompt out of argv) and 2 (data blocks fenced); dream D6 CLI; local-backend CLI wiring. | `tests/test_security.py::test_claude_cli_argv_never_holds_system_prompt_text_or_a_secret_in_it`, `::test_seed_text_cannot_close_the_planner_memory_data_block`; `tests/test_cli.py::test_dream_proposals_approve_the_owners_review_loop_from_the_command_line`, `::test_reject_and_a_stale_approval_from_the_command_line`, `::test_run_local_stops_cleanly_on_a_down_or_non_loopback_server_and_refuses_memory` |

Mutation evidence for this unit, each mutant on a scratch copy: I1/I2 caught 14 of 14, I5 caught 10 of 10, and
`--effort` caught 5 of 5. The dream pins are in D7. Outputs are under `/tmp/claude-0/s/211866069032/scratchpad/integ/`.

## Strict xfails still present

None. `grep -rn xfail tests/*.py` finds no marker. The two that were left (`test_cli.py` plain-mock probe and
`test_local_backend.py` library refusal) were deleted with their fixes (D1, D4); no assertion changed.

## Gate

Latest gate: `bash scripts/check.sh` after the depth cap (ca8579e), 2026-12-15: 780 passed, exit 0, no skip or
xfail; the mock CLI smoke run ended "every step exited as expected". This section records the
integration unit's own gate.

`bash scripts/check.sh -o addopts= -q -p no:cacheprovider -rfEX` ran on the shared tree, 2026-12-15 02:33-02:37 UTC,
after every code and test change of this unit (the last was backtest.py at 02:32:50): `603 passed in 232.37s`,
exit 0, no xfail and no skip. Before this unit's changes, the same gate gave exit 0 with 2 strict xfails
(`integ/gate_baseline.txt`). The dream files alone
give `76 passed in 60.01s`. Changes to existing tests:
- deleted the two strict xfail markers (D1, D4);
- added two `@example`s to P3 (D7);
- tightened one gate-machine invariant (D7).
No assertion was removed or loosened.
