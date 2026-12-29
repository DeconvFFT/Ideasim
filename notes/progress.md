# Progress (append-only)

## 2026-12-08

- M0-M2 committed earlier (09e5d19, 50a5b9e, aa4461e).
- M3 committed 831ec7f: controls with frozen reference set incl. probe and degraded pair; two-lens judge; scorer
  qualification gate in every report. Owner chose a local neural embedder over relaxing the gate.
- Scorer: fresh labelled data (800 agent-written answers, double-labelled blind), selection on dev/validation,
  one sealed run: Spearman 0.920 sealed (0.834 on natural answers), 0.943 on the pre-committed blind set (was 0.747).
  Details: notes/scorer_hillclimb.md.
- sentence-transformers dropped: it pulls scipy, whose wheel bundles GPL (runtime-exception) Fortran libraries that
  the licence gate flags. Embeddings use transformers + torch directly; the licence gate was not relaxed.
- Controls measured on a sampled mock, 40 seeds per cell: SPEC rules false-alarm 17% (order) and up to 12% (framing)
  on honest runs; calibrated paired tests hold 5% and detect 0.2-point biases 97% of the time. Shipped rules
  unchanged pending owner decision (notes/control_rules.md).
- New personal cloud environment "Ideasim" (owner-approved prompts) allowing Hugging Face hosts for the one-time
  model download; runs stay offline.
- In flight: slices web+security, backtest harness, dream pass, local worker backend (implement, two reviewers,
  fixer, verifier); backtest candidate research (post-cutoff crowdfunding and Show HN outcomes) for owner review.

## 2026-12-15

- Playbook v2 kit from DeconvFFT/aiengineerhq main (3a1f932) committed f642487, with notes/model-check.md and its
  tested checker scripts/model_check.py. v1's research/ files kept pending the owner; hooks not wired.
- M4 (backtest harness, read-only web UI, local worker backend, CLI) and M5 (dream pass) integrated, plus the harness
  changes from the unhobbling audit (notes/audit/harness-audit.md). One commit, because cli.py, gateway.py and
  tests/test_cli.py carry both milestones and a split tree would not be the one that was tested.
- Evidence: full gate (scripts/check.sh) passes with no xfail; user-path transcript
  notes/evidence/2026-12-15-m4-m5-cli-smoke.txt from scripts/smoke_cli.sh (mock backend, every exit code as expected).
- Not run: anything on real models (spends the owner's subscription), TLC on specs/dream_gate.tla (no jar).
- Backtest candidate hosts (HN, Kickstarter, Indiegogo, Gamefound) were declined by the owner on 2026-12-09; the real
  backtest set (O1) waits on the owner. Open decisions and code items: notes/open-items.md.
- Harness audit check: one finding still missing (usage not logged by billing class) and three note fixes; taken up
  in the next coding round with the C-items from notes/open-items.md.
- Round after M4 and M5 (three units, each with an independent check and at most two fix rounds): usage is logged
  and priced by billing class (F12); judge lens notes are kept; the claude CLI backend refuses an empty system
  prompt; backtest ledger helpers and an atomic output folder; MEMORY.md repair after a crash; no redacted quotes; a
  promoted note that copies 40+ characters of seed, tool or web text is refused. Closed: C3-C7, C12 L2/L5, C13, the
  C14 folder part. Details: notes/open-items.md, "Closed in the round after M4 and M5".
- Integration fixes: three tests/test_security.py calls pass a system prompt (inputs only, so they reach the paths
  they test again); the backtest's shared dollar cap prices each billing class (it counted Opus cache reads at 20x
  their rate); report.md shows cache columns. Each has a test that failed first.
- Problem-channel round (2026-12-15):
  - Unattended runs can now report what stopped them (harness audit items 6 and 7, F7). The dream drafter's
    `problems` become dream warnings. The leak probe's `problems` go to `leakage.jsonl`, `metrics.md` and the
    `backtest probe` printout.
  - The backtest's per-role cost shows the cache classes (item 5).
  - The `paired_spearman` pairing is pinned by a test.
  - At integration:
    - Events cut for the model are marked `event_cut`.
    - Model text shown on one line has its terminal control and bidi characters replaced with U+FFFD.
    - Three gaps the second check found are now pinned by tests.
  - Gate: 724 passed. Smoke: every step exited as expected.
- Second check of that round:
  - Every path the check found that printed model text to the terminal now goes through `gateway.one_line` or
    `printable`, which show each control or format character as U+FFFD. The paths were probe evidence, planner
    problems, judge lens notes, report.md and `ideasim report`.
  - The planner, the dream drafter and the probe share one problems reader.
  - The dream pass shows a quote past the 600-character cut inside a window around it, and marks missing events.
  - Gate: 753 passed.
- Third check of that round:
  - The round-2 filter on `report.render_md` let `--local` persona text reach the cloud judges: the scrub matches
    raw text, and U+FFFD changed it. The render is raw again; only report.md on disk and `ideasim report` are
    filtered.
  - The dream window redacts before it cuts, so a key at its edge is redacted whole.
  - Lone surrogates are replaced; the soft hyphen, ZWNJ and ZWJ are kept.
  - Gate: 759 passed. Smoke: every step exited as expected.
- Fourth check of that round:
  - A lone surrogate in a worker's JSON (an escape with no pair) still made the default run exit 6, in the neural
    scorer and in each judge call's cost row. Every reply's JSON is now decoded through `no_lone_surrogates`, the
    `--local` taint included, and the gateway replaces them in prompts (after the scrub) and replies.
  - Mining no longer quotes a line that holds a key.
  - 12 of 12 mutants of the round's code caught.
- Fifth check (one round past the four I had set, to remove a regression I had added):
  - The fourth round's surrogate walk recursed, so a reply nested past about 1,000 levels stopped the run; it now
    uses a stack, and a reply deeper than json reads counts as not JSON.
  - `--local`: the taint fingerprints the exact object the run keeps (`gateway.reply_json`), closing an older leak
    through a fence inside a JSON string, and the gateway normalises before it routes and scrubs.
  - Split surrogate pairs are joined; stored transcript lines are normalised on read.
  - 12 of 12 mutants of the round's code caught.
- Final check: nothing that worked before the fifth round broke. Fixed what that round added (a quadratic rescan of
  over-deep replies, double decoding in the taint) and its false docstring (a 4,300+ digit number gave ValueError,
  not PlanError). Open for the owner: P1/P2 (`--local` scrub can be beaten by an overlapping match, and whitespace
  answers), and two small code items. Details: notes/open-items.md, "Open after the final check".
- Last diff check: on Python 3.11 the taint and the run could parse one reply differently at json's frame-dependent
  depth limit, so a crafted reply leaked under `--local`. `gateway.MAX_JSON_DEPTH` (100) now caps every reply
  parser; the reviewer's case leaked 6 values on 3.11 before and none after (`notes/evidence/py311-depth-check.md`).
- Owner said yes to the batched decisions (2026-12-15). Done so far: playbook hooks wired in `.claude/settings.json`
  (guard seen blocking in-session); v1 playbook research files removed; TLC installed outside the repo and run on
  `specs/dream_gate.tla` via `scripts/tlc_check.py` (clean, 42,921 states, 7 of 7 mutations caught). The draft PR
  could not be opened: the remote has no `main` branch (this branch is the default), so it waits on the owner.
- First real model check (2026-12-15, one seed, `record:`, $1.86 notional of the $5 cap, 38 minutes): failed.
  2,164 calls reached a model with no cut-off, refusal or empty reply, and self-serve won clearly. Three read-only
  agents found why it failed: record mode answered the identical re-run from the recording (order_wording's noise
  floor was 0), the replay stopped at the judge (backend label), and seeds would share samples. Fixed test-first
  (`notes/slices/record-mode.md`, 17 of 17 mutants caught). The planner's five problems with the fixture are true
  and stay open for the owner (O17), with the CLI's unused 1-hour cache writes (O18) and the unredacted recording
  (O19). Per-call seconds are now in every cost-log row, and the model check reports per-role figures (O15 M1-M4).
- Resumed that run on its recording after the fix (`runs/model-check/real-2026-12-15b`): 147 calls reached a model
  (the 144 order-wording re-runs, the writer, both judges), $0.21; the rest replayed. order_wording now passes on a
  real noise floor: identical re-runs flip 0.32 and 0.24 against 0.36 and 0.26 perturbed (it showed 0.00 before), which
  also shows real samples differ between identical calls. The seed still fails only on the old fixture's five planner
  problems.
- O17 option (a): the model check runs its own task (`fixtures/ideas/solo-bookkeeping.md` on
  `fixtures/grounding/solo_bookkeeping_population.csv`), with tests on its inputs. Real planner-only probes, three
  seeds a round ($0.19, $0.22): none of the old five problems came back, but a careful planner kept naming new, finer
  ones (3 of 3 seeds, then 2 of 3). Stopped after two rounds as planned; the pass rule is the owner's (O20).
- The full gate failed once on the UI's SIGTERM test. It was a real race, 1 stop in 60 hung: fixed test-first
  (`notes/slices/web-security.md`, "A SIGTERM stop that hung"). Long lines needed fixing by hand a second time, so
  `tests/test_line_length.py` now fails on any new one.
- The new task's first real seed (seed 1, `runs/model-check/solo-real-2026-12-15` then `-15b`, $3.04 live, 62
  percent of the cap): no reply cut off, refused or empty; self-serve clearly ahead (+0.66, CI 0.53 to 0.79);
  degraded, known-bad and order_wording passed; framing_flip failed (probe, competitor framing +0.15 against an
  interval of +/-0.14). Seed 1 was picked because its planner probe named no problem, so the planner was replayed.
  The proposed control rules, applied offline with the new `scripts/controls_offline.py` (8 of 8 mutants caught,
  `notes/evidence/controls-offline-mutants.md`), pass the old fixture's seed and fail this one on two other tests:
  own framing lowers self-serve by 0.11, and reversed order with reworded questions raises the probe by 0.29. The
  rule choice is O21.
- 2026-12-16, owner-approved round (O18 to O21, the crates.io backtest pipeline): four builds from one workflow,
  each checked by an independent mutation pass (gateway 18/18, planner 22/22, controls 20/26 then 26/26 after new
  tests, crates 24/30 then 29/30; the one left is a near-equivalent data filter). A write tool turned a `‮`
  escape into the literal character, so `tests/test_source_text.py` now refuses bidirectional controls in source.
  Gate on cc8d284: 1,115 passed, exit 0. O20 measured on real calls ($0.40): the pre-declared rule holds.
- Seeds 0 and 2 of the new task on real calls (`runs/model-check/solo-real-2026-12-16-s0`, `-s2`, $1.45 and $1.72,
  0 cache tokens in 3,656 calls): seed 0 passed every check, the first real seed to pass; seed 2 was flagged on own
  framing (self-serve -0.16) and order and wording (self-serve -0.24), plus one role refusal that was not JSON.
  With seed 1, the shipped rules pass 1 of 3 seeds; own framing lowers self-serve in all three; the ranking never
  moves (`notes/model-check.md`). Open: O23 (should a shift this small fail a run) and C21 (the refusal was scored).
- crates.io selection (`private/backtest/crates-2026-12`): stopped by a watchdog at 1,804 crates.io requests and 15
  GitHub searches, over the ~1,500 approved. Replayed offline from the store: Stage A at draw 75 of 120 with 52
  eligible successes (0.69 a page, against the pilot's 1.71). Per-version download calls (correction (c)) are 1,180
  of the 1,804, about 24 requests a page, where the frame assumed about 3 a check. Projected total about 4,000 to
  5,000 requests. The extension is unlikely: it starts only if fewer than 60 are found by page 120, and 52 were
  found by page 75. Waiting on the owner's budget.
- 2026-12-16, after the owner's "yes, go with all three": the crates.io selection finished inside the raised budget
  (3,557 requests, 41 searches; 70 per class, below the frame's floor of 75) and the blind read agreed on 18 of 20
  (`notes/backtest/crates-frame.md`, "Build record"). The store is backed up to the owner's private repository by
  `scripts/backup_backtest.sh`. Briefs and the leak probe wait for the 2026-09-17 download archive; a scheduled task
  resumes them on 2026-12-18 00:05 UTC. PR #3 moves CLAUDE.md's Verify command to `bash scripts/check.sh`.
- O23 measured on the mock and the three real seeds, nothing shipped (`notes/control_rules.md`, "Margin rules
  measured"); its verifier passed it with 21 of 21 mutants caught. The choice between M1 and the shipped rule is the
  owner's.
- O22 measured again, nothing shipped. The first write-up's "2% at 81 personas" and "every excess from the probe"
  came from one low block of 60 seeds; an independent verifier refuted them, so the measurement was redone on 1,000
  seeds a cell: 5.1-9.7% per control in all 18 cells. On a pool-free null (each test's own shift sizes with random
  signs) the shipped percentile bootstrap fails 6.1-7.2% per control and a t interval at the same alphas 2.2-4.8%.
  Two more verifier rounds passed, with every number recomputed by separate code; the last test gaps (BCa's bias
  correction and acceleration, the recalibrated family table) now each fail on their mutant
  (`scripts/control_o22.py`, `tests/test_control_o22.py`, 40 tests). The interval rule is the owner's call. The
  worktree gate gap the verifier found is C22. Corrected the O21 and O22 rows and the controls docstring.
- 2026-12-17, O22 shipped after the owner's "yes, go with all four": the framing and order controls judge the shift
  with a t interval at the same alphas; degraded_variant keeps its paired bootstrap (`src/ideasim/stats.py`,
  `controls.py`, `scripts/controls_offline.py`; the four test files that pinned the old bootstrap changed with it).
  Measured (`notes/control_rules.md`, "The t interval on the mock and the real seeds"; a separate verifier recomputed
  every number with its own code and refuted none): on 1,000 honest mock seeds a cell, false alarms per control
  fall from 5.1-9.7% to 1.6-5.4%, and 641 runs fail under the old rule only, 0 under t only. t catches less bias
  at 15 personas (a 0.1 framing bias: 44.3% to 27.5%), about the same at 81 (99.6% to 99.1%). The shipped mock
  path matches the offline rule in 10,800 of 10,800 verdicts. Real seeds 0-2: the same 4 tests fail with the same
  verdicts, t intervals 0.99-1.12 times as wide, 1 of 3 seeds passes. Strict replays stop at the writer (C24).
  New items C23-C25. O23 waits on the owner with these numbers. Gate: 1,294 passed, exit 0.
- 2026-12-17, C25: `scripts/control_o22.py collect` failed with a TypeError because a second `_ideas` replaced the
  first; the renderer's is now `_ideas_in`, and a 3-job `collect` writes its 3 rows. New check
  `tests/test_redefinition.py` refuses a function or class name defined twice in one module or class body; it failed
  on this file first and found nothing else in `src/`, `scripts/` or `tests/`. Gate: 1,296 passed, exit 0. PR #4
  (C22) had a conflict in `notes/open-items.md` with the new rows; merged the base into it, gate 1,297 passed.
- 2026-12-17, O23 shipped as a line, not a gate (branch o23-line): under each failed framing or order test, report.md
  asks "could this shift change a conclusion?" and answers yes or no from the test's far interval bound against the
  nearest limit: an offer's verdict, half a gap (the ranks swap), or half the gap's nearer interval end (a clear gap
  stops being clear, an unclear one becomes clear). One closing sentence says what a conclusion is. The answer sits
  in report.json outside `controls`, so pass or fail and the writer's input are unchanged (`src/ideasim/impact.py`,
  `report.py`; `notes/control_rules.md`, "The line under each failed test"). Built from the arena's candidate 1 with
  the judge's grafts; the clarity limit for every gap moves seed 2's own-framing answer from no to yes, and the
  saved answers bear it out (at 0.2911 the lead is no longer clear: 0.1066, CI -0.0368 to +0.2468). Proof, all on
  5c2d71e: red 9 failed, 1 passed (the writer test), 2 import errors on 0752150; mutants 26 of 26 killed; the
  differential on fresh seeds and the 3 real seeds, 70 jobs, 0 differ, writer prompts byte-identical; real seeds as
  spec 9 says, each line agreeing with the check on the saved answers. The mock never says no: 0 of 358 failed tests
  (C29). New items C26 (judge.trace blocks a negative bound, reproduced on base, not fixed) to C30. Gate on 4dd45e7:
  1,388 passed, exit 0 (`notes/evidence/2026-12-17-o23-line-*.txt`, `2026-12-17-c26-repro.txt`).
- 2026-12-17, O23 line, repair round 1 (branch o23-line). The verifier found a false "no" under the line's own worst
  case: the halving moves the other offer of a pair as far the other way, which can flip that offer's verdict, and a
  tested offer was never held to it (real seed 1 with its far bound set to 0.255: "No ... short of 0.27" while
  done-for-you, 0.2406 above the known-good median, turns NO). Fixed at the cause in `impact.limits`: a tested offer
  is also held to the other offer's verdict and to that offer's gaps to offers that did not move, at their full size,
  worded "... if its score moves that far the other way". The brute-force reading in `tests/test_impact.py` had the
  same blind spot (it asked only about the tested offer); it now counts every statement. `control_impact.py real`
  reads every verdict on the saved answers. Real seeds: answers unchanged (seed 1's own-framing "no" is now short of
  0.2406, by 0.0253; seed 2's lines name done-for-you's verdict at 0.1347). Proof: tests red on 551d209 (10 failed),
  32 of 32 mutants killed, differential 70 jobs 0 differ, sweep table unchanged, the verifier's reproduction now
  answers Yes. Gate on f0df775: 1,395 passed, exit 0 (`notes/evidence/2026-12-17-o23-line-repair-1.txt`, `-gate.txt`).
  Still open in C28: with three or more offers, two untested offers moving opposite ways at once.
- 2026-12-17, O23 line, repair round 2 (branch o23-line). The verifier found the words of a limit held for the other
  offer false for the real seeds' numbers: "done-for-you's verdict changes if its score moves that far the other way"
  reads as up, against self-serve's negative shift, and up changes nothing; only down turns it. The limit holds no
  direction (which way a report's score is off is not known from a shift's sign), so the line now names the move
  without one: a verdict changes "if its score moves that far toward the known-good median", a gap between two other
  offers "if b's score alone moves that far", and a line naming another offer's change says it counts because "an
  offer compared with self-serve can carry a shift as large, in either direction". Sign-aware limits, the other fix
  offered, were prototyped and bring back repair round 1's false "no". Answers and limits unchanged. New
  `tests/test_impact_moves.py` reads the move from each line's words and redoes report.build; `control_impact.py
  real` applies the named move on the saved answers and exits 1 if the line does not state it (it fails all four
  real-seed lines of f6b61a2). Also fixed: that check read a swapped pair as "not clear" even when the new leader's
  lead is clear. Proof: tests red on f6b61a2 (21 failed), 39 of 39 mutants killed, differential 70 jobs 0 differ.
  Gate on a898889: 1,482 passed, exit 0 (`notes/evidence/2026-12-17-o23-line-repair-2.txt`, `-gate.txt`).
- 2026-12-18, O23 line, repair round 3 (branch o23-line). The verifier found two comments that restated code:
  report.build's note over `control_impact` (what reads it and what the writer is sent, both already tests in
  `tests/test_report_impact.py`), and the trailing comment on `control_rules_experiment.far_bound`, which copied
  `impact.far_bound`'s docstring. Deleted, with a third of the same kind found by reading every comment the branch
  adds in `src/` and `scripts/` (`impact.SHOWN`'s, a copy of `_shown`'s docstring). The alias stays: a test that
  existed at 22ffaf6 calls `exp.far_bound`. Comments only: each edited file parses to the same AST as at 6c09131,
  and all 39 mutant anchors still match once, so the differential, real-seed and mutant evidence on 8d5263a still
  holds. Scope beyond the spec: `control_impact.py sweep` and `2026-12-17-o23-line-no-share.txt` measure how often
  the line says "no" (spec 11 asks only for the open item). Kept because C29 and `notes/control_rules.md` cite its
  table; the PR names it under Scope. Gate on b529090: 1,482 passed, exit 0
  (`notes/evidence/2026-12-18-o23-line-repair-3.txt`, `2026-12-17-o23-line-gate.txt`).
- 2026-12-18, the scheduled crates task: the 2026-09-17 archive was out, so labels finished (252 crates) and briefs
  built 155 probe items with split seed 20261217, backed up to the owner's private repository. No model was called.
  The leak probe is estimated at $3.0 to $3.5 for 3 models (`notes/backtest/crates-frame.md`, "Build record") and
  waits for the owner's yes, as the frame asks; `final` runs after it.
- 2026-12-18, the O23 line merged into the working branch (bdebefb). Its last independent verifier passed it after
  review repair 3 (differential 70 jobs, 0 differ; 5 of 5 spec mutants killed; 0 false "no" against its own oracle
  under the line's constant-shift reading). Gate on the merge: 1,482 passed, exit 0
  (`notes/evidence/2026-12-18-merge-o23-gate.txt`). ui-smells scan of the changed files: 0 candidates. The same
  verifier measured C27: scaled to its far bound, real seed 1's own per-persona shift ends the clear lead at 0.1879,
  below the far bound 0.2153, so that seed's only "no" holds under the constant reading only; on a 3-arm mock fixture
  6 of 7 "no" lines checked fall the same way (`notes/evidence/2026-12-18-o23-c27-persona-shift.txt`). The fix is
  the owner's call (C27).
- 2026-12-18, O23 line, copy round 1 (branch o23-copy, from ef8ccbb). The owner's audit: the line put machinery before
  the value. Each line now opens with its answer ("Yes, could change a result:" / "No, failed but too small to change
  a result:"), then what is at risk in report.md's words with the size in points of the move that changes it (the
  verdict label and the one it turns into, a clear lead, and the ranking on every line, first when it could change),
  then "Worst-case shift 0.29 points (self-serve, own framing)". A 0.00 limit reads "on the edge of clear: a shift of
  any size could tip it"; the probe is "probe offer"; a shared clause is said once ("..., as above", "the same as
  above"); the method sentences, the internal id and the closing definition are gone. report.md nests each line
  under its control and adds the answer to each failed control's flag; report.json's flags are unchanged;
  `web.render_markdown` renders one level of nested list. Red first: tests-only cb43558 (the four O23-branch test
  files that pinned the old words, plus `tests/test_impact_copy.py` and `tests/test_web_nested_list.py`) fails on
  ef8ccbb's code, 187 failed and 20 errors of 281. Code 170a0fa. The new random test found a wording bug on the way:
  without verdicts in the report, the verdict side came from rounded numbers (fixed; real reports carry verdicts).
  Proof: control_impact identical to ef8ccbb's on 70 jobs (fresh seeds 3500 to 3502 and the three real seeds), gate
  and writer input the same against ef8ccbb and 0752150; `control_impact.py real` exit 0 with every move and ranking
  claim checked; 16 of 16 mutants of the new text code killed; at 390 px each answer opens its item and each flag
  shows "(yes," or "(no," on its first line (the full No label wraps after "change a"). Gate on 8cea31d: 1,577
  passed, exit 0 (`notes/evidence/2026-12-18-o23-line-copy*.txt`).
- 2026-12-18, O23 line, copy round 2 (branch o23-copy). The round 2 audit's six findings: flags lead with the result
  at risk and its numbers, the control last ("Verdict could change: framing worst-case shift 0.29 points, past the
  0.13-point move that turns done-for-you's LEAN YES to NO; ranking holds (control failed: framing_flip)", "Results
  hold: ..." for a no; report.md only); the summary opens with "**Failed checks:**" built from control_impact in the
  flags' numbers (the writer is sent what it was before); the answer sits right after "<control>: FAIL." with the
  control's results after it, failed first (no nested list now); one fixed pattern, each size beside its margin
  ("(0.02 to spare)", "(exceeded by 0.16)", "(reached exactly)"), ranking then clear gap then verdict; the probe is
  "measured on reference offer probe-1, and assumed to apply to your offers"; one answer per control for its largest
  worst case, no "as above". A 0.00 limit reads "on the edge ...: a shift of any size could ..." for the ranking and a
  verdict too (a mock run in tests/test_controls.py, which existed at 22ffaf6 and is not edited, reached a verdict at
  0.00). Red first: tests-only 78ece0a (the five O23-branch test files, each named) fails on 5f90d49's code, 220
  failed. Code 765fdc0; 5771a80 adds a test for a margin of 0.00 on the flag, found by a surviving mutant. Proof:
  control_impact identical to ef8ccbb's on 70 jobs (fresh seeds 3600 to 3602 and the three real seeds), gate and
  writer input the same against ef8ccbb and 0752150; `control_impact.py real` exit 0 with every move, margin and
  ranking claim checked; 25 of 25 mutants killed (one equivalent left out, named); no test that existed at 22ffaf6
  is edited. At 390 px each flag's first line starts with its answer and each answered row's first line holds
  "<control>: FAIL. Yes, could change a" or "... No, too small to change a". Not done here: the arm list keeps
  `ref:probe/probe-1` (a frozen test pins it); seed 2's own-framing answer names the verdict and the ranking but not
  that the clear lead could also end at 0.27 (exceeded by 0.02); seed 2's writer summary repeats a "## Summary"
  heading under ours. Gate: `notes/evidence/2026-12-18-o23-line-copy-r2-gate.txt`.
- 2026-12-18, O23 line, copy round 3 (branch o23-copy). The verifier's three failures and the audit's findings: the
  answer now opens with what the shift could change, in bold, as a sub-item under "- <control>: FAIL. Failed: ...
  Passed: ..." ("**Could end a clear lead and change a verdict.** Worst-case shift 0.29 points (self-serve, own
  framing). ..." or "**Too small to change a result.** ..."); each test names the ranking, every result its worst
  case reaches and its nearest change (round 2 left out seed 2's clear lead at 0.27, exceeded by 0.02); a later test
  of the same control speaks only for new results at risk; a result another control stated at the same size and
  move is given by its margin only ("Against the sizes given for the framing shift: ..."), which ends seed 2's
  restatement and seed 1's of done-for-you's verdict; flags are the answer in a few words plus "(control failed:
  X)", ranked by what is at risk in their own slots; the summary names each result once, then "that lead", "that
  verdict"; "ranking holds" and "Results hold" are gone from flags and summary; "order/wording" reads "order and
  wording"; a 0.00 clear gap says which way ("... on the edge of clear: a shift of any size could tip it to clear if
  they move in opposite directions"). Red first: tests-only e26e4b7 (the five O23-branch test files, each named)
  fails on 476bb43's code, 229 of 331; code cab20ee; red 369da36 (3 fail on cab20ee: seed 1's order line restated a
  verdict keyed by who moves) and fix fe24605. Proof: control_impact identical to ef8ccbb's on 70 jobs (fresh seeds
  3700 to 3702 and the three real seeds), gate, report.json and writer input the same against ef8ccbb and 0752150;
  `control_impact.py real` exit 0 with every move, margin, short form and ranking claim checked; 9 of 9 mutants
  killed; no test that existed at 22ffaf6 is edited. At 390 px every flag's and answer's first wrapped line starts
  with the answer. Not done here: the writer's own summary can contradict the flags (its input is frozen) and seed
  2's repeats a "## Summary" heading under ours; the row keeps controls.py's results and `ref:probe/probe-1` (a
  frozen test pins it); with three offers or more report.build's rank-seeded bootstrap can move a clear limit by a
  hundredth or two when a move reorders the offers (the moves test reads those 7 clauses on the pair's own draws;
  the decision layer is frozen). Evidence: `notes/evidence/2026-12-18-o23-line-copy-r3*.txt`.
- 2026-12-18, crates set: the leak probe and the final draw (owner's yes). Canary of 5 items ($0.096), then all 155
  items at $2.20 a model at most: $3.163 in all, so this round has spent $6.73 of about $10.40. No model claims to
  know any outcome (465 of 465 answers), so the probe drops nothing. `final --min-per-class 70`: 140 items, 70 cases
  and 70 controls, none dropped by probe or licence; backed up (6a7ceef). The probe models raised 42 notes on 35
  items, mostly the outcome question's dates and README self-contradictions; recorded in the frame, section 12. Not
  frozen: `freeze` waits for the owner. Also `.ui-smells-ignore` (`private/`, `runs/`) at the owner's yes; the
  whole-repo scan still times out on the 4 GB `models/` folder, proposed as a third line.
- 2026-12-18, merge of o23-copy (6c822b1, rounds 1 to 3 of the O23 line's copy). Round 3 passed its fresh verifier:
  control_impact identical to ef8ccbb's on 70 jobs (its own seeds 4310 to 4312 and the three real seeds, a planted
  +0.01 caught), every named move redone by its own reader, each answer a bold sub-item under its failed test,
  every test file that existed at 22ffaf6 unedited. The copy audit raised new findings each round (13, 13, 15), so the
  work stopped at the 3-round rule; round 3's audit is in `notes/evidence/2026-12-18-o23-line-copy-r3-audit.txt`,
  its eight high or medium findings are C31 and C32 (the writer's summary contradicting the controls on real seed 1,
  older than O23; the layout the brief and the audit disagree on, which is the owner's call). ui-smells scan of the
  changed files: 0 candidates. Gate on 6c822b1: 1,639 passed, exit 0
  (`notes/evidence/2026-12-18-merge-o23-copy-gate.txt`).
- 2026-12-21, north star check. PLAN.md's done-predicate M0 to M5 is now audited clause by clause
  (`scripts/north_star_audit.py`: breaks one line per clause and needs the named test to catch it): 29 proven, 0 not
  proven (`notes/evidence/2026-12-21-north-star-audit.txt`). What still separates us from the goal is the real
  backtest, so the real 140-item set was rehearsed on a scratch copy with the mock. That found four things: the mock
  planner crashed on a README line in brackets (fixed); the panel the owner approved did not exist (built from the
  2025 State of Rust survey's published shares); a paid run would have asked the made-up demo panel by default (now
  refused before any call); the planned split leaves only 21 and 21 items for the sealed test (0.2 / 0.2 / 0.6 is
  proposed, the owner's call). Real cost: about $0.15 an item without the self-checks, which give the same
  predictions, so about $21 for all 140 (crates-frame.md, section 12). Nothing was spent and the real set is not
  frozen. Gate: 1,695 passed, exit 0 (`notes/evidence/2026-12-21-backtest-rehearsal.txt`).
- 2026-12-22, readiness round for the paid backtest. Outside reviews of the 2026-12-21 state found faults that would
  have cost money or the one sealed test; all are fixed on this branch, each with a test that failed first. Spending needs
  `--spend-ok`; a paid reply survives a full disk or a stop; the sealed test opens once; the panel is one table of
  20,000 rows; a persona reply with no answer to the purchase question counts as unusable (64cd8a0; 1 of 11,072 real
  answers so far). The writer now gets one rewrite when code blocks its summary. The looser market-claim wording that
  came with it was taken back after three rounds (C34): the strict one stands. The two merges were each green on their
  own branch and left three tests red together (a budget message one side had reworded), so the suite runs on the
  merge, not on the branches. Rehearsed twice end to end (`notes/evidence/2026-12-22-real-run-dress-rehearsal.txt`).
  Figures for the owner's choice: with 28/28/84 items a true AUROC of 0.84 passes both sealed comparisons about 7 to 9
  times in 10, one of 0.77 about 1 in 3; dev and validation cost $6 to $16 without self-checks. The real set is not
  frozen and no real backtest call was made. Gate and audit: `notes/evidence/2026-12-22-gate.txt`,
  `notes/evidence/2026-12-22-north-star-audit.txt`.
- 2026-12-29, first real backtest scores and a flaw in the terrible-idea check. The set is frozen at 28/28/84; the
  development and validation items cost $9.07 at list prices, trial included. A fault dropped 73 full answers; with it
  fixed Idea Sim scores 0.68 AUROC on 28 validation items, one plain call 0.67, the base rate 0.54, so nothing is
  accepted (crates-frame.md, section 12, and both evidence files). The sealed test is not scored. Separately, the film's
  fact check found that the intent question names offers the person is not shown (O24); the owner approved a fix and one
  new real run capped at $3.
- 2026-12-29, O24 built: with controls on, or two or more offers, everyone is asked one fixed set of neutral questions
  (`plan.FIXED_QUESTIONS`). The paid backtest's 56 items replay byte for byte on the changed code (the reviewer's
  replay). Separate agents wrote the tests, the fix and the review. Pass marks for the one paid run (seed 0, $3 cap) are
  in `notes/o24-reference-check.md`, committed before it. Suite: exit 0.
- 2026-12-29, O24's one paid run: $0.77 of $3. The question is repaired (2.4% of bad-offer answers mention bookkeeping, was
  79%; none names another offer, was 25%) and known_bad_reference passes (bad means 1.29 to 1.62, good median 2.32).
  The report is flagged: `order_wording` failed on the probe offer. Recounted by a separate agent; four blind readers
  read the 320 objections. Four faults in the report's text are logged as O25.
