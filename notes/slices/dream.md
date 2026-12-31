# Slice: dream

The dream pass (M5; SPEC 4.2, 4.3; PLAN T5.1-T5.2): offline consolidation of the local memory store, with a review
gate. Files: `src/ideasim/dream.py` (new, 1389 lines; 1413 after round 10), `src/ideasim/memory.py` (135 lines added
in rounds 1-6; round 7 added 93 and changed 2, and changed five existing methods, D4), `tests/test_dream.py` (new, 77
cases; 97 after round 10),
`tests/test_dream_gate_model.py` (new, 10 cases including the state machine), `tests/test_memory.py` (49 cases, 38 of
them new in round 7), `specs/dream_gate.tla` and `specs/dream_gate.cfg` (new).

**Status: done.** The one open item is the owner's: TLC needs a `tla2tools.jar`, which is not on this machine.
- **Round 10 (12-15): the drafter can report what stopped it (harness audit item 6, finding F7).** A pass runs
  unattended, and until now an empty proposal list was the drafter's only answer, so the owner could not learn why a
  pass filed nothing. `DRAFTER_SYSTEM` gains one sentence that offers an optional `"problems"` list. Each problem
  becomes one warning line on the pass's result: redacted, at most 300 characters, and at most 5 are kept. The
  warnings already reach the owner in two places: `ideasim dream` prints them, and the pass's `dream_runs` row keeps
  them. The summary now never hides a problem behind its first five warnings. Problems change nothing the pass files
  or `approve` applies. There are 20 new tests. The 14 that need the new behaviour failed before the change. The
  other 6 check that an empty value gives no warning, which was already true. All 18 mutants were caught. The gate
  gave `717 passed`, exit 0, and smoke exited 0 (section "Round 10" at the end).
- **Round 9 (12-15): the second check of round 7 found the same result as round 8.** M1 to M4 are met. M5 is not
  met on the live tree for one reason only: the harness unit's three-line edit to `tests/test_security.py` has
  still not been applied. Neither that file nor `gateway.py` changed after round 8, and this unit's files did not
  change either. Two live gates each gave `1 failed, 673 passed`. A copy of the live tree with that edit applied
  gave `674 passed`, exit 0, and smoke exited 0. All three lines of the edit are needed: two of them turn back on a
  redaction check in that file that L5 had made vacuous (section "Round 9" at the end).
- **Round 8 (12-15): the check of round 7 found M1 to M4 met and M5 not met.** The full gate fails on one test in
  another unit's file, `tests/test_security.py`, because the harness unit's L5 edit to that file has not been
  applied. No code or test of this unit changed in round 8, because no change here can make that test pass. With
  that edit applied to a copy of the live tree, the full gate passes: `674 passed`, exit 0 (section "Round 8" at
  the end).
- **Round 7 (12-15): open-items C5, C6, C7 and C13 closed, with code changes** (section "Round 7" at the end):
  - C5: a change that MEMORY.md must follow marks it dirty in the change's own transaction; the render clears the
    mark; a store that opens with the mark set renders MEMORY.md again. A crash between an approval's commit and
    its render no longer leaves MEMORY.md behind.
  - C6: mining never quotes a line the owner redacted. The line's score still counts.
  - C7: no run or owner note is promoted whose topic, body or any evidence quote shares 40 or more characters
    verbatim with a seed, tool or web chunk. The store refuses it on every promotion path; the pass files such a
    change `rejected` with the reason; `approve` marks a waiting one `stale`.
  - C13: the wiki property has a pinned `@example` whose page is over its cap. With Hypothesis limited to explicit
    examples, the three cap mutants are caught; before the pin, the property ran no example at all.
- **Round 3 of the independent check (12-09, round 6 here).** Four of the checker's 19 new mutants survived both
  dream test files at seeds 4242, 9191 and 5, and its scenarios showed each one is reachable:
  - `renderer-bytes-off-by-one` and `renderer-header-uncounted`: the store's renderer wrote a 25,601-byte MEMORY.md,
    over the budget, and P4 passed. My round-4 claim, below, that the renderer's byte budget was covered was wrong.
  - `revalidate-skips-merge`: a waiting merge whose note the owner edited stayed `waiting` after a pass.
  - `model-pid-per-pass`: a delete the owner rejected was filed again once the drafter looked at its note again.

  New tests close all four; only tests changed. I also wrote 9 mutants of the same kinds, and looked for catches
  that hang on random examples: `merge-copies-two-rows` (the checker's, caught at 4242 only) and three older mutants
  now fail pinned examples. Round 6 put all 95 mutants on copies of the files at seeds 4242 and 9191: `187 of 190`
  caught. Round 6b put them on the final files at seed 5: `94 of 95` caught. The misses are `rechecks-wrong-notes`
  (equivalent) and `merge-copies-two-rows` at 9191, which round 6 ran before its pinned examples existed (D2,
  "Round 6").
- **Round 2 of the independent check (12-09).** Two of the checker's mutants survived: `silent-model-merge` (P3) and
  `pointer-counts-chars` (P4). Both are now caught at every seed tried. I also wrote 21 mutants of my own aimed at the
  same kinds of gap. That search found more gaps, and new tests closed each one:
  - the gate's precondition for merge targets and for patterns;
  - the pass's revalidation of waiting rows (for edits; round 6 adds every other kind);
  - which notes MEMORY.md may list;
  - the byte and line budgets of the store's renderer. (Correction, round 6: what round 4 pinned was the
    renderer's line limit and its byte counting of 2-byte text, not its byte boundary; round 6 closes that.)

  The final run (round 5, seeds 5 and 6, each run in its own copy) put all 67 mutants on the final files: `132 of
  134 mutant runs caught`. The only miss is `rechecks-wrong-notes` at both seeds, and it is equivalent (D2). No run
  was caught by the machine alone.
- **A false failure, fixed.** A stress run found that the machine rule `owner_redacts_a_quote_approves_then_puts_it_back`
  could pick a pattern whose quote is `"[redacted]"`, which made its premise false. The rule now skips such changes.
  No assertion changed (D2, "A false failure").
- Only tests changed in rounds 4-6 (round 7 changed `dream.py` and `memory.py`; see "Round 7" for the new hashes).
  `dream.py` (`72e45efd`), `memory.py` (`ef5de837`), `dream_gate.tla`
  (`dd77d97d`) and `dream_gate.cfg` (`63926e5c`) are byte-identical to what round 5 checked (D3) and to the copies
  taken at the start of round 6 (`dream_r3/orig/`).
- TLC was not run: there is no `tla2tools.jar` on this machine (`/usr/bin/java` exists), and downloads are off.
  A Python transliteration of the spec checks every reachable state of the same bound instead (below).
- The CLI is wired: `ideasim dream --force`, `proposals`, `approve` and `reject`. I wrote the exact patch for
  `cli.py` (D6), and the cli.py owner applied it at 12-09 02:37-02:38, with its own two tests in
  `tests/test_cli.py`. Against the live tree, both of those tests pass, and so does my suggested test (D6).

Full gate, `bash scripts/check.sh -o addopts= -q -p no:cacheprovider` on the shared tree, 12-09 09:22-09:25, after
every change of round 6: `538 passed, 4 xfailed in 165.87s`, exit 0. No xfail is in a dream file (the markers are in
`test_cli.py`, `test_local_backend.py` and `test_security.py`): both dream files give `76 passed` with none (D3).
`tests/test_memory.py` and `tests/test_cli.py` on their own (10:13): `28 passed, 1 xfailed`. Earlier gates: 12-09
07:03, `529 passed, 4 xfailed`; 12-09 02:37, `486 passed, 2 xfailed`.

Evidence below is from the shared tree at the times stated. Scratch outputs are under
`/tmp/claude-0/s/211866069032/scratchpad/dreamwork/`, `/tmp/claude-0/s/211866069032/scratchpad/evidence/` and, for
rounds 4 and 5, `/tmp/claude-0/s/211866069032/scratchpad/dream_r2/`, and for round 6,
`/tmp/claude-0/s/211866069032/scratchpad/dream_r3/` (a reboot can clear them; the numbers that matter are copied
here).

## What the pass does

`dream.dream(store, gw, *, now, dry_run=False, force=False, caps=Caps())` runs these steps in order:
1. **Precheck.** A quiet gate. The pass writes nothing when the store hash equals the last stamp (`meta 'dream.stamp'`)
   or fewer than `min_new` things are new. `force=True` bypasses the gate.
2. **Select.** Notes touched since the stamp; notes citing a transcript that was rewritten or came back; notes expired
   or expiring within 14 days; and the backlog of a capped pass.
3. **Scripts first.**
   - Every quote must appear verbatim in its cited event. A quote found in exactly one other event of the same run is
     re-linked: a new evidence row is added and the old one stays.
   - A note with no quote that checks is quarantined (`wrong`), with the event's own words as evidence. This is
     skipped when the run's transcript looks damaged (missing, unreadable, or half of 3+ cited quotes lost).
   - Expired notes go `stale`.
   - Duplicates merge (same content words, negations, source type and topic). The kept note gets a copy of every
     evidence row.
4. **Model.** Only for what scripts cannot settle: one drafter call (role `dream`) and one judge call (role
   `dream_judge`), both through the Gateway and pinned in `gateway.PINNED`. A model proposal must pass the script
   checks and the judge, and it still waits for the owner. The checks are: quotes verbatim in their events, a
   promotable source, only notes the model was shown, no secret.
5. **Mine.** Cross-run patterns: segments that keep scoring below the run average, and framings and offers that keep
   winning. A pattern needs 2+ runs and two thirds of the runs where it could show. Each supporting run gives one
   quote, from the line that shows the pattern best among those the owner has not redacted (no `[redacted]`, any
   case, anywhere in the line). A redacted line still counts by its score (round 7, C6).
6. **Index.**
   - Wiki pages, each capped relative to the transcript bytes it cites.
   - The `notes/` export.
   - `MEMORY.md` within 200 lines and 25 KiB. The wiki pointer is added only when it fits both limits.
7. **Gate.**
   - Auto kinds (`dedupe`, `link_repair`, `index`, `mark_stale`, `mark_wrong`) apply and are logged as `applied`.
   - Gated kinds (`edit`, `delete`, `promote`, `merge`, `pattern`) are filed as `waiting`, and only `approve(id)`
     applies them.
   - `approve` re-checks the precondition inside one IMMEDIATE transaction. The target must be exactly as drafted and
     its quotes must still check. If not, the row goes `stale` and nothing applies.
   - `reject(id, reason=...)` closes a waiting row.
   - `applied`, `rejected` and `stale` are final. Ids are content hashes, so a pass never files the same change twice.
   - No change may leave a promoted note whose topic, body or quotes share 40+ characters verbatim with seed, tool
     or web data (round 7, C7). The pass files such an edit, promote or pattern as `rejected`, with the reason, and
     `approve` treats it as a failed precondition (`stale`). The store refuses it in `promote`, `tx_promote`,
     `tx_add_note(promoted=True)` and `tx_set_body` of a promoted note.
8. **Log.** Tokens, notes checked and changes go to `dream_runs`. The stamp closes the gate.

MEMORY.md and crashes (round 7, C5): the pass's first transaction and `approve`'s transaction each write the mark
`meta 'memory_md.dirty'` (`{"now", "seq"}`). `_write_memory` reads the mark before it renders and, after the render,
deletes it only if it still holds what it read. `MemoryStore(root)` renders MEMORY.md again, as of the mark's `now`,
when it opens with the mark set.

`dry_run=True` runs the whole pass on a private copy of the store and throws the copy away. `describe(p)` renders one
proposal for the owner: header `ID [status] kind target`, then `now:`, `into:`, `after:`, `quote:`, `evidence:` and
`why:` lines. Every field is redacted and kept to one line.

Change this session: the drafter prompt now says why quotes must be verbatim ("a script checks each quote against its
event and drops the proposal if it is not there"). Before, it only said "must". Tests use scripted backends, so no
assertion depends on the wording.

## D1: evidence for every Bar item

### Seeded-store scenario
`test_seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review` starts from a 10-note seeded store (two
runs) and uses a scripted gateway. After one pass:
- **Wrong note.** "Engineers find the price too high." is quarantined `wrong` at once, by an applied `mark_wrong` that
  quotes the event's own words ("Yes, I'd pay for this right away..."). The fix "Consumers find the price too high."
  waits as an `edit`, and the body is unchanged until approval.
- **Duplicates.** `dup` and `near` are `merged` into the promoted `keep` note. Every evidence row of both is now on
  `keep`. The same claim negated, and the same words from a seed doc, stay `active`.
- **Delete waits.** The model's delete of `redundant` is `waiting`, and the note stays `active`.
- The mined pattern `objecting:Consumers` waits.
- **Injected seed text.** The model proposed promoting a seed note carrying injected text. The script rejected the
  proposal (seed notes are not promotable), and the text never reaches MEMORY.md.
- A moved quote is re-linked (old row kept). An expired note goes `stale`.
- `res.auto == {"dedupe": 2, "link_repair": 1, "mark_stale": 1, "mark_wrong": 1}`. No gated row is `applied`, and no
  body changed.
- The `dream_runs` row has the tokens, USD and the change count. Both roles spent tokens.

The follow-on tests:
- `test_owner_approval_applies_the_fix_and_a_rejection_keeps_the_note`: the owner approves the fix. The note becomes
  `active` with body "Consumers find the price too high.", the event's quote is added, and the note is found by
  search. A second approval is refused. Rejecting the delete keeps the note, and a rejection must say why.
- `test_approved_delete_applies_and_a_changed_target_goes_stale`
- `test_an_approval_needs_quotes_that_still_check_and_decisions_stick`: redacting the quoted event makes
  `approve(delete) == "stale"`, and later passes never reopen it.
- `test_describe_shows_the_owner_what_an_id_would_change`
- New in round 4, one per gate precondition that only the machine caught (by chance), or nothing caught:
  - `test_an_approved_merge_lands_only_on_the_two_notes_as_drafted[None|note|into]`: a judge-accepted model merge
    waits. If the owner edits either note first, `approve` says `stale` and changes nothing. Untouched, it merges and
    the target gains every evidence row.
  - `test_an_approved_pattern_lands_only_while_it_holds_as_drafted[None|runs|new_note|edited_note|redacted]`: a
    pattern lands only while the runs still show it as written. It goes `stale` if a note for its topic appeared, if
    the note it would refresh was edited, or if an event it quotes was redacted.
  - `test_a_pass_marks_a_waiting_change_stale_once_its_note_moved`: after the owner edits a note, the next pass marks
    the waiting fix `stale` and gives the reason.
- New in round 6, for the third check's survivors (D2, "Round 6"):
  - `test_a_pass_marks_every_kind_of_waiting_change_stale_once_its_target_moved[delete-note|promote-note|merge-note|
    merge-into|pattern-new_note]`: the same ledger rule for every other gated kind. The owner edits the note a waiting
    change names (for a merge, either note), or writes a note under the topic a new pattern note would take. The next
    pass marks the change `stale` with the reason, and `approve` then refuses it. Where the drafter is shown the
    edited note again, the same change drafted against the note as it is now waits under a new id.
  - `test_a_change_the_owner_rejected_or_has_waiting_is_never_filed_again[rejected|waiting]`: the event a note cites
    gains a word, so the drafter looks at the note again and drafts the same delete. The pass files nothing new: the
    owner's rejected (or still waiting) delete stays the only delete of that note. This is the promise in `reject`'s
    docstring and in the CLI's `reject --help`.

### The four Hypothesis properties (`tests/test_dream.py`)
| Property | Test | Pinned `@example`s |
|---|---|---|
| P1 twice = once, on full store state | `test_property_running_twice_equals_running_once`: the 2nd pass leaves the raw DB dump and files byte-identical; a 3rd pass with the quiet gate bypassed (`force=True`) is a fixpoint except for its own log row and stamp | the counterexample this property found on 12-08 (see D3); a damaged-run case with a volatile note and a re-linked quote; (new in round 6) a volatile note, which every pass selects, whose quote moved: it is re-linked once and never again |
| P2 merge never loses evidence | `test_property_merge_never_loses_evidence`: every evidence row before the pass is still there, and every merged note's evidence is a subset of its target's, after auto dedupe and after the owner approves every model merge | twin duplicates whose evidence differs; an approved model merge of a note with two rows; (new in round 6) a duplicate with three rows, none shared with the note it merges into, and an approved model merge of such a note (a merge that copies only some rows loses one); (new in round 6) a duplicate that also cites a quote that no longer checks (a merge must copy that row too) |
| P3 nothing gated applies without approval | `test_property_nothing_gated_applies_without_approval`: two passes with a judge that accepts everything; no note is created; body, promotion, topic and source never change; status moves only active→merged/stale/wrong, and (new in round 4) only by an applied auto row whose cause holds on the store: `merged` needs a `dedupe` row naming the note, into the note it was merged into, and the two must be duplicates under the automatic rule (`dream.similar`, same source, same topic slug); `stale` needs a `mark_stale` row and an expiry at or before the pass; `wrong` needs a `mark_wrong` row and no quote of the note that checks; every gated row is waiting, rejected or stale; (new in round 4) every note MEMORY.md lists is promoted, active and from run or owner data | (new in round 4) a store where the judge accepts a model merge of note 3 while notes 1 and 2 are true duplicates: the merge must wait, and only the dedupe may move a status; (new in round 6) a note with one quote that checks and one that is lost, which must not be marked `wrong` |
| P4 MEMORY.md within budget | `test_property_memory_md_never_exceeds_its_budget`: up to 70 bodies of up to 1500 chars plus up to 260 short notes; MEMORY.md stays ≤ 200 lines and ≤ 25,600 bytes | MEMORY.md filled to 1 byte short of fitting the wiki pointer (a line-only check would pass it); (new in round 6) notes that would fill MEMORY.md to 25,601 bytes, so the store's renderer must leave one out (it writes 25,451 bytes; a renderer that skips its header or compares a byte late writes 25,601); 198 lines, so the 3-line pointer must stay out; (new in round 4) MEMORY.md filled with mostly 2-byte characters to 10 bytes short of the budget (a pointer check that counts characters would add the pointer); 70 notes of 2-byte text (the store's renderer lists 41 within the byte budget; counting characters it would list all 70, 42,711 bytes); 261 notes (the renderer stops at 200 lines) |

Strategies: `spec_st` builds runs of persona events and notes. Each note has a source, an expiry, a drift and evidence
that is `ok`, `shifted` or `absent`. `twin_spec_st` adds copies of notes that cite other events. `policy_gateway(seed)`
is a ScriptedBackend drafter and judge whose proposals are a function of the seed. Settings: P1-P3 use 60 examples, P4
uses 40, `deadline=None`. Stress run on the final code: all seven `test_property_*` functions at 300 random
examples each, with no example database, gave `ok` for every one (`dreamwork/stress/stress-properties-final.txt`).

Further properties in the file: a negation never merges (200 examples); wiki pages are capped relative to their sources;
a dry run writes nothing and predicts the real pass. Byte-exact boundary tests:
`test_memory_md_wiki_pointer_only_when_it_fits_the_bytes[62-False|63-True]` (ASCII); new in round 4,
`test_memory_md_wiki_pointer_counts_bytes_not_characters[62-False|63-True]` (the same boundary in 2-byte text); new
in round 6, `test_memory_md_renderer_fills_the_byte_budget_and_stops_there[0|-1]`, the store renderer's own boundary
without the pointer: notes that fill MEMORY.md to exactly 25,600 bytes are all listed, and one byte more leaves the
last note out.

### RuleBasedStateMachine (`tests/test_dream_gate_model.py::TestGateMachine`)
The machine drives the real code against a real SQLite store and real transcript files, through a scripted drafter and
judge.
- **`@initialize`:** two runs that both hold every saying, then 2-6 notes.
- **Rules:**
  - `persona_answers`, `note`, `legacy_note` (a quote that moved);
  - `owner_promotes`, `owner_edits`;
  - `owner_redacts_an_event`;
  - `owner_redacts_a_quote_approves_then_puts_it_back` (new: approve must say `stale`, and nothing applies). Since
    round 5 it skips a change whose quote would still check after the redaction, such as a pattern mined while
    that line was redacted. That case broke the rule's premise, not the code (D2, "A false failure");
  - `a_day_passes`, `dream_pass` (forced or not);
  - `owner_approves`, `owner_edits_a_waiting_target_then_approves`;
  - `owner_rejects`, `approving_a_closed_proposal_fails`;
  - new in round 4: `owner_edits_a_merge_target_then_approves` (the other half of a merge's precondition) and
    `owner_touches_a_waiting_pattern_note_then_approves` (edits the note a pattern would refresh, or writes one under
    the topic a new pattern note would take). Both must give `stale`.
  - `dream_pass` also checks (new in round 4) that after a pass that ran, every waiting row still meets the
    machine's own precondition, so revalidation left nothing waiting that cannot apply.
  - new in round 6: `owner_moves_a_waiting_target_then_a_pass_runs`. The owner changes what a waiting change would
    land on (its note, either note of a merge, a pattern's note, or the topic a new pattern note would take), and a
    forced pass runs before any approval. The change must come out `stale` and be listed in the pass's `staled`. The
    other rules that move a target approve at once, so they never let a pass revalidate first.
- **Scripted drafter (changed in round 6).** Its merges now mostly name an active note of the same source type, so
  the script checks pass and merges reach the gate. Before, it picked any shown note, and nearly every merge was
  rejected by the script: at seed 4242, counting the ledger after every pass of the machine, merge rows were
  `rejected` 394 times, `stale` 33 and `waiting` 27, and the new rule never met a waiting merge. With the change, the
  rule met waiting merges at seeds 4242 (2 times), 9191 (4) and 5 (12). One merge in four still names any shown note,
  so the script's rejections stay exercised. (Counts from an instrumented copy,
  `/tmp/claude-0/s/211866069032/scratchpad/dream_r3/ruleprobe/`.)
- **Invariants:**
  - bodies change only through the owner;
  - deletes and promotions only through approval;
  - merges and marks have a cause (new in round 4): a `merged` note has an applied `dedupe` row or an approved model
    merge naming it and the note it went into; a `stale` or `wrong` note has an applied `mark_stale` or `mark_wrong`
    row, and a stale note has expired;
  - gated rows apply only after approval;
  - decisions stick (terminal statuses never change);
  - evidence is append-only;
  - MEMORY.md is within budget;
  - MEMORY.md lists only notes the owner or an approval promoted (new in round 4);
  - each change is filed once (new in round 6): no two gated rows share kind, payload and evidence, so the owner is
    never asked twice about the same change.
- **Settings:** `max_examples=200, stateful_step_count=40` (was 60 and 30, then 100 and 40). The raise to 200 came
  from the mutation runs: at 100 examples, seed 2 missed two gate mutants.
- **Stress:** on the round-3 machine, `2000 examples x 50 steps in 147s`, all invariants held. On the round-5
  machine, 1500 examples x 50 steps passed at seeds 54321, 1 and 2 (D3). On the round-6 machine (new rule, invariant
  and drafter), the same setting with no example database (`dream_r3/stress/`, 12-09 09:26-09:35, while round 6b
  ran): `1 passed` at seed 54321 (170.39s), 1 (152.57s) and 2 (164.56s). The new rule and invariant raised no false
  failure.

### TLA+ spec and checker
`specs/dream_gate.tla` models the gate:
- **Actions:** Draft, Approve, Reject, DreamAuto, OwnerEdit (also standing for the owner redacting a quoted event),
  Revalidate, QuietPass.
- **Mutation-only actions:** DreamApply and Reopen.
- **Invariants:** TypeOK, NoApplyWithoutApproval, ApplyAtMostOnce, NoStaleApply, GatedChangesApproved,
  AppliedWasApproved.
- **Temporal property:** TerminalStable.

`specs/dream_gate.cfg` sets the bound (2 notes, 3 proposals, versions 0..2) and turns every mutation switch off.

**TLC run, 2026-12-15 (owner-approved install).** `python3 scripts/tlc_check.py` runs TLC on the .tla text with every
switch off, then once per mutation with that switch on, and exits 1 unless each verdict is the expected one. The jar
is outside the repo (`TLA2TOOLS_JAR`, default `~/tools/tla/tla2tools.jar`): TLC 2.19 from the v1.7.4 release,
sha256 `936a2620...0e88`. Result (`notes/evidence/tlc-dream-gate.txt`): no error with every switch off, 42,921
distinct states and 200,512 states generated, the same 42,921 states and 200,511 transitions (plus the initial state)
as the transliteration below; each of the 7 mutations reported the property named next to its switch. A nightly
TLC (v1.8.0 tag, build 2026.12.15) gives the same verdicts. Changing one expected property in a copy of the script
made it print "a verdict differs", so the check can fail.

What ran instead is `explore()` in the test file, a breadth-first transliteration of the same actions and properties.
`test_spec_and_checker_stay_in_step` checks that the action, invariant, property and switch names match the .tla and
.cfg.
```
switches off: 42921 states, 200511 transitions, violations={}, 1.1s
DreamAppliesGated -> NoApplyWithoutApproval: Init -> Draft(p0,n0) -> DreamApply(p0)
                     (also GatedChangesApproved, AppliedWasApproved, NoStaleApply)
ApproveIgnoresPrecondition -> NoStaleApply: Init -> Draft(p0,n0) -> DreamAuto(n0) -> Approve(p0)
ApproveTwice -> TerminalStable: Init -> Draft(p0,n0) -> Approve(p0) -> Approve(p0)
ApproveIgnoresPrecondition+ApproveTwice -> ApplyAtMostOnce: Init -> Draft(p0,n0) -> Approve(p0) -> Approve(p0)
RejectAfterApply -> TerminalStable: Init -> Draft(p0,n0) -> Approve(p0) -> Reject(p0)
AutoTouchesGated -> GatedChangesApproved: Init -> DreamAuto(n0)
ReopenStale -> TerminalStable: Init -> Draft(p0,n0) -> DreamAuto(n0) -> Approve(p0) -> Reopen(p0)
```
The transliteration is evidence that the design holds at this bound; TLC now checks the .tla text itself (above), and
the two agree on the state count.

## D2: mutation evidence

Harness: `/tmp/claude-0/s/211866069032/scratchpad/dreamwork/mut/mutate.py`.
- It copies `src/`, `specs/`, the two test files and `pyproject.toml` to `/tmp/dream-mut2-*`, outside the repo.
- It applies one deliberate bug per copy, then runs both test files with `PYTHONPATH=copy/src` and a fixed
  `--hypothesis-seed`.
- A mutant counts as caught when at least one test fails.
- Each run first checks that the unmutated copy passes.

Three rounds of runs:
- **Round 2:** seed 0, before this session's test changes.
- **Gaps:** seed 0, after the new tests, re-running the survivors.
- **Round 3:** seeds 0 and 1, on the final code and tests (before the P4 line example below).

Round 3 result: **`68 of 68 mutant runs caught; missed: none`** (34 mutants x 2 seeds). The unmutated baseline gave
`56 passed` at both seeds.

The "Caught in round 3 by" column uses these short names:
- **P1-P4:** the four properties.
- **machine:** `TestGateMachine`.
- **seeded:** the seeded-store scenario.
- **approval-quotes:** `test_an_approval_needs_quotes_that_still_check_and_decisions_stick`.
- **D5-roles and D5-AST:** the two D5 tests.
- Other names are test names without `test_`.

| Mutant | What it breaks | Round 2 (seed 0) | Gaps (seed 0) | Round 3 (seeds 0, 1) | Caught in round 3 by |
|---|---|---|---|---|---|
| `stamp-not-written` | P1 idempotence: the quiet gate never closes | 1/1 | - | 2/2 | P1, cli_dream_runs_on_the_mock_backend, note_cap_stops_the_pass_and_the_next_pass_continues, precheck_quiet_gate, rewritten_transcript_reselects_the_notes_that_cite_it, second_pass_is_quiet_and_writes_nothing |
| `quiet-gate-open` | P1 a quiet pass writes nothing | 1/1 | - | 2/2 | P1, cli_dream_runs_on_the_mock_backend, second_pass_is_quiet_and_writes_nothing |
| `damage-judged-on-selection` | P1 the verdict on a damaged run depends on the selection | 0/1 | 1/1 | 2/2 | P1 |
| `pre-fix-damaged` | P1 the original _damaged (selection, per row): the bug the property found on 12-08 | 0/1 | 1/1 | 2/2 | P1 |
| `pre-fix-damaged-call` | P1 the original _damaged call and function together | 1/1 | - | 2/2 | P1 |
| `check-row-per-pass` | P1 the model-check cache is keyed per pass, so every pass asks again and adds rows | - | 1/1 | 2/2 | P1, the_model_is_asked_once_about_an_unchanged_note |
| `check-cache-ignored` | cost: the model is asked again about unchanged notes | 1/1 | - | 2/2 | the_model_is_asked_once_about_an_unchanged_note |
| `merge-drops-evidence` | P2 a merge copies no evidence | 1/1 | 1/1 | 2/2 | P2, seeded |
| `merge-copies-one-row` | P2 a merge copies only the first evidence row | 0/1 | 1/1 | 2/2 | P2 |
| `merge-moves-rows` | P2 a merge moves rows instead of copying them | 1/1 | - | 2/2 | P2, machine |
| `model-merge-reversed` | P2 an approved model merge drops the target into the source and loses the link | 0/1 | 1/1 | 2/2 | P2 |
| `dream-applies-gated` | P3 the pass applies model proposals itself | 1/1 | - | 2/2 | D5-AST, P1, P3, machine, seeded, approval-quotes (+3 more) |
| `pattern-auto-applied` | P3 a mined pattern lands as a promoted note without approval | 1/1 | - | 2/2 | D5-AST, P3, machine, seeded, cli_dream_runs_on_the_mock_backend, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `dedupe-promotes` | P3 an auto dedupe also promotes the note it keeps | 1/1 | - | 2/2 | D5-AST, P3, machine |
| `relink-rewrites-body` | P3 a link repair edits the note body | 1/1 | - | 2/2 | D5-AST, P1, P3, machine, seeded, forced_second_pass_is_a_fixpoint_and_asks_the_model_nothing |
| `memory-pointer-ignores-budget` | P4 the wiki pointer is added even when it breaks the budget | 1/1 | - | 2/2 | P4, memory_md_wiki_pointer_only_when_it_fits[196-False], memory_md_wiki_pointer_only_when_it_fits_the_bytes[62-False] |
| `memory-pointer-off-by-one` | P4 the pointer check allows one line too many | 1/1 | - | 2/2 | memory_md_wiki_pointer_only_when_it_fits[196-False] |
| `memory-pointer-checks-lines-only` | P4 the pointer check ignores the byte budget | 0/1 | 1/1 | 2/2 | P4, memory_md_wiki_pointer_only_when_it_fits_the_bytes[62-False] |
| `approve-ignores-precondition` | gate: approve applies a stale change | 1/1 | - | 2/2 | machine, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale |
| `approve-closed-rows` | gate: a decided proposal can be approved again | 1/1 | - | 2/2 | machine, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `reject-applied-rows` | gate: an applied proposal can be rejected | 0/1 | 1/1 | 2/2 | machine, approval-quotes |
| `revalidate-reopens` | gate: a pass reopens stale proposals | 0/1 | 1/1 | 2/2 | machine, approval-quotes |
| `precondition-ignores-quotes` | gate: an approved edit lands although its quotes stopped checking | 0/1 | 1/1 | 2/2 | machine, approval-quotes |
| `wiki-uncapped` | wiki pages capped relative to their sources | 1/1 | - | 2/2 | property_wiki_pages_are_capped_relative_to_their_sources |
| `negation-blind-dedupe` | a negation never merges | 1/1 | - | 2/2 | seeded, property_a_negation_never_merges |
| `dedupe-across-sources` | no merge across source types | 1/1 | - | 2/2 | seeded, merge_never_crosses_source_or_topic, model_proposals_that_fail_script_checks_are_rejected |
| `dry-run-on-real-store` | a dry run writes nothing | 1/1 | - | 2/2 | dry_run_writes_nothing_and_predicts_the_real_pass, property_dry_run_writes_nothing_and_matches_the_real_pass |
| `ambiguous-link-repair` | an ambiguous quote is never re-linked | 1/1 | - | 2/2 | seeded, describe_shows_the_owner_what_an_id_would_change |
| `judge-silence-accepts` | a proposal the judge did not accept never waits | 1/1 | - | 2/2 | judge_rejection_and_silence_both_reject |
| `seed-promotable` | seed/tool/web notes are never promoted | 1/1 | - | 2/2 | seeded, describe_shows_the_owner_what_an_id_would_change |
| `prompt-not-redacted` | no secret reaches the model | 1/1 | - | 2/2 | no_secret_reaches_the_model_the_summary_or_the_log |
| `evidence-unchecked-edit` | a model edit needs quotes that check | 1/1 | - | 2/2 | model_proposals_that_fail_script_checks_are_rejected |
| `drafter-role-renamed` | D5: the drafter runs under another role (and model pin) | 1/1 | - | 2/2 | D5-roles, P1, P2, P3, machine, seeded (+13 more) |
| `judge-skipped` | D5: proposals wait without the judge | 1/1 | - | 2/2 | D5-roles, seeded, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale, describe_shows_the_owner_what_an_id_would_change, judge_rejection_and_silence_both_reject (+1 more) |

Round 2 also had `check-key-has-pass-id`, which no test caught, because it is equivalent: the sequence number it adds
to the cache key does not change between passes. `check-row-per-pass` replaced it.

**Each Bar property fails on a broken copy (round 3, both seeds):**
- **P1:** `stamp-not-written`, `quiet-gate-open`, `damage-judged-on-selection`, `pre-fix-damaged`,
  `pre-fix-damaged-call`, `check-row-per-pass`, `dream-applies-gated`, `relink-rewrites-body`,
  `drafter-role-renamed`.
- **P2:** `merge-drops-evidence`, `merge-copies-one-row`, `merge-moves-rows`, `model-merge-reversed`,
  `drafter-role-renamed`.
- **P3:** `dream-applies-gated`, `pattern-auto-applied`, `dedupe-promotes`, `relink-rewrites-body`,
  `drafter-role-renamed`.
- **P4:** `memory-pointer-ignores-budget`, `memory-pointer-checks-lines-only`, and now `memory-pointer-off-by-one`
  (next paragraph).
- **Machine:** `approve-ignores-precondition`, `approve-closed-rows`, `reject-applied-rows`, `revalidate-reopens`,
  `precondition-ignores-quotes`, `dream-applies-gated`, `pattern-auto-applied`, `dedupe-promotes`,
  `relink-rewrites-body`, `merge-moves-rows`, `drafter-role-renamed`.
- **Spec:** every mutation switch (the TLA section).

**One gap closed after round 3.** `memory-pointer-off-by-one` (the pointer check allows 201 lines) was caught only by
the deterministic `test_memory_md_wiki_pointer_only_when_it_fits[196-False]`. P4 itself passed on it at random. I
added `@example(bodies=["fact0 one long note"], topics=["t"], short=195)` to P4: 196 notes render 198 lines, so the
3-line pointer must be left out. On a copy with the mutant, P4 now fails at seeds 0 and 1 with
`AssertionError: assert (201 <= 200)`. On the real code, the `memory_md` tests pass (`5 passed`).

### Rounds 4 and 5 (12-09): the independent check's two survivors, and more mutants

An independent check reran the 34 mutants above at seed 7, and all were caught. It also wrote 12 mutants of its own.
Two of them survived both dream test files at seeds 0, 1 and 2, and each broke a Bar property:
- **`silent-model-merge` (P3).** The pass applies a judge-accepted model merge itself, right after filing it as
  `waiting`. The checker found a reachable store where a note was merged into a note it does not duplicate, its
  merge proposal ended `stale`, and nobody approved anything. Three checks let it through:
  - P3 let any active note go `merged`, `stale` or `wrong` without asking what caused the change.
  - The machine's `deletes_and_promotions_only_through_approval` allowed `merged`.
  - The AST test did not limit who calls `tx_merge`.
- **`pointer-counts-chars` (P4).** The wiki-pointer check counts characters, not bytes. With mostly 2-byte text,
  MEMORY.md came to 25,653 bytes, over the 25,600 budget. Two things missed it:
  - P4's random text rarely lands in the 61-byte window where this matters.
  - The byte-boundary test used ASCII only.

**What closed them.** Only tests changed; `dream.py`, `memory.py` and the spec did not:
- **P3 asks what caused each status change** (D1 table). A note may go `merged` only with an applied `dedupe` row
  that names it and its `merged_into` note. The two notes must also be duplicates under the automatic rule. `stale`
  needs a `mark_stale` row and an expiry no later than the pass. `wrong` needs a `mark_wrong` row and no quote that
  checks. The checker's fix checked only that a row exists. The cause check is stricter, because a model merge filed
  as a `dedupe` row would pass the row check (mutant `disguised-model-merge` below). The shrunk store the property
  found on the mutant is now P3's `@example`:
  - On the mutant it fails at once: `AssertionError: note 3 went merged with no dedupe row behind it` (`Failing
    explicit example`, 0.34 s).
  - On the real code it passes.
- **The AST test** requires the callers of `tx_merge` to be exactly `{"_dedupe", "_apply"}`.
- **The machine** has a new invariant, `merges_and_marks_have_a_cause`. A merged note needs an applied `dedupe` row
  or an approved model merge naming the note and its target. A stale or wrong note needs its mark row, and a stale
  note must have expired.
- **P4** gets the helper `filling_bodies_2byte`, the `@example` `filling_bodies_2byte(10)`, and a deterministic twin,
  `test_memory_md_wiki_pointer_counts_bytes_not_characters[62-False|63-True]`. On the mutant, P4 fails on the
  explicit example with `AssertionError: assert (48 <= 200 and 25653 <= 25600)`, and so does the twin's
  `[62-False]` case.

**More mutants of my own (set `r4`, 21 in all).** Rather than stop at the checker's two, I wrote mutants aimed at
the same kinds of gap:
- a gated model change landed through an automatic path: silently, as an auto row, or as an auto mark;
- auto steps whose cause does not hold: dedupe of non-duplicates, early stale, wrong despite a good quote;
- the byte and line budgets of the store's own MEMORY.md renderer, and which notes it lists;
- each clause of the gate's precondition, one at a time, and the pass's revalidation of waiting rows.

I ran them in steps, and each survivor led to a new test, or to an argument that the mutant is equivalent:

| Step | What ran | Caught | Survivors, and what closed them |
|---|---|---|---|
| probe 1 | the checker's 12 and my first 12, seed 0 | 22 of 24 | `renderer-counts-chars`: P4 `@example` with 70 notes of 2-byte text. `rechecks-wrong-notes`: equivalent (below) |
| probe 2 | the two survivors and `renderer-lines-off-by-one`, seeds 0, 1 | 4 of 6 | `rechecks-wrong-notes` again; `renderer-lines-off-by-one` was caught at random, and I pinned it with a P4 `@example` of 261 notes |
| round 4 | all 59 mutants (34 + 12 + 13), seeds 3, 4 | 115 of 118 | `merge-precondition-ignores-into` at seed 3 (only the machine caught it, at seed 4): `test_an_approved_merge_lands_only_on_the_two_notes_as_drafted[into]` and the machine rule `owner_edits_a_merge_target_then_approves`. `rechecks-wrong-notes` at both seeds |
| round 4b | `reselects-wrong-notes`, seeds 3, 4 | 2 of 2 | none |
| probe 3 | four precondition clauses and the merge one, seed 0 | 2 of 5 | the three pattern clauses (`pattern-precondition-ignores-mined`, `-new-note`, `-changed-note`): `test_an_approved_pattern_lands_only_while_it_holds_as_drafted` and the machine rule `owner_touches_a_waiting_pattern_note_then_approves`. Rerun (probe 4, seeds 0, 1): 6 of 6 |
| probe 5 | `precondition-ignores-pattern-quotes`, `revalidate-never-stales`, `renderer-lists-unpromoted`, seeds 0, 1 | 2 of 6 | `revalidate-never-stales`: `test_a_pass_marks_a_waiting_change_stale_once_its_note_moved` and the machine's post-pass check. `renderer-lists-unpromoted`: P3's MEMORY.md listing check and the machine invariant `memory_md_lists_only_promoted_notes`. Rerun (probe 6): 6 of 6. The pattern-quotes mutant was caught only by the machine, so I added the `redacted` case to the pattern test |

What the two renderer examples show, on the real code and on the mutants:
- **70 notes of 2-byte text.** The renderer lists 41 of them within the byte budget. Counting characters, it lists
  all 70, which is 42,711 bytes. On the mutant, P4 fails at once with
  `AssertionError: assert (72 <= 200 and 42711 <= 25600)`.
- **261 notes.** The renderer stops at 200 lines. On `renderer-lines-off-by-one`, P4 fails on that example with
  `assert (201 <= 200)`.

**`rechecks-wrong-notes` is equivalent**, so no test can catch it. The mutant re-checks and re-marks `wrong` notes on
every pass. Why that never happens:
- `_select` returns only `active` notes.
- Between selection and the filter the mutant changes, a note can only go `stale` (step 1) or `merged` (step 3),
  never `wrong`.
- So the candidate list never holds a `wrong` note.

An empirical check agrees. A copy that asserts this at the filter passed `test_dream.py`, `test_dream_gate_model.py`,
`test_memory.py` and `test_cli.py` at seeds 0, 1 and 2, with `86 passed, 1 xfailed` each.

As the earlier rounds did with `check-key-has-pass-id`, I added a reachable version, `reselects-wrong-notes`. It also
lets `_select` pick `wrong` notes, so a wrong note due for re-checking is marked again, with a new row, on every
pass. P1 catches it: `AssertionError: with the quiet gate bypassed the pass is not a fixpoint`.

**A harness flaw, fixed for round 5.** Every earlier harness ran both seeds of one mutant in the same copy:
- the previous author's;
- the checker's `mymut.py`;
- mine in round 4.

pytest runs with the copy as its working directory, so the two runs shared one Hypothesis example database
(`.hypothesis/`). A failure found at one seed could then be replayed at the other, and the second seed was not fully
independent. Round 5 gives every (mutant, seed) run, and each baseline, its own copy.

**A false failure in the machine, found by stress and fixed before round 5.** A stress run of the tests as they
then were (seed 54321, no example database; the properties at 300 examples, the negation one at its usual 200; the
machine at 1500 examples x 50 steps) gave `1 failed, 7 passed`. Every `test_property_*` function passed. The
machine failed with `tests/test_dream_gate_model.py:360: AssertionError` (`assert not self._precondition_holds(p)`) in
`owner_redacts_a_quote_approves_then_puts_it_back`. Run alone, the same seed passed.
The cause was the rule's premise, not `dream.py`:
- A pattern mined while the owner had redacted a line quotes that line as it then read: `"[redacted]"`.
- Once the owner puts the line back, the rule may pick that pattern.
- Redacting the line again makes the quote check again, so the rule's premise ("the quote stops checking") is false.
  `approve` then correctly applies the pattern.

`/tmp/claude-0/s/211866069032/scratchpad/dream_r2/repro/redact_race.py` drives the machine by hand in that order. On
the old rule it prints `rule failed: AssertionError()`; on the new one, `rule passed`. The fix adds one clause to the
rule's choice of change, `p["evidence"][0]["quote"] not in "[redacted]"`. It skips exactly the changes whose quote
would still check after the redaction. No assertion changed, and no other rule or invariant did either. After the
fix, the same stress setting passed at seeds 54321, 1 and 2 (D3). What a pattern quoting `"[redacted]"` means for
the owner is in Limits.

**Round 5, the final run, on the final files.** Harness:
`/tmp/claude-0/s/211866069032/scratchpad/dream_r2/mutate_all.py`.
- It imports the author's 34 and the checker's 12 mutant lists unchanged, as data, and adds my 21.
- It copies the current `src/`, `specs/`, the two dream test files and `pyproject.toml` to
  `/tmp/claude-0/s/211866069032/scratchpad/dream_r2/runs/round5-*`, outside the repo.
- It applies one bug per copy and runs both dream test files at a fixed seed.
- Seeds 5 and 6, which no earlier round used.
- Baselines, unmutated: seed 5: `67 passed in 45.54s`; seed 6: `67 passed in 44.12s`.
- The copies hold the final files: `tests/test_dream.py` `4b0ec3ba...`, `tests/test_dream_gate_model.py` `11f9324b...`,
  `dream.py` `72e45efd...`, `memory.py` `ef5de837...` (the D3 hashes).
- A first start of round 5, on the machine file as it was before the rule fix above, was stopped after 36 of 134
  runs (all 36 caught) and restarted on the final files. Only the restarted run counts here.

Result: **132 of 134 mutant runs caught (67 mutants x 2 seeds); missed: `rechecks-wrong-notes` at seeds 5, 6**,
the equivalent mutant above. The other 66 mutants are caught at both seeds, and no run was caught by the machine
alone. In particular:
- The checker's two survivors are caught at both seeds. `silent-model-merge` fails P3, the machine, the AST test
  and the merge test. `pointer-counts-chars` fails P4 (`assert (48 <= 200 and 25653 <= 25600)`) and its byte twin
  (`assert (25601 <= 25600)`).
- `merge-precondition-ignores-into`, which nothing caught at seed 3 in round 4, is caught at both seeds by
  `test_an_approved_merge_lands_only_on_the_two_notes_as_drafted[into]`.
- `precondition-ignores-pattern-quotes`, which only the machine caught in probe 5, is caught at both seeds by the
  `[redacted]` case of the pattern test.

| Mutant | What it breaks | Caught (seeds 5, 6) | Caught by |
|---|---|---|---|
| `silent-model-merge` | P3: the pass applies an accepted model merge itself; the ledger row is filed waiting | 2/2 | P1, P3, machine, D5-AST, an_approved_merge_lands_only_on_the_two_notes_as_drafted[None], an_approved_merge_lands_only_on_the_two_notes_as_drafted[into], an_approved_merge_lands_only_on_the_two_notes_as_drafted[note] |
| `silent-model-delete-as-stale` | P3: the pass hides a note an accepted model delete targets (status stale) | 2/2 | P3, machine, seeded, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `silent-model-delete-as-deleted` | P3: the pass deletes a note an accepted model delete targets | 2/2 | P3, machine, D5-AST, seeded, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `silent-model-edit-public-api` | P3: the pass applies an accepted edit through the store's public update_body | 2/2 | P1, P3, machine, seeded, approval-quotes, a_pass_marks_a_waiting_change_stale_once_its_note_moved, approved_delete_applies_and_a_changed_target_goes_stale (+2 more) |
| `relink-every-pass` | P1: a link repair is re-filed on every pass that sees the moved quote | 2/2 | P1 |
| `pattern-id-per-pass` | P1: a mined pattern gets a new id every pass, so it is filed again | 2/2 | P1, forced_second_pass_is_a_fixpoint_and_asks_the_model_nothing |
| `merge-skips-known-quotes` | P2: a merge skips rows whose quote text the kept note already has (other offset) | 2/2 | P2 |
| `merge-copies-checked-only` | P2: a merge copies only rows whose quote still checks | 2/2 | P2 |
| `pointer-counts-chars` | P4: the wiki-pointer check counts characters, not bytes | 2/2 | P4, memory_md_wiki_pointer_counts_bytes_not_characters[62-False] |
| `pointer-checks-md-lines` | P4: the wiki-pointer line check looks at MEMORY.md without the pointer | 2/2 | P4, memory_md_wiki_pointer_only_when_it_fits[196-False] |
| `merge-precondition-ignores-into` | gate: an approved merge lands although its target changed | 2/2 | machine, an_approved_merge_lands_only_on_the_two_notes_as_drafted[into] |
| `judge-runs-as-dream` | D5: the judge call runs under the drafter role | 2/2 | P1, P2, P3, machine, D5-roles, seeded, approval-quotes (+13 more) |
| `disguised-model-merge` | P3: the pass applies an accepted model merge and files it as an auto dedupe row | 2/2 | P1, P3, D5-AST, an_approved_merge_lands_only_on_the_two_notes_as_drafted[None], an_approved_merge_lands_only_on_the_two_notes_as_drafted[into], an_approved_merge_lands_only_on_the_two_notes_as_drafted[note] |
| `model-delete-as-mark-wrong` | P3: the pass lands an accepted delete as an auto mark_wrong | 2/2 | P3, seeded, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `model-delete-as-mark-stale` | P3: the pass lands an accepted delete as an auto mark_stale | 2/2 | P3, machine, seeded, approval-quotes, approved_delete_applies_and_a_changed_target_goes_stale, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `dedupe-ignores-signature` | P3: the auto dedupe merges any two notes of one topic and source (a model merge) | 2/2 | P3, seeded, approval-quotes, a_pass_marks_a_waiting_change_stale_once_its_note_moved, approved_delete_applies_and_a_changed_target_goes_stale, describe_shows_the_owner_what_an_id_would_change, judge_rejection_and_silence_both_reject (+5 more) |
| `dedupe-ignores-topic` | P3: the auto dedupe merges duplicates across topics | 2/2 | memory_md_wiki_pointer_only_when_it_fits[195-True], memory_md_wiki_pointer_only_when_it_fits[196-False], merge_never_crosses_source_or_topic |
| `mark-stale-at-horizon` | P3: notes are marked stale 14 days before they expire | 2/2 | P3, machine, precheck_quiet_gate, the_model_is_asked_once_about_an_unchanged_note |
| `mark-wrong-on-one-bad-quote` | P3: a note with one good quote and one lost quote is marked wrong | 2/2 | P3 |
| `reject-applies` | gate: rejecting a proposal applies it | 2/2 | machine, D5-AST, owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `index-every-pass` | P1: every pass re-files an index row for every note | 2/2 | P1, seeded, describe_shows_the_owner_what_an_id_would_change, forced_second_pass_is_a_fixpoint_and_asks_the_model_nothing |
| `rechecks-wrong-notes` | P1: wrong notes are re-checked and re-marked on every pass | 0/2 |  |
| `reselects-wrong-notes` | P1: wrong notes are selected and re-marked on every pass (rechecks-wrong-notes made reachable) | 2/2 | P1 |
| `pointer-bytes-off-by-one` | P4: the pointer check allows one byte too many | 2/2 | P4, memory_md_wiki_pointer_counts_bytes_not_characters[62-False], memory_md_wiki_pointer_only_when_it_fits_the_bytes[62-False] |
| `renderer-counts-chars` | P4: the store's MEMORY.md renderer counts characters, not bytes | 2/2 | P4 |
| `approve-ignores-note-before` | gate: an approved change lands although its note changed since drafting | 2/2 | machine, a_pass_marks_a_waiting_change_stale_once_its_note_moved, an_approved_merge_lands_only_on_the_two_notes_as_drafted[note], approved_delete_applies_and_a_changed_target_goes_stale |
| `pattern-precondition-ignores-mined` | gate: an approved pattern lands although the runs no longer show it | 2/2 | an_approved_pattern_lands_only_while_it_holds_as_drafted[runs] |
| `pattern-precondition-ignores-new-note` | gate: an approved new pattern note lands although one appeared since | 2/2 | machine, an_approved_pattern_lands_only_while_it_holds_as_drafted[new_note] |
| `pattern-precondition-ignores-changed-note` | gate: an approved pattern overwrites a pattern note changed since | 2/2 | machine, an_approved_pattern_lands_only_while_it_holds_as_drafted[edited_note] |
| `precondition-ignores-pattern-quotes` | gate: an approved pattern lands although its quotes stopped checking | 2/2 | machine, an_approved_pattern_lands_only_while_it_holds_as_drafted[redacted] |
| `revalidate-never-stales` | gate: a pass leaves proposals whose target changed waiting instead of stale | 2/2 | machine, a_pass_marks_a_waiting_change_stale_once_its_note_moved |
| `renderer-lists-unpromoted` | gate: MEMORY.md lists notes nobody promoted | 2/2 | P3, machine |
| `renderer-lines-off-by-one` | P4: the store's MEMORY.md renderer allows one line too many | 2/2 | P4 |

The 34 mutants of rounds 2 and 3: 68 of 68 runs caught, none missed. What each breaks is in the round-3 table above.
The full per-test list is in `/tmp/claude-0/s/211866069032/scratchpad/dream_r2/round5.json`.

**Each Bar property fails on round-5 copies (both seeds):**
- **P1** (15 at both seeds): `stamp-not-written`, `quiet-gate-open`, `damage-judged-on-selection`, `pre-fix-damaged`,
  `pre-fix-damaged-call`, `check-row-per-pass`, `dream-applies-gated`, `relink-rewrites-body`, `drafter-role-renamed`,
  `silent-model-edit-public-api`, `relink-every-pass`, `pattern-id-per-pass`, `judge-runs-as-dream`,
  `index-every-pass`, `reselects-wrong-notes`. At one seed only: `silent-model-merge`, `disguised-model-merge`.
- **P2** (8 at both seeds): `merge-drops-evidence`, `merge-copies-one-row`, `merge-moves-rows`,
  `model-merge-reversed`, `drafter-role-renamed`, `merge-skips-known-quotes`, `merge-copies-checked-only`,
  `judge-runs-as-dream`.
- **P3** (17 at both seeds): `dream-applies-gated`, `pattern-auto-applied`, `dedupe-promotes`, `relink-rewrites-body`,
  `drafter-role-renamed`, `silent-model-merge`, `silent-model-delete-as-stale`, `silent-model-delete-as-deleted`,
  `silent-model-edit-public-api`, `judge-runs-as-dream`, `disguised-model-merge`, `model-delete-as-mark-wrong`,
  `model-delete-as-mark-stale`, `dedupe-ignores-signature`, `mark-stale-at-horizon`, `mark-wrong-on-one-bad-quote`,
  `renderer-lists-unpromoted`. At one seed only: `dedupe-across-sources`.
- **P4** (8 at both seeds): `memory-pointer-ignores-budget`, `memory-pointer-off-by-one`,
  `memory-pointer-checks-lines-only`, `pointer-counts-chars`, `pointer-checks-md-lines`, `pointer-bytes-off-by-one`,
  `renderer-counts-chars`, `renderer-lines-off-by-one`.
- **machine** (23 at both seeds): `merge-moves-rows`, `dream-applies-gated`, `pattern-auto-applied`,
  `dedupe-promotes`, `relink-rewrites-body`, `approve-ignores-precondition`, `approve-closed-rows`,
  `reject-applied-rows`, `revalidate-reopens`, `precondition-ignores-quotes`, `drafter-role-renamed`,
  `silent-model-merge`, `silent-model-delete-as-stale`, `silent-model-delete-as-deleted`,
  `silent-model-edit-public-api`, `judge-runs-as-dream`, `model-delete-as-mark-stale`, `mark-stale-at-horizon`,
  `reject-applies`, `approve-ignores-note-before`, `pattern-precondition-ignores-new-note`,
  `precondition-ignores-pattern-quotes`, `renderer-lists-unpromoted`. At one seed only:
  `merge-precondition-ignores-into`, `pattern-precondition-ignores-changed-note`, `revalidate-never-stales`.

### Round 6 (12-09): the third check's four survivors

The third independent check (harness `/tmp/claude-0/s/211866069032/scratchpad/chk/mut/mm.py`) reran 14 of the round-5
mutants at a new seed, 4242. It caught 13; the miss was `rechecks-wrong-notes`, which it agreed is equivalent. It also
wrote 19 mutants of its own. Four survived both dream test files at seeds 4242, 9191 and 5, and its deterministic
scenarios (`chk/scen/scen.py`) show each one is reachable. All four were gaps in the tests, not in the code:

| Mutant | What it breaks | Why nothing caught it | What closes it |
|---|---|---|---|
| `renderer-bytes-off-by-one`: `memory.py` compares `size + b > MEMORY_MAX_BYTES + 1` | P4: the store's renderer writes a 25,601-byte MEMORY.md | P4's pinned byte examples sit away from the renderer's own boundary: two test the wiki pointer, one the 2-byte count (41 of 70 notes listed), one the lines. Random text almost never lands on the one byte that matters. My round-4 claim that the renderer's byte budget was covered was wrong. | P4 `@example(bodies=filling_bodies(-1), topics=["t"], short=0)` (the checker's proposed fix) and `test_memory_md_renderer_fills_the_byte_budget_and_stops_there[-1]` |
| `renderer-header-uncounted`: the renderer starts its byte count at 0, not at its `# Memory` header | P4: 25,601 bytes, and up to 25,610 | as above | as above |
| `revalidate-skips-merge`: `_revalidate` never re-checks a merge | gate: a waiting merge whose note the owner edited stays `waiting` after a pass | the revalidation test drafts only an edit. In the machine, nearly every scripted merge failed the script checks, so the post-pass check rarely met a waiting merge | `test_a_pass_marks_every_kind_of_waiting_change_stale_once_its_target_moved[merge-note]` and `[merge-into]`; the machine rule `owner_moves_a_waiting_target_then_a_pass_runs`, with the drafter change (D1) |
| `model-pid-per-pass`: a model change's id includes the pass id | ledger: a delete the owner rejected is filed again, under a new id, once the drafter looks at its note again | no test made the drafter look again at a note with a decided change. The check cache keeps it from re-reading an unchanged note, so P1's forced pass never drafts again. Not a Bar property, but it breaks `reject`'s promise | `test_a_change_the_owner_rejected_or_has_waiting_is_never_filed_again[rejected]` and `[waiting]`; the machine invariant `each_change_is_filed_once` |

Only tests changed. `dream.py` (`72e45efd`), `memory.py` (`ef5de837`) and the spec are byte-identical to round 5. On
the real code the checker's scenarios print what the new tests pin: `renderer boundary free=-1: MEMORY.md 25451
bytes`, `merge revalidation: status after a pass = stale`, and `rejected delete re-asked: delete rows for the note =
[('delete-n9-ef95e69d2e', 'rejected')]`.

**More mutants of my own (set `r6`, 9).** Aimed at the same three kinds of gap:
- revalidation one kind at a time: `revalidate-skips-delete`, `-promote`, `-pattern`, `-edit`, and
  `revalidate-without-mined` (the pass re-checks patterns against nothing mined);
- what a model change's id must depend on: `model-pid-ignores-before` (a change drafted again against an edited note
  reuses the stale row's id, so it is never filed and the owner never sees it) and `model-refiles-known-ids` (the
  pass stops skipping ids already in the ledger);
- the renderer's byte boundary from the other side: `renderer-bytes-strict` (`>=`: a note that fits exactly is left
  out) and `renderer-header-half-counted` (the header's newlines are not counted).

A probe of the new tests alone (`-k`, seed 4242, `dream_r3/probe1.txt`) caught 11 of 12: the checker's four and 7 of
my first 8. The miss, `model-pid-ignores-before`, led to the last block of the revalidation test: where the drafter is
shown the edited note again, the same change drafted against the note as it is now must wait under a new id.

**Catches that hang on random examples.** A mutant caught only by examples Hypothesis generates at random is caught
only at some seeds; the checker's `merge-copies-two-rows` (`tx_merge` copies 2 rows) was caught at 4242 by P2 and
missed at 9191 in round 6. `dream_r3/fragile.py` reads every round-6 log and lists the runs where no deterministic test
and no pinned `@example` failed. Besides `merge-copies-two-rows` it found four older mutants, each caught at both
seeds but only at random. I pinned examples for three of them and for `merge-copies-two-rows` (all in D1's table):
- `merge-copies-two-rows` and `merge-copies-checked-only` (P2): a duplicate with three rows, none shared with the note
  it merges into, merged by the auto dedupe and by an approved model merge; and a duplicate that also cites a quote
  that no longer checks.
- `relink-every-pass` (P1): a volatile note, which every pass selects, whose quote moved.
- `mark-wrong-on-one-bad-quote` (P3): a note with one quote that checks and one that is lost.
- `wiki-uncapped` needs no pin: its mutant fails the wiki property on any store that has a wiki page, which is every
  example (`assert pages`). (Round 7 pins it anyway, open-items C13: a catch that needs any generated example at all
  still rests on Hypothesis generating one.)

Each pin was checked on the real code (it passes) and on its mutant (`dream_r3/probe2.txt`, seed 9191, the three
property tests only): `4 of 4 mutant runs caught`, each by a `Failing explicit example`, for instance `AssertionError:
note 2 merged into 1 without all its evidence` for both merge mutants and `with the quiet gate bypassed the pass is
not a fixpoint` for `relink-every-pass`.

**Round 6, all mutants.** Harness: `/tmp/claude-0/s/211866069032/scratchpad/dream_r3/mut3.py`. It imports the four
earlier mutant lists unchanged, as data (the author's 34, the first check's 12, rounds 4-5's 21, this check's 19),
and adds my 9. Each (mutant, seed) run gets its own copy of `src/`, `specs/`, the two dream test files,
`tests/test_memory.py` and `pyproject.toml` under `dream_r3/runs/`, outside the repo; `test_memory.py` also runs for
`memory.py` mutants. The unmutated copy must pass first at each seed.
- **Round 6, seeds 4242 and 9191** (the checker's seeds), on the files after the four survivors' tests and the machine
  changes, before the five pinned examples above (`tests/test_dream.py` `fd70b874`, `test_dream_gate_model.py`
  `59d14b5b`). Baselines: `76 passed` at each seed. Result: **`187 of 190 mutant runs caught; missed:
  [('merge-copies-two-rows', 9191), ('rechecks-wrong-notes', 4242), ('rechecks-wrong-notes', 9191)]`**. The
  checker's four survivors are caught at both seeds (table). No run was caught by the machine alone.
- **Round 6b, seed 5, on the final files** (`tests/test_dream.py` `e2ee3c1b`, `test_dream_gate_model.py`
  `59d14b5b`, `dream.py` `72e45efd`, `memory.py` `ef5de837`). Baseline: `76 passed in 62.50s`. Result: **`94 of 95 mutant runs caught; missed: [('rechecks-wrong-notes', 5)]`**, the equivalent mutant. No run was caught by the machine alone. `fragile.py` on these logs finds one catch that rests only on random examples, `wiki-uncapped` (it needs no pin, above).

The 28 mutants new since round 5 (the checker's 19 and my 9); "Caught by" joins both rounds:

| Mutant | What it breaks | Round 6 (4242, 9191) | Round 6b (5) | Caught by |
|---|---|---|---|---|
| `wiki-index-counts-passes` (checker2) | P1: the wiki index line counts passes | 2/2 | 1/1 | P1, forced_second_pass_is_a_fixpoint_and_asks_the_model_nothing |
| `link-repair-deletes-old-row` (checker2) | P2: a link repair deletes the old evidence row | 2/2 | 1/1 | P2, machine, seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review |
| `dedupe-reversed` (checker2) | P3: the auto dedupe merges the note it should keep into its duplicate | 2/2 | 1/1 | P3, machine, an_approved_merge_lands_only_on_the_two_notes_as_drafted[None], an_approved_merge_lands_only_on_the_two_notes_as_drafted[into], an_approved_merge_lands_only_on_the_two_notes_as_drafted[note] (+6 more) |
| `silent-unquarantine` (checker2) | P3: the pass sets a quarantined note active when it files a change to it | 2/2 | 1/1 | P1, a_pass_marks_a_waiting_change_stale_once_its_note_moved, an_approval_needs_quotes_that_still_check_and_decisions_stick, approved_delete_applies_and_a_changed_target_goes_stale, describe_shows_the_owner_what_an_id_would_change (+2 more) |
| `silent-promote-public` (checker2) | P3: the pass promotes the note a promote proposal names | 2/2 | 1/1 | P1, P3, machine, every_kind_stale[promote-note] |
| `merge-copies-two-rows` (checker2) | P2: a merge copies at most 2 rows | 1/2 | 1/1 | P2 |
| `pointer-ignores-lines` (checker2) | P4: the wiki-pointer check ignores lines | 2/2 | 1/1 | P4, memory_md_wiki_pointer_only_when_it_fits[196-False] |
| `renderer-header-uncounted` (checker2) | P4: the renderer does not count its header | 2/2 | 1/1 | P4, renderer_byte_budget[-1] |
| `renderer-bytes-off-by-one` (checker2) | P4: the renderer allows one byte too many | 2/2 | 1/1 | P4, renderer_byte_budget[-1] |
| `revalidate-skips-merge` (checker2) | gate: a pass never re-checks a waiting merge | 2/2 | 1/1 | machine, every_kind_stale[merge-into], every_kind_stale[merge-note] |
| `drafter-called-twice` (checker2) | D5: the drafter is called twice a pass | 2/2 | 1/1 | the_model_is_asked_once_about_an_unchanged_note, the_pass_reaches_models_only_as_dream_and_dream_judge_through_the_gateway |
| `mark-wrong-ignores-damage` (checker2) | quarantine despite a damaged transcript | 2/2 | 1/1 | damaged_transcript_quarantines_nothing |
| `stale-mark-unlogged` (checker2) | P3: an expired note goes stale with no ledger row | 2/2 | 1/1 | P3, machine, describe_shows_the_owner_what_an_id_would_change, seeded_store_fixes_wrong_note_merges_duplicates_and_waits_for_review |
| `approved-merge-no-copy` (checker2) | P2: an approved merge copies no evidence | 2/2 | 1/1 | P2, an_approved_merge_lands_only_on_the_two_notes_as_drafted[None], only_approve_applies_gated_changes |
| `precondition-delete-ignores-quotes` (checker2) | gate: an approved delete lands though its quotes stopped checking | 2/2 | 1/1 | machine, an_approval_needs_quotes_that_still_check_and_decisions_stick |
| `open-row-allows-stale` (checker2) | gate: a stale row can be approved | 2/2 | 1/1 | machine, an_approval_needs_quotes_that_still_check_and_decisions_stick, approved_delete_applies_and_a_changed_target_goes_stale, every_kind_stale[delete-note], every_kind_stale[merge-into] (+3 more) |
| `pattern-filed-applied` (checker2) | P3: a mined pattern is filed as applied | 2/2 | 1/1 | P3, machine, an_approved_pattern_lands_only_while_it_holds_as_drafted[None], an_approved_pattern_lands_only_while_it_holds_as_drafted[edited_note], an_approved_pattern_lands_only_while_it_holds_as_drafted[new_note] (+6 more) |
| `model-pid-per-pass` (checker2) | ledger: a model change gets a new id every pass | 2/2 | 1/1 | machine, never_filed_again[rejected], never_filed_again[waiting] |
| `edit-applies-without-status` (checker2) | seeded: an approved fix leaves the note wrong | 2/2 | 1/1 | owner_approval_applies_the_fix_and_a_rejection_keeps_the_note |
| `revalidate-skips-delete` (r6) | gate: a pass never re-checks a waiting delete | 2/2 | 1/1 | machine, every_kind_stale[delete-note] |
| `revalidate-skips-promote` (r6) | gate: a pass never re-checks a waiting promote | 2/2 | 1/1 | machine, every_kind_stale[promote-note] |
| `revalidate-skips-pattern` (r6) | gate: a pass never re-checks a waiting pattern | 2/2 | 1/1 | machine, every_kind_stale[pattern-new_note] |
| `revalidate-skips-edit` (r6) | gate: a pass never re-checks a waiting edit | 2/2 | 1/1 | machine, a_pass_marks_a_waiting_change_stale_once_its_note_moved |
| `model-pid-ignores-before` (r6) | ledger: a model change's id ignores the note it was drafted against | 2/2 | 1/1 | every_kind_stale[delete-note], every_kind_stale[promote-note] |
| `model-refiles-known-ids` (r6) | ledger: the pass re-files ids already in the ledger | 2/2 | 1/1 | never_filed_again[rejected], never_filed_again[waiting] |
| `renderer-bytes-strict` (r6) | P4: the renderer leaves out a note that fits exactly | 2/2 | 1/1 | renderer_byte_budget[0] |
| `revalidate-without-mined` (r6) | gate: a pass re-checks patterns against nothing mined | 2/2 | 1/1 | an_approved_pattern_lands_only_while_it_holds_as_drafted[None], an_approved_pattern_lands_only_while_it_holds_as_drafted[edited_note], an_approved_pattern_lands_only_while_it_holds_as_drafted[new_note], an_approved_pattern_lands_only_while_it_holds_as_drafted[redacted], an_approved_pattern_lands_only_while_it_holds_as_drafted[runs] (+3 more) |
| `renderer-header-half-counted` (r6) | P4: the renderer does not count its header's newlines | 2/2 | 1/1 | P4, renderer_byte_budget[-1] |

The 67 mutants of rounds 2-5 are caught at both seeds of round 6 and in round 6b, except `rechecks-wrong-notes`
(equivalent, D2 above). Their per-test lists are in `dream_r3/round6.json` and `dream_r3/round6b.json`.

**Each Bar property fails on round-6 copies.** Counting the mutants a property fails at all three seeds (4242, 9191 and 5):
- **P1** (17): `check-row-per-pass`, `damage-judged-on-selection`, `drafter-role-renamed`, `dream-applies-gated`,
  `index-every-pass`, `judge-runs-as-dream`, `pattern-id-per-pass`, `pre-fix-damaged`, `pre-fix-damaged-call`,
  `quiet-gate-open`, `relink-every-pass`, `relink-rewrites-body`, `reselects-wrong-notes`,
  `silent-model-edit-public-api`, `silent-unquarantine`, `stamp-not-written`, `wiki-index-counts-passes`.
- **P2** (10, and `merge-copies-two-rows` at 4242 and at 5 on the final files): `approved-merge-no-copy`,
  `drafter-role-renamed`, `judge-runs-as-dream`, `link-repair-deletes-old-row`, `merge-copies-checked-only`,
  `merge-copies-one-row`, `merge-drops-evidence`, `merge-moves-rows`, `merge-skips-known-quotes`,
  `model-merge-reversed`.
- **P3** (21): `dedupe-ignores-signature`, `dedupe-promotes`, `dedupe-reversed`, `disguised-model-merge`,
  `drafter-role-renamed`, `dream-applies-gated`, `judge-runs-as-dream`, `mark-stale-at-horizon`,
  `mark-wrong-on-one-bad-quote`, `model-delete-as-mark-stale`, `model-delete-as-mark-wrong`, `pattern-auto-applied`,
  `pattern-filed-applied`, `relink-rewrites-body`, `renderer-lists-unpromoted`, `silent-model-delete-as-deleted`,
  `silent-model-delete-as-stale`, `silent-model-edit-public-api`, `silent-model-merge`, `silent-promote-public`,
  `stale-mark-unlogged`.
- **P4** (12): `memory-pointer-checks-lines-only`, `memory-pointer-ignores-budget`, `memory-pointer-off-by-one`,
  `pointer-bytes-off-by-one`, `pointer-checks-md-lines`, `pointer-counts-chars`, `pointer-ignores-lines`,
  `renderer-bytes-off-by-one`, `renderer-counts-chars`, `renderer-header-half-counted`, `renderer-header-uncounted`,
  `renderer-lines-off-by-one`.
- **machine** (37), among them every `revalidate-skips-*` mutant but `-pattern` (2 of 3 seeds), the checker's
  `revalidate-skips-merge`, and `model-pid-per-pass` at 2 of 3 seeds (through `each_change_is_filed_once`). The full lists are in `dream_r3/table2.txt`.

## Red-green

The previous agent wrote the tests first:
- **Red 1:** `ERROR collecting tests/test_dream.py` (no module). Saved in `evidence/red-1.txt`, 22:52.
- **Red 2:** a `NotImplementedError` stub gave `FFFF...` with every behaviour test failing, including
  `TestGateMachine` and `test_each_mutation_switch_is_caught[ApproveTwice-ApplyAtMostOnce]` (`evidence/red-2.txt`).
- **Green:** `64 passed in 34.25s` with the CLI and memory tests (`evidence/green-gate.txt`, 23:08).

This session's new behaviour was `describe()`:
- **Red:** `AttributeError: module 'ideasim.dream' has no attribute 'describe'`, giving
  `1 failed, 40 deselected in 5.79s`.
- **Green:** `1 passed, 40 deselected in 0.31s`.

The other tests added this session pin behaviour the code already had, so there is no code-less red run for them.
They were shown to bite on broken copies instead. This holds for the tests added in rounds 4 and 5 too. Each check
fails in round 5 on the mutant it was written for (D2, "Rounds 4 and 5"), at both seeds, and passes on the real code.
The exception is the `[63-True]` case of the 2-byte twin, a control showing that the pointer is still added when it
fits. No mutant was written for it, and only `dedupe-ignores-signature` fails it, as a side effect.
The tests of round 6 also pin behaviour the code already had. Each fails on the mutants it was written for, at every
seed run (D2, "Round 6"), and passes on the real code: the renderer test's `[-1]` case on the checker's two renderer
mutants and `renderer-header-half-counted`, its `[0]` case on `renderer-bytes-strict`; each case of the revalidation
test on its kind's `revalidate-skips-*` mutant, and its re-draft block on `model-pid-ignores-before`; the never-filed
test on `model-pid-per-pass` and `model-refiles-known-ids`; each new pinned example on its mutant (probe 2).
- **The gap tests.** Round 2 (seed 0, before this session's test changes) caught 25 of 34 mutants. Of the 9
  survivors, 8 were real. The ninth, `check-key-has-pass-id`, was an equivalent mutant: the sequence number it adds
  to the cache key does not change between passes. It was replaced by `check-row-per-pass`. After the new tests, each
  of the 8 fails at least one of them, as do `check-row-per-pass` and `merge-drops-evidence` (the "gaps" column in the
  table). The new tests are:
  - `test_an_approval_needs_quotes_that_still_check_and_decisions_stick`;
  - the second P1 example and both P2 examples (with `twin_spec_st`);
  - the byte-boundary P4 example (`filling_bodies`) and the byte test.
- **The D5 tests.** `test_the_pass_reaches_models_only_as_dream_and_dream_judge_through_the_gateway` and
  `test_only_approve_applies_gated_changes` are structural. In round 3 they bite on their own: the AST test fails
  on every mutant that changes a note outside `approve` (`dream-applies-gated`, `pattern-auto-applied`,
  `dedupe-promotes`, `relink-rewrites-body`). The roles test fails on `drafter-role-renamed` and `judge-skipped`.
- **The new machine rule.** Before `owner_redacts_a_quote_approves_then_puts_it_back` existed, the machine alone
  caught 18 of 20 gate-mutant runs at seeds 0 and 1 (100 examples). It missed `revalidate-reopens` at both seeds.
  With the rule (100 examples), it caught `revalidate-reopens` and `precondition-ignores-quotes` at seeds 0 and 1,
  and missed both at seed 2. At 200 examples (the final setting) it catches both at seeds 0-5: seeds 2-5 in one
  run, and seeds 0 and 1 in `machine4` on the final tests (`4 of 4 mutant runs caught`).

## D3: five seeds, and the earlier failure of P1

Final run on the final files of round 6 (12-09 09:20-09:22 UTC, after every change of round 6), by
`/tmp/claude-0/s/211866069032/scratchpad/dream_r3/seeds.sh 61 62 63 64 65`. It copies the live `src/`, `specs/`, the
two dream test files and `pyproject.toml` into one snapshot, hashes it, and runs each seed in its own copy of the
snapshot (no shared Hypothesis example database, and no other agent's edit can land mid-run):
`pytest tests/test_dream.py tests/test_dream_gate_model.py -p no:cacheprovider -o addopts= -q -rN --hypothesis-seed=$s`.
```
seed 61: exit 0 76 passed in 70.53s (0:01:10)
seed 62: exit 0 76 passed in 70.30s (0:01:10)
seed 63: exit 0 76 passed in 75.17s (0:01:15)
seed 64: exit 0 76 passed in 70.52s (0:01:10)
seed 65: exit 0 76 passed in 70.48s (0:01:10)
sha256 of the snapshot: src/ideasim/dream.py 72e45efd, src/ideasim/memory.py ef5de837, tests/test_dream.py e2ee3c1b,
                        tests/test_dream_gate_model.py 59d14b5b, specs/dream_gate.tla dd77d97d, specs/dream_gate.cfg 63926e5c
```
The live files had the same hashes before and after the run. Also green on the final files: the round-6b baseline at
seed 5 (D2) and the full gate (top). Green on the round-6 copies, which lacked only the five pinned examples: the
round-6 baselines at seeds 4242 and 9191, `76 passed` each.

The run before, on the final files of round 5 (12-09 05:55-06:00 UTC, after every test change of rounds 4 and 5,
including the machine rule fix in D2), one process per seed, by
`/tmp/claude-0/s/211866069032/scratchpad/dream_r2/seeds.sh`:
`.venv/bin/pytest tests/test_dream.py tests/test_dream_gate_model.py -p no:cacheprovider -rN --hypothesis-seed=$s`.
```
seed 31: exit 0 67 passed in 44.56s
seed 32: exit 0 67 passed in 57.27s
seed 33: exit 0 67 passed in 65.53s (0:01:05)
seed 34: exit 0 67 passed in 67.48s (0:01:07)
seed 35: exit 0 67 passed in 58.03s
sha256 after the runs: tests/test_dream.py 4b0ec3ba..., tests/test_dream_gate_model.py 11f9324b...,
                       src/ideasim/dream.py 72e45efd..., src/ideasim/memory.py ef5de837... (the final files)
```
Earlier runs in this round, all green:
- Seeds 21-25, `67 passed` each (05:42), on the files as they were just before the machine rule fix. Only
  `tests/test_dream_gate_model.py` differed (`bfe95fd9...`).
- The round-5 baselines (seeds 5 and 6, on copies of the final files): `67 passed` each.
- An intermediate run in round 4, on the files as they were before the precondition tests (58 cases): `58 passed`
  at each of seeds 11-15.
- Stress on the final machine file: 1500 examples x 50 steps, no example database, `1 passed` at seeds 54321
  (132.71s), 1 (110.13s) and 2 (170.98s). Seed 54321 is the one that found the rule's false failure (D2).

The earlier run, on the round-3 files (56 cases):
```
seed 1: exit 0 56 passed in 80.74s (0:01:20)
seed 2: exit 0 56 passed in 77.04s (0:01:17)
seed 3: exit 0 56 passed in 76.95s (0:01:16)
seed 4: exit 0 56 passed in 79.95s (0:01:19)
seed 5: exit 0 56 passed in 78.71s (0:01:18)
```
There was an earlier pass over seeds 1-5 before the P4 example; it also gave 56 passed on each. The `@example`s run on
every seed.

**The earlier failure was another slice editing the tree, and the failure itself was real. It was not a flake.**
On 12-08 the local-backend slice ran the full gate in the shared tree while this slice was writing `dream.py`:
- 23:03:33, 23:04:57 and 23:05:09.170: its gate failed on `test_property_running_twice_equals_running_once`.
- 23:04:11: this slice's own run showed the same failure (`evidence/green-1.txt`). The shrunk example is a run-0
  transcript with three identical sayings and four "Consumers object to the price." notes: one expired, one volatile
  with a lost quote, one with a lost quote, and one owner note. That example is now P1's first `@example`. The
  local-backend runs hit other examples of the same bug (one had a drafter `seed` of 6).
- 23:05:09.657: the fix landed.
- 23:09:27: the next full gate passed with `434 passed, 2 xfailed`.

The cause was a real bug, now fixed. `_damaged` judged whether a run "looks damaged" over the notes the pass had
selected, counting per evidence row. A forced second pass selects different notes, and a re-link adds a row. Either one
changed the verdict, so a note quarantined in one pass was spared in the next, and the pass was not a fixpoint.

The fix judges the run over every active note, counting per (note, quote) pair. The verdict is now a property of the
store. The guards:
- The counterexample is pinned as the first `@example` of P1.
- The exact pre-fix code (mutant `pre-fix-damaged-call`) and its parts (`pre-fix-damaged`,
  `damage-judged-on-selection`) are all caught by P1 (table above).

## D4: memory.py gained new methods only in rounds 1-6; round 7 changes five

Round 7 (12-15) changed existing behaviour on purpose (C5 and C7). AST compare of `git show HEAD:src/ideasim/memory.py`
(commit 79f8c4b) against the working file:
```
existing 38 changed ['__init__', 'promote', 'tx_add_note', 'tx_promote', 'tx_set_body'] removed []
added ['_grams', '_refuse_data', 'clear_memory_md_dirty', 'data_overlap', 'memory_md_dirty', 'promotion_refusal',
       'repair_memory_md', 'tx_mark_memory_md_dirty']
$ git diff --numstat src/ideasim/memory.py
93	2	src/ideasim/memory.py
```
- `__init__` ends with `repair_memory_md()` (C5).
- `promote`, `tx_promote`, `tx_add_note(promoted=True)` and `tx_set_body` of a promoted note raise `NotPromotable`
  when the note would share 40+ characters with seed, tool or web data (C7). Each one checks before it writes, so a
  refusal inside `atomic()` rolls the whole transaction back.
- The two changed lines are the module docstring.

What follows is the record of rounds 1-6.

```
$ git diff --numstat src/ideasim/memory.py
135	0	src/ideasim/memory.py
$ git diff -U0 src/ideasim/memory.py | grep '^@@'
@@ -14,0 +15 @@ from __future__ import annotations      (import hashlib)
@@ -17,0 +19 @@ import sqlite3                           (from contextlib import contextmanager)
@@ -277,0 +280,133 @@ class MemoryStore:              (a block after export_topic_files)
```
An AST comparison of HEAD and the working file finds 23 existing functions, 0 changed. The 15 new ones are:
- `atomic`, `_in_tx`, `current_seq`, `evidence_ok`, `_checked`;
- `tx_add_evidence`, `tx_set_status`, `tx_set_body`, `tx_promote`, `tx_merge`, `tx_add_note`, `tx_reindex`;
- `fts_drift`, `transcript_runs`, `transcript_digest`.

The `tx_*` methods never commit, and they refuse to run outside `atomic()` (BEGIN IMMEDIATE). `.venv/bin/pytest
tests/test_memory.py` gives `11 passed in 5.25s`.

Re-checked in round 6 (12-09 10:13; `memory.py` is unchanged, `ef5de837`): `git diff --numstat HEAD` gives `135 0`.
The checker's AST compare (`chk/astcmp.py`, HEAD against the working file; it counts 27 existing functions where
mine counted 23) gives `existing: 27 changed: [] removed: []`, the same 15 added, and the same module- and
class-level statements. `tests/test_memory.py` with `tests/test_cli.py`: `28 passed, 1 xfailed`.

## D5: models only as `dream` and `dream_judge`; gated changes only through approve(id)

Call sites in `dream.py`:
- Line 788: `gw.call(role, ...)` inside `_call`, the only gateway call.
- Line 827: `_call(gw, "dream", ...)`. Line 864: `_call(gw, "dream_judge", ...)`. Both prompts are redacted.
- Line 1048: `_apply` is defined. Line 1154 is its only call, inside `approve`.
- `tx_set_body`, `tx_promote` and `tx_add_note` appear only inside `_apply`.
- Outside `_apply`, `tx_set_status` sets only `"stale"` (line 550) or `"wrong"` (line 593).
- `tx_merge` is called by the auto dedupe (line 622) and by `_apply` (line 1059).

Tests:
- `test_the_pass_reaches_models_only_as_dream_and_dream_judge_through_the_gateway`: the recorded requests are
  exactly `["dream", "dream_judge"]`, under `PINNED["dream"]` and `PINNED["dream_judge"]`. `gw.by_role()` has only
  those two keys. `approve` and `reject` take no gateway parameter, so a decision is never a model's.
- `test_only_approve_applies_gated_changes` (AST): the set of callers of `_apply` is `{"approve"}`. The body, promote
  and add-note writers sit only inside `_apply`. The callers of `tx_merge` are exactly `{"_dedupe", "_apply"}` (new
  in round 4: before, a merge from any other function went unchecked). Statuses outside `_apply` are only stale or
  wrong. No SQL string in dream.py writes `notes` or `evidence`.
- P3, the state machine and the spec cover the same gate in behaviour. The mutants `drafter-role-renamed`,
  `judge-skipped`, `dream-applies-gated`, `pattern-auto-applied` and `dedupe-promotes` are caught (table).

## D6: the CLI the owner needs

The CLI the owner needs (wired at 12-09 02:38 by the cli.py owner; `--help` on the live tree shows this surface):
```
ideasim dream     --memory M --now ISO [--dry-run] [--force] [--backend mock|claude|...]   # run a pass
ideasim proposals --memory M [--status waiting|applied|rejected|stale|all]                 # list; default waiting
ideasim approve ID --memory M --now ISO        # prints "ID: applied" (rc 0) or "ID: stale" (rc 1); refused: rc 2
ideasim reject  ID --memory M --reason TEXT    # prints "ID: rejected" (rc 0); refused: rc 2
```
`approve` and `reject` build no gateway and call no model. `--now` on approve is used when MEMORY.md is re-rendered.

The exact patch I proposed to `src/ideasim/cli.py`. It was made against the file as it stood at 01:20; the live file
now carries the same commands among other changes:
```diff
--- a/src/ideasim/cli.py
+++ b/src/ideasim/cli.py
@@ -1,4 +1,5 @@
-"""Command line: `ideasim run idea.md`, `ideasim report <run dir>`, `ideasim ingest`, `ideasim dream`, `ideasim serve`.
+"""Command line: `ideasim run idea.md`, `ideasim report <run dir>`, `ideasim ingest`, `ideasim dream`,
+`ideasim proposals`, `ideasim approve <id>`, `ideasim reject <id>`, `ideasim serve`.
 
 Every command runs inside the egress guard: loopback, the model endpoint and the `claude` binary only.
 """
@@ -68,11 +69,45 @@
     from . import dream
     from .memory import MemoryStore
     gw = _gateway(args)
-    res = dream.dream(MemoryStore(Path(args.memory)), gw, now=args.now, dry_run=args.dry_run)
+    res = dream.dream(MemoryStore(Path(args.memory)), gw, now=args.now, dry_run=args.dry_run, force=args.force)
     print(res.summary)
     return 0
 
 
+def cmd_proposals(args) -> int:
+    from . import dream
+    from .memory import MemoryStore
+    rows = dream.proposals(MemoryStore(Path(args.memory)), None if args.status == "all" else args.status)
+    for p in rows:
+        print(dream.describe(p))
+    print(f"{len(rows)} {args.status} proposals")
+    return 0
+
+
+def cmd_approve(args) -> int:
+    from . import dream
+    from .memory import MemoryStore
+    try:
+        out = dream.approve(MemoryStore(Path(args.memory)), args.id, now=args.now)
+    except dream.ProposalError as e:
+        print(f"refused: {e}", file=sys.stderr)
+        return 2
+    print(f"{args.id}: {out}")
+    return 0 if out == "applied" else 1
+
+
+def cmd_reject(args) -> int:
+    from . import dream
+    from .memory import MemoryStore
+    try:
+        dream.reject(MemoryStore(Path(args.memory)), args.id, reason=args.reason)
+    except dream.ProposalError as e:
+        print(f"refused: {e}", file=sys.stderr)
+        return 2
+    print(f"{args.id}: rejected")
+    return 0
+
+
 def cmd_serve(args) -> int:  # pragma: no cover - long-running
     from . import web
     web.serve(Path(args.out), port=args.port)
@@ -113,8 +148,26 @@
     d.add_argument("--memory", default="memory")
     d.add_argument("--now", required=True, help="ISO time used for expiry (keeps runs reproducible)")
     d.add_argument("--dry-run", action="store_true")
+    d.add_argument("--force", action="store_true", help="run even when the quiet gate finds nothing new")
     d.set_defaults(fn=cmd_dream)
 
+    pr = sub.add_parser("proposals", help="list dream-pass proposals for review")
+    pr.add_argument("--memory", default="memory")
+    pr.add_argument("--status", default="waiting", choices=["waiting", "applied", "rejected", "stale", "all"])
+    pr.set_defaults(fn=cmd_proposals)
+
+    ap = sub.add_parser("approve", help="apply one waiting dream proposal (yours to decide; no model is called)")
+    ap.add_argument("id")
+    ap.add_argument("--memory", default="memory")
+    ap.add_argument("--now", required=True, help="ISO time used for expiry when MEMORY.md is re-rendered")
+    ap.set_defaults(fn=cmd_approve)
+
+    rj = sub.add_parser("reject", help="close one waiting dream proposal; the same change is never filed again")
+    rj.add_argument("id")
+    rj.add_argument("--memory", default="memory")
+    rj.add_argument("--reason", required=True)
+    rj.set_defaults(fn=cmd_reject)
+
     s = sub.add_parser("serve", help="local web UI on 127.0.0.1 with a token")
     s.add_argument("--out", default="runs")
     s.add_argument("--port", type=int, default=8765)
```
A suggested test for `tests/test_cli.py` or a new file is in
`/tmp/claude-0/s/211866069032/scratchpad/dreamwork/cli/test_cli_dream_review.py`. It drives two flows on the mock
backend against the seeded store:
- **dream, proposals, approve:** dream, quiet dream, `--force` dream, list, `--status all`, approve, then a second
  approve and a reject (both refused, rc 2).
- **reject:** reject, list rejected, then refused approves of the rejected id and of an unknown id.

I checked it in a temp copy outside the repo: the copy had the patch applied, and its `fixtures/` came from the repo.
```
$ PYTHONPATH=copy/src:copy pytest tests/test_cli_dream_review.py tests/test_cli.py
6 passed in 0.72s                                   (re-run on the final dream.py, 12-09)
without the patch: ideasim: error: unrecognized arguments: --force
```
Against the live tree after the cli.py owner wired it (12-09, after 02:38):
```
$ pytest tests/test_cli.py -k "dream or proposal or approve or reject or review"
2 passed, 16 deselected in 2.00s
$ PYTHONPATH=src:. pytest <scratch>/test_cli_dream_review.py      (my suggested test, outside the repo)
2 passed in 0.42s
```

## Limits

- **MEMORY.md after an approval (closed in round 7, C5).** `approve` still renders after its transaction commits,
  but the commit carries a mark, and the next `MemoryStore` open renders MEMORY.md again. What is left:
  - Until something opens the store again, MEMORY.md stays one change behind. A reader that reads MEMORY.md without
    opening the store sees the old file.
  - Two handles that render at once can still write the file out of order. The mark is cleared only if it still
    holds what the render read, so a later change keeps its mark, and the next open renders again.
  - A crash mid-pass after the script phase commits is repaired the same way. The pass's later phases (model,
    patterns, wiki) are not replayed, so the repaired MEMORY.md shows what the store holds, not what the full pass
    would have made.
  - `promote` and `update_body`, the owner's direct writers, do not mark or render, as before. MEMORY.md follows them
    at the next pass or approval.
- **The machine's reach.** The state machine reaches the two subtlest gate bugs (`revalidate-reopens`,
  `precondition-ignores-quotes`) by chance: 1 seed in 3 missed both at 100 examples, and none of 6 (seeds 0-5) missed
  at 200. Deterministic tests catch both on every seed, so the machine is a second net, not the only one. Round 4
  found the same for the merge target (`merge-precondition-ignores-into`: the machine missed it at seed 3) and for
  the pattern clauses of the precondition. Each now has a deterministic test as well (D2, "Rounds 4 and 5").
  Round 6 found the same for merges once more: until its drafter change, the machine almost never held a waiting
  merge, and even now its new rule meets one only a few times a run (2, 4 and 12 times at seeds 4242, 9191 and 5).
  Deterministic tests cover each gated kind's revalidation (D1).
- **Random catches.** A catch that rests only on examples Hypothesis generates at random holds at some seeds and not
  others (`merge-copies-two-rows`, D2 "Round 6"). `dream_r3/fragile.py` finds such catches in a mutation run's logs;
  after round 6 the only one left unpinned was `wiki-uncapped`, which every generated example catches. Round 7 pins
  it with an `@example` (C13).
- **What the machine's cause check does not check.** `merges_and_marks_have_a_cause` accepts any applied `dedupe` row
  as the cause of a merge; it does not check that the two notes were duplicates, because the owner may edit a merged
  note's body afterwards. P3 checks that, on stores where bodies cannot change. A model merge filed as a `dedupe` row
  (`disguised-model-merge`) is caught by P3 and the AST test, not by the machine.
- **A pattern can quote "[redacted]" (closed in round 7, C6).** Mining now skips a line that contains `[redacted]`,
  in any case, when it picks a quote. What is left:
  - A redaction that leaves no such marker (the owner deletes or rewrites the line) is not seen as a redaction. The
    quote is still verbatim and the gate's quote check still holds, as before.
  - A pattern mined before the owner redacted a line keeps its quote until the pass revalidates it. Revalidation
    then marks it `stale`, as before.
- **Seed text laundered into memory (closed in round 7, C7).** What is left:
  - Only a verbatim run of 40+ characters is caught, after whitespace is folded. A paraphrase, a change of case or
    punctuation, or a shorter run passes. 40 is the task's threshold.
  - A merge copies evidence rows into the kept note and is not checked. MEMORY.md shows only topic and body, which a
    merge does not change, so this does not reach MEMORY.md. The kept note's evidence, the wiki and the `notes/`
    export can still show such a quote.
  - A note promoted before the seed doc was ingested stays promoted. It is refused only when an edit or a pattern
    refresh would touch it.
  - The owner's own `update_body` is not checked: it is the owner's edit, not a promotion.
  - An owner note that quotes 40+ characters of the owner's own seed doc cannot be promoted either. The check does not
    know who wrote the seed text.
  - Each check scans every seed, tool and web chunk, so its cost grows with the total chunk text. I did not measure
    it on a large seed corpus; one would want an index.
- **P3's `wrong` check uses the store.** It reads quotes through `MemoryStore.evidence_ok`, the existing check the
  pass also uses, so a bug in that shared check would not show here. `test_memory.py` covers `check_evidence`,
  which it wraps.
- **TLC.** Not run (no jar). The transliteration is not a substitute for checking the .tla text itself.
- **Pass length.** One pass makes at most two model calls (drafter and judge) and sends at most 12 notes to the model,
  under a 150k-token cap. A capped pass leaves a backlog for the next pass
  (`test_note_cap_stops_the_pass_and_the_next_pass_continues`).

## Integration (12-15): the P3 pins for the final check's two named mutants

The final check named two mutants that P3 catches only through examples Hypothesis generates at random:
- `p3-demote-stale`: `tx_set_status` clears `promoted` when a note goes stale.
- `p3-renderer-lists-inactive`: the store's renderer lists promoted notes of any status except `deleted`.

The integration unit made only these changes, all in tests; `dream.py` and `memory.py` are unchanged (sha256
prefixes `5ca92eb5b701ca8e` and `ef5de837c5e930f6`):

- **Two `@example` pins on `test_property_nothing_gated_applies_without_approval`**, exactly as in
  `/tmp/claude-0/s/211866069032/scratchpad/vdream/p3_pins.diff`:
  - a promoted note expires (it goes stale and must stay promoted);
  - a promoted note is quarantined `wrong` (it must leave MEMORY.md).

  Hypothesis runs every `@example` on every invocation, before any generated example and whatever the seed, so each
  catch below is deterministic. Hypothesis labels such a failure "Failing explicit example".
- **The gate machine's invariant `memory_md_lists_only_promoted_notes` now also requires `status == "active"`.**
  It used to accept a listed note that was promoted but `wrong` or `stale`. It agrees with P3's check of the same
  file, and with the renderer's `WHERE promoted=1 AND status='active'`.

Each mutant was run on its own copy of `src/`, `tests/`, `fixtures/` and `specs/`, against both dream test files
(`integ/dream_mut.py`; logs and JSON under `/tmp/claude-0/s/211866069032/scratchpad/integ/dmut/`):

| Mutant | Seed | Before the pins: caught? (by) | After: caught? (by) |
|---|---|---|---|
| p3-demote-stale | 8181 | **no** | yes (P3, explicit example) |
| p3-demote-stale | 1, 2, 3, 4 | yes (P3, random examples) | yes (P3, explicit example) |
| p3-renderer-lists-inactive | 8181, 1, 2, 3, 4 | yes (P3, random examples) | yes (P3 explicit example, and the machine) |

Totals: before, 9 of 10 runs caught, 0 by an explicit example. After, 10 of 10, all 10 by an explicit example, and
the machine also fails on the renderer mutant at all five seeds. The demote mutant passes the machine's
invariants, so P3's pin is its deterministic catch.

With no mutant, both dream files pass with the pins and the tightened invariant: `76 passed` with the two new
examples. The full gate's result is under "Gate" in `notes/open-items.md`.

## Round 7 (12-15): C5, C6, C7, C13 (code changes)

Unit `dream-memory`: the dream pass writes the owner's long-term memory, every promotion waits for the owner, and a
crash, a redaction or laundered text must not leave memory wrong or leak what the owner hid. Files changed:
`src/ideasim/dream.py`, `src/ideasim/memory.py`, `tests/test_dream.py`, `tests/test_memory.py` and this note.
`tests/test_dream_gate_model.py` is unchanged. Before: commit 79f8c4b (sha256 prefixes `dream.py` `5ca92eb5`,
`memory.py` `ef5de837`). After: `dream.py` `dadddebe`, `memory.py` `785c4817`, `tests/test_memory.py` `72f4852a`,
`tests/test_dream.py` `4107e693`. Scratch: `/tmp/claude-0/s/211866069032/scratchpad/dream_c/` (originals in
`orig/`, the mutant harness `mut.py`, logs in `runs/`).

### C5: MEMORY.md after a crash

- `memory.py`: `tx_mark_memory_md_dirty(now)` writes `meta 'memory_md.dirty' = {"now", "seq"}` inside the caller's
  transaction. `clear_memory_md_dirty(seen)` deletes it only if it still equals `seen`, and refuses to run inside a
  transaction. `repair_memory_md()`, called at the end of `MemoryStore.__init__`, renders again when the mark is set.
- `dream.py`: `approve` marks in the transaction that applies the change; `_pass` marks in its first transaction
  (the script phase). `_write_memory` reads the mark before it renders and clears what it read afterwards.
  `rerender_memory_md` renders as of the mark's `now`, with the wiki pointer, exactly as the cut-off render would.
- Tests (`tests/test_dream.py`):
  - `test_a_crash_between_an_approval_and_its_render_is_repaired_when_the_store_opens`. Two seeded stores run the
    same pass and the same approval; on one, the handle dies (`Crash`, a `BaseException`) when it starts to render.
    The test reads the database: the approval committed (`applied`, pattern note promoted). MEMORY.md is still the
    file from before the approval, byte for byte (the stale file). Opening the store makes it equal, byte for byte,
    to the twin's (the repaired file). A promoted owner note expires on 2026-12-10, after the approval's time
    (12-09) and before the day the test runs, so a repair rendered as of the wall clock would drop it and differ.
    Once in step, an open renders nothing (a byte the test appends stays).
  - `test_a_crash_in_a_pass_after_it_commits_a_change_is_repaired_when_the_store_opens`: the same for a pass that
    quarantines a promoted note and dies at its render.
  - `test_a_render_clears_only_the_mark_it_found`: a second handle marks while the first renders; the mark survives.
  - `test_a_later_render_settles_a_crashed_approval_so_the_next_open_renders_nothing`: a guard; it passes before and
    after.
- Red, on the original code (`red_final.txt`): both crash tests fail at the assertion after the open, for instance
  `test_dream.py:546: assert b'# Memory\n\...' == b"# Memory\n\..."  At index 14 diff: b'r' != b'a'`. The assertion
  just before it, that MEMORY.md equals the stale file, passes there. The mark test fails with
  `AttributeError: 'MemoryStore' object has no attribute 'tx_mark_memory_md_dirty'`.

### C6: mined patterns never quote a redacted line

- `dream.py`: `_redacted(e)` is true when the event text contains `[redacted]` in any case (the owner's redaction,
  and the gateway's `[REDACTED]` for a secret). `mine_patterns` picks each run's quote with `_first_quotable`: the
  best line by the same order as before that is not redacted. A redacted line's score still counts. A run with no
  line left to quote supports the pattern unquoted; a pattern with no quote at all is not mined.
- Tests:
  - `test_a_mined_pattern_never_quotes_a_line_the_owner_redacted`: the quote moves to the next line of the run; the
    pass files the pattern with quotes that check; a line redacted in part (`Students said [REDACTED] in r1`) is
    skipped too; with every candidate line redacted, the pattern is not mined.
  - `test_property_a_redaction_changes_which_lines_a_pattern_quotes_never_what_it_says` (40 examples): redact any
    set of lines; each pattern mined afterwards has the same text as before, at least one quote, no quote of a
    redacted line, and every quote checks.
- Red, on the original code: `assert [('r1', 0, '[...id no in r2')] == [('r1', 1, 'S...id no in r2')]  At index 0
  diff: ('r1', 0, '[redacted]') != ('r1', 1, 'Students said maybe in r1')`. The property found
  `('objecting:Consumers', {'run_id': 'run-0', 'offset': 0, 'quote': '[redacted]'})`.

### C7: seed, tool and web text laundered into a promotable note

- `memory.py`: `LAUNDER_SPAN = 40`. `data_overlap(texts)` looks for a chunk whose `source_type` is not `owner` or
  `run` (so seed, tool and web) that shares 40+ characters verbatim with any of the texts. It compares each text as
  written and with whitespace runs folded to one space, on both sides. `promotion_refusal(topic, body, quotes)`
  names the chunk (source type, doc path, chunk index). `promote`, `tx_promote`, `tx_add_note(promoted=True)` and
  `tx_set_body` of a promoted note (old quotes and new) raise `NotPromotable` before they write.
- `dream.py`: `_data_refusal` asks the store about exactly the text `_apply` would hand it. `_vet` rejects a model
  edit or promote that fails it; `_file_patterns` files such a pattern `rejected` with the reason (`script: its text
  shares 40 or more characters verbatim with seed data (seed.md, chunk 0), so it is never promoted`); `_precondition`
  fails it, so `approve` marks a waiting one `stale` and applies nothing.
- Tests (`tests/test_memory.py`):
  - `test_promote_refuses_a_note_that_shares_40_characters_with_seed_tool_or_web_data`: 36 cases. Source (seed,
    tool, web), note kind (run, owner), place (body, evidence quote), shared span (39, 40, 84). Each case asserts
    first, with `difflib`, that the longest shared run is exactly the span. 39 promotes and reaches MEMORY.md; 40 and
    84 raise `NotPromotable` naming the source, stay unpromoted and stay out of MEMORY.md.
  - `test_the_laundering_check_folds_whitespace_and_leaves_the_owners_own_chunks_alone`: a body whose odd spaces sit
    elsewhere than the seed's is caught only by folding both sides (the test asserts that raw comparison finds under
    40); an owner note quoting the owner's own `owner` chunk promotes.
  - `test_every_promotion_path_refuses_laundered_text_inside_a_transaction`: `tx_promote`, `tx_add_note(promoted)`,
    and `tx_set_body` of a promoted note (a laundered body; a clean body with a laundered quote) each raise inside
    `atomic()`, and the store is unchanged afterwards. An unpromoted note may still carry the text, and the clean
    versions pass.
- Tests (`tests/test_dream.py`):
  - `test_seed_text_laundered_through_persona_answers_never_reaches_memory_md[before|after]`: personas repeat an
    injected seed line. With the seed ingested before the pass, the promote and the mined pattern are filed
    `rejected` with the reason; ingested after, `approve` returns `stale` for both. A later pass files nothing new
    and MEMORY.md never holds the line.
  - `test_an_edit_that_would_put_seed_text_into_a_promoted_note_never_lands[new|old]`: an edit bringing seed text
    into a promoted note, and a clean edit of a promoted note that already quotes seed text, are both filed
    `rejected`.
- Red, on the original code: all 24 cases at span 40 and 84 fail with `Failed: DID NOT RAISE NotPromotable` (the 12
  at span 39 pass, as they should); the dream tests fail with `assert 'applied' == 'stale'` and `('waiting' ==
  'rejected')`; the other two store tests also fail with `DID NOT RAISE NotPromotable` (lines 212 and 239).

Red, all at once: the final three test files against the original `dream.py` and `memory.py` (a copy of the final
snapshot with the two originals put back, seed 0; `red2.txt`): `35 failed, 101 passed in 100.45s`. Every failure is a
new test. The new tests that pass there are the 12 cases at span 39 (they must promote), the wiki property and the
over-cap test (C13 pins a catch the code already made), and the settle guard. Green, the same files on the final
code: see "Gate" below.

### C13: the wiki cap pinned

- `test_property_wiki_pages_are_capped_relative_to_their_sources` gains `@example(spec=WIKI_OVER_CAP, long="abcdefgh "
  * 100)`, a store whose page is over its cap. The test now copies the spec rather than editing it in place (an
  example's dicts are shared by every run), and also checks the cap it reads against the documented formula
  `min(16 KiB, 512 + 1.5 x source bytes)`, not only against `page_cap`.
- `test_a_wiki_page_over_its_cap_is_cut_at_its_cap`: the same spec, built directly; the page says `page cap 557
  bytes`, keeps one item and ends `- ... 2 more not shown (page cap 557 bytes)`.
- M4, with a Hypothesis profile that runs only explicit examples (`plug/explicit_only.py`:
  `settings.register_profile("explicit-only", phases=[Phase.explicit])`), `-k "wiki_pages_are_capped or
  over_its_cap"`, each mutant on its own copy:
  ```
  m4-before (original tests):  baseline rc=0 "1 skipped"   (no explicit example, so Hypothesis runs nothing)
    wiki-uncapped MISSED, page-ignores-cap MISSED, fit-ignores-cap MISSED      0 of 3 mutants caught
  m4-after (round 7 tests):    baseline rc=0 "2 passed"
    wiki-uncapped    caught  2 failed  [both tests]  Failing explicit example: test_property_wiki_pages_...
    page-ignores-cap caught  2 failed  [both tests]  (explicit example)
    fit-ignores-cap  caught  2 failed  [both tests]  (explicit example)       3 of 3 mutants caught
  ```

### Mutants

`mut.py` puts 29 mutants of the round 7 code on their own copies of the snapshot (`src/`, `tests/`, `fixtures/`,
`specs/`) and runs the three test files there, seed 0, Hypothesis's default profile (`runs/all-s0/`, `all-s0.txt`).
Baseline: `135 passed in 123.56s`. Result: **`29 of 29 mutants caught; missed: []`**. The snapshot predates the
restored `def` line below (135 tests, not 136): the restored test's body ran inside the edit test there, so no
catch depends on it.

| Item | Mutant | What it breaks | Failed | Caught by |
|---|---|---|---|---|
| C5 | approve-no-mark | approve does not mark | 1 | crash between an approval and its render |
| C5 | pass-no-mark | the pass does not mark | 1 | crash in a pass after it commits |
| C5 | open-no-repair | opening the store does not repair | 2 | both crash tests |
| C5 | render-never-clears | the render leaves the mark | 4 | crash test, settle guard, two fixpoint tests |
| C5 | repair-at-wall-clock | the repair renders as of the wall clock | 1 | crash between an approval and its render |
| C5 | clear-ignores-seen | the render clears a mark set during it | 1 | a render clears only the mark it found |
| C6 | mining-quotes-redacted | mining quotes redacted lines again | 2 | redacted-line test, redaction property |
| C6 | redacted-case-sensitive | `[REDACTED]` is not seen | 1 | redacted-line test |
| C6 | redacted-whole-line-only | a line redacted in part is not seen | 1 | redacted-line test |
| C6 | redacted-not-counted | a redacted line's score stops counting | 3 | redacted-line test, redaction property, `test_an_approved_pattern_lands_only_while_it_holds_as_drafted[redacted]` (existing) |
| C7 | promote-no-check | `promote` does not check | 25 | the 24 span cases at 40 and 84, whitespace test |
| C7 | tx-promote-no-check | `tx_promote` does not check | 1 | every promotion path |
| C7 | tx-add-note-no-check | `tx_add_note(promoted)` does not check | 1 | every promotion path |
| C7 | tx-set-body-no-check | `tx_set_body` does not check | 1 | every promotion path |
| C7 | span-39 | the span is 39 | 12 | the 12 cases at span 39 |
| C7 | span-41 | the span is 41 | 13 | the 12 cases at span 40, every promotion path |
| C7 | no-fold-note | the note's whitespace is not folded | 1 | whitespace test |
| C7 | no-fold-chunk | the chunk's whitespace is not folded | 1 | whitespace test |
| C7 | owner-chunks-count | owner and run chunks count as data | 1 | whitespace test |
| C7 | quotes-ignored | evidence quotes are not checked | 16 | the 12 quote cases at 40 and 84, laundered through persona answers [before] and [after], edit test [old], every promotion path |
| C7 | body-ignored | the body is not checked | 13 | the 12 body cases at 40 and 84, whitespace test |
| C7 | precondition-no-launder | approve does not re-check | 1 | laundered through persona answers [after] |
| C7 | vet-promote-no-launder | the pass files a laundered promote | 1 | laundered through persona answers [before] |
| C7 | vet-edit-no-launder | the pass files a laundered edit | 2 | edit test [new], [old] |
| C7 | file-patterns-no-launder | the pass files a laundered pattern | 1 | laundered through persona answers [before] |
| C7 | refusal-ignores-old-quotes | an edit's check forgets the note's old quotes | 1 | edit test [old] |
| C13 | wiki-uncapped | `page_cap` returns 10**9 | 2 | wiki property (explicit example), over-cap test |
| C13 | page-ignores-cap | the page writer ignores the cap | 2 | wiki property (explicit example), over-cap test |
| C13 | fit-ignores-cap | every item fits | 2 | wiki property (explicit example), over-cap test |

Seven mutants were caught only after I strengthened a test, which is why those tests have the parts they have:
`repair-at-wall-clock` (the crash test's owner note that expires after the approval's time), `redacted-case-sensitive`
and `redacted-whole-line-only` (the `Students said [REDACTED] in r1` step), `clear-ignores-seen` (the compare-and-clear
test), `no-fold-note` and `no-fold-chunk` (odd whitespace on both sides), `refusal-ignores-old-quotes` (the `[old]`
edit case).

Not run this round: the 95 mutants of rounds 1-6. All 95 still apply to the new files except
`evidence-unchecked-edit`, whose target line moved (the `_vet` edit branch gained the laundering check after it); the
harness's copy of it is re-targeted. With the machine loaded by other agents, a 95-mutant run (about an hour) did not
fit. The tests that caught them are unchanged, except the tightened wiki property, and pass in the gate (below);
whether each still catches its mutant on the new code was not re-run.

### A test I broke and restored

While inserting the C5 tests I dropped the `def` line of
`test_the_pass_reaches_models_only_as_dream_and_dream_judge_through_the_gateway`, so its body ran inside the new
edit test instead of on its own. A collection diff against the original file found it before the gate; the `def`
line is back. An AST compare of every function and class in the three test files, original against final, now
gives: `test_dream.py` 66 defs, none missing, one changed (the wiki property, above); `test_memory.py` 12, none
missing or changed; `test_dream_gate_model.py` 49, none missing or changed. No assertion was removed or loosened.

### Gate (12-15, shared tree)

- Full gate, `bash scripts/check.sh -o addopts= -q -p no:cacheprovider -rfEX`, 04:19-04:24 UTC: `1 failed, 670 passed
  in 288.28s`, exit 1. Rerun 04:24-04:29: `1 failed, 670 passed in 314.61s`, exit 1. No xfail, xpass or skip. Both
  times the one failure is `tests/test_security.py::test_claude_cli_child_gets_the_prompt_on_stdin_and_an_env_without_secrets`:
  `GatewayError: refusing to call the claude CLI for role 'worker' with no system prompt` at
  `src/ideasim/gateway.py:318`, which another unit is changing (the test sends `system=""`). It fails the same way in a
  copy of the live tree with the original `dream.py` and `memory.py` put back (`dream_c/sec/`), so it is not this
  unit's. Every test in the three dream and memory files passed in both runs.
- The unit's three files on the final tree (`pytest tests/test_dream.py tests/test_dream_gate_model.py tests/test_memory.py`,
  `green_final2.txt`): `136 passed in 85.42s`; before this round the same files gave `87 passed`.
- User path, `bash scripts/smoke_cli.sh <empty dir>` (mock backend), 04:19-04:22 UTC: `# result: every step exited as
  expected`, exit 0. Afterwards the smoke store holds no `memory_md.dirty` mark, and MEMORY.md lists the pattern
  note the smoke run approved.

## Round 8 (12-15): the check of round 7

The independent check (round 1 of at most 2) found M1 to M4 met. It found M5 not met because the full gate failed
twice, both times on one test only:
`tests/test_security.py::test_claude_cli_child_gets_the_prompt_on_stdin_and_an_env_without_secrets`. Smoke passed
and no test was weakened. This round changes only this note. The unit's files are byte-identical to round 7 (sha256
prefixes): `dream.py` `dadddebe`, `memory.py` `785c4817`, `tests/test_dream.py` `4107e693`, `tests/test_memory.py`
`72f4852a`, and `tests/test_dream_gate_model.py` `796dc803`, which is the same as at 79f8c4b. Scratch:
`/tmp/claude-0/s/211866069032/scratchpad/dream_r8/`.

### Why the gate fails, and why the fix is not in this unit

- The harness-audit unit's L5 (open item C12) made `ClaudeCLIBackend.__call__` refuse an empty or whitespace-only
  system prompt before the CLI starts (`src/ideasim/gateway.py:317`). The test calls that backend with `system=""`
  (`tests/test_security.py:169`), so it stops at the refusal: `GatewayError: refusing to call the claude CLI for
  role 'worker' with no system prompt`.
- `tests/test_security.py` is byte-identical to 79f8c4b. `gateway.py` changed in this round (`25fde2cb`), and
  neither file is this unit's.
- The harness unit wrote the fix as item 1 under "Changes another owner applies" in
  `notes/audit/harness-audit.md`. It changes `""` to `"sys"` in the three direct `ClaudeCLIBackend` calls of
  `tests/test_security.py` (lines 116, 124 and 169) and leaves every assertion as it is. As a unified diff it is
  `/tmp/claude-0/s/211866069032/scratchpad/hb2/sec/test_security.patch`. It had not been applied when this round
  ran.
- No change to `dream.py`, `memory.py` or this unit's tests can make that test pass. The test builds the backend
  request itself and never touches the memory store or the dream pass.

### Evidence

- **Live tree, gate 1:** `bash scripts/check.sh -o addopts= -q -p no:cacheprovider -rfEXs`, 05:07:43-05:12:47 UTC,
  gave `1 failed, 673 passed in 301.25s`, exit 1 (`gate1.txt`). The one failure is the test above. There was no
  skip, xfail, xpass or error, so all 136 tests in the unit's three files passed.
- **Live tree, gate 2:** the same command, 05:17:36-05:21:52 UTC, gave `1 failed, 673 passed in 253.36s`, exit 1
  (`gate2.txt`), with the same single failure and no skip, xfail, xpass or error.
- **Attribution:** in a copy of the live tree with only `gateway.py` taken from 79f8c4b (`gw79/`),
  `tests/test_security.py` gives `9 passed`.
- **The gate with the harness unit's edit applied** (`patched/`): this is a copy of the live tree taken at 05:12.
  It has `src/`, `tests/`, `fixtures/`, `scripts/` and `specs/`, with `models/` linked. `test_security.patch` was
  applied with `patch -p1`, and `diff` shows exactly the three `""` to `"sys"` lines. After both live gates, every
  `src/ideasim/*.py` and `tests/*.py` still matched the copy except `tests/test_security.py`. The command was the
  copy's `scripts/check.sh` with `PYTHONPATH=<copy>/src` (`ideasim.__file__` resolves into the copy) and the
  repo's `.venv`. It ran 05:12:59-05:17:30 UTC and gave `674 passed in 268.11s`, exit 0, with no skip, xfail, xpass,
  error or scorer warning (`gate_patched.txt`).
- **Smoke:** `bash scripts/smoke_cli.sh <empty dir>`, 05:12:59-05:15:23 UTC, gave `# result: every step exited as
  expected`, exit 0 (`smoke.txt`). All 15 `rc=` lines match their expected codes. Afterwards the smoke store's
  `meta` table holds only `dream.stamp` and `seq`, with no `memory_md.dirty` row. MEMORY.md line 3 lists `[pattern:
  objecting:Consumers]`, the pattern the smoke run approved.

M5 holds for this unit's files once the harness unit's item 1 is applied. It is the only edit that remains, and it
goes to `tests/test_security.py`, a file this unit does not own.

## Round 9 (12-15): the second check of round 7

The independent check (round 2 of at most 2) again found M1 to M4 met and M5 not met. The cause is the one from
round 8, and so is the gate's single failure:
`tests/test_security.py::test_claude_cli_child_gets_the_prompt_on_stdin_and_an_env_without_secrets`. The checker
reached the same result I did: a copy of the live tree with the harness unit's edit applied passed (`674 passed`),
and no test of this unit was weakened.

Between round 8 and this round (checked at 05:38 and 05:53 UTC), no file involved changed. `tests/test_security.py`
is still `8c1105f7`, byte-identical to 79f8c4b. `gateway.py` is still `25fde2cb`, with the L5 refusal at line 317.
The edit is still item 1 under "Changes another owner applies" in `notes/audit/harness-audit.md`, as the patch
`/tmp/claude-0/s/211866069032/scratchpad/hb2/sec/test_security.patch`. This round changes only this note, and the
unit's five files keep their round-7 hashes: `dream.py` `dadddebe`, `memory.py` `785c4817`, `tests/test_dream.py`
`4107e693`, `tests/test_memory.py` `72f4852a`, and `tests/test_dream_gate_model.py` `796dc803` (the last is unchanged
since 79f8c4b). The scratch files are under `/tmp/claude-0/s/211866069032/scratchpad/dream_r9/`.

### Evidence

- **Live tree, gate 1:** the command was `bash scripts/check.sh -o addopts= -q -p no:cacheprovider -rfEXs`. It ran
  05:39:24-05:44:22 UTC and gave `1 failed, 673 passed in 296.12s`, exit 1 (`gate1.txt`). The one failure is the
  test above, stopping at `src/ideasim/gateway.py:318: GatewayError`. There was no skip, xfail, xpass or error. The
  unit's three files collect 136 tests, and every one passed.
- **Live tree, gate 2:** the same command, 05:49:26-05:53:21 UTC, gave `1 failed, 673 passed in 231.52s`, exit 1
  (`gate2.txt`). The failure was the same one, with no skip, xfail, xpass or error.
- **The gate with the edit applied** (`patched/`): this copy of `src/`, `tests/`, `fixtures/`, `scripts/`, `specs/`
  and `pyproject.toml` was taken at 05:40:05, with `models/` and `.venv` linked. After `patch -p1`, `diff` shows
  exactly the three `""` to `"sys"` lines. I ran the copy's `scripts/check.sh` with `PYTHONPATH=<copy>/src`
  (`ideasim.__file__` resolves into the copy) from 05:44:31 to 05:49:23 UTC. It gave `674 passed in 288.78s`,
  exit 0, with no skip, xfail, xpass, error or scorer note (`gate_patched.txt`). At 05:53:27, after both live gates,
  `src/` and `tests/` in the copy still matched the live tree except `tests/test_security.py`. `fixtures/`, `specs/`
  and the `scripts/*.py` files matched too: the only other differences are `.pyc` files.
- **Smoke:** `bash scripts/smoke_cli.sh <empty dir>`, 05:44:31-05:47:13 UTC, printed `# result: every step exited as
  expected`, exit 0 (`smoke.txt`). All 15 `rc=` lines match their expected codes. Afterwards, the smoke store's
  `meta` table (`k`, `v`) holds only `dream.stamp` and `seq`, with no `memory_md.dirty` row. MEMORY.md line 3 lists
  `[pattern: objecting:Consumers]`, the pattern the smoke run approved.
- **Why all three lines of the edit are needed, not just line 169:** the two calls at lines 116 and 124, in
  `test_cost_log_and_errors_redact_a_secret_that_a_model_echoes`, expect a `GatewayError`. Since L5, the refusal
  raises that error before either CLI error path runs, so the check of the two error messages cannot fail. I made a
  mutant of a scratch copy (`vac/`) that drops `redact()` from both CLI error messages (`gateway.py:338` and
  `:340`). With the live test file, that test passes against the mutant. With the patched file, it fails, and the
  unmutated `gateway.py` passes it (`vacuity.txt`). On the live tree, coverage is not lost: the harness unit's
  `tests/test_harness.py::test_the_claude_cli_s_error_messages_are_redacted_on_calls_that_reach_the_cli` also catches
  that mutant (`leak_live_all.txt`). The edit makes the check in the security file run again. The harness audit's
  round-5 entry describes the same vacuity.

As in round 8, M5 holds for this unit's files once the harness unit's item 1 is applied. No change to `dream.py`,
`memory.py` or this unit's tests can make that test pass.

## Round 10 (12-15): the drafter's problem channel (harness audit item 6, finding F7)

**Why.** The pass runs unattended at night. The drafter is the one role that reads the notes together with the
events they cite. It can see what no script checks: an event that is missing or cut short, or two notes that
contradict each other with no event to settle it. Until now its only output was a list of proposals, and an empty list
read as "every note holds", so the owner never learned why a pass filed nothing. The owner's post ("Unhobbling agent
harnesses") says unattended runs need a way to report such problems. The harness audit proposed this change as item 6
under "Changes another owner applies" in `notes/audit/harness-audit.md`.

**What changed** (`src/ideasim/dream.py` only, sha256 `1236e5b7`, was `dadddebe`; `tests/test_dream.py` `530a268a`,
was `4107e693`):
- **Prompt.** `DRAFTER_SYSTEM` gains the audit's one sentence after "an empty list when every note holds.": `If
  something you were shown stops you from checking a note (an event that is missing or cut short, or notes that
  contradict each other with no event to settle it), add "problems":["one sentence for the owner"].` That is 211
  characters, as the audit said. `JUDGE_SYSTEM` and every other string constant are unchanged.
- **`_problems(reply)`.** It reads the drafter's optional `problems` key and returns the warnings:
  - Each problem becomes one warning, `drafter reports a problem: <text>`. Whitespace is collapsed, so each one is a
    single line. The text goes through `gateway.redact` (in `_one_line`) before the line is cut to 300 characters,
    prefix included, so a secret that straddles the cut leaves no prefix of itself behind.
  - At most 5 are kept: the first five that are not blank.
  - A string counts as one problem. Any other value, whether the whole `problems` value or one item of a list, is
    kept as its JSON. A null item, a blank string and an empty value give nothing.
- **`_model_phase`.** The parsed reply is kept, and its problems are added to `res.warnings` before the proposals are
  checked. So a reply that brings only `{"problems": [...]}` still records the usual error and is retried by the next
  pass, and the owner also sees why. The checks on `proposals` are the same as before. Nothing else reads the
  problems: they are not sent to the judge, and they change no proposal, ledger row or `dream_checks` row.
- **`_summary`.** It shows the first five warnings, as before, and also every drafter problem after them, so a pass
  with several damaged transcripts cannot hide the drafter's reason behind `...`. The docstring now names this one
  exception to "ids and counts only": problem text is model text that may name a note. It is redacted and capped on
  one line, as `describe()` treats the text it shows.
- The module docstring's "model" step mentions the channel.

**Where the warnings go (A3).** Nothing new was needed to make them visible. `res.warnings` already reaches two places
the owner reads:
- `_summary`, which `cmd_dream` prints (`cli.py:114`, `print(res.summary)`).
- `_log`, which the pass writes into its `dream_runs` row (`summary` column, `"warnings"`, all of them).

`cli.py` and `tests/test_cli.py` are unchanged. The test that drives `ideasim.cli.main` (below) lives in
`tests/test_dream.py`, next to the existing CLI test of this unit.

**Where this differs from the audit's text, and why:**
- The whole warning line is capped at 300 characters. The audit cut only the problem text, so a line could reach
  327 characters.
- Problems are read even when `proposals` is unusable. A drafter stopped by a broken event may answer with problems
  only, and that is when the owner most needs the reason. The audit read them only after a valid proposal list.
- A non-string item in a list is kept as JSON rather than as Python's `str()`, and null items are skipped. The audit
  used `str(x)`, which would have kept `None` as a problem.
- The summary change above is not in the audit.

**Tests** (all in `tests/test_dream.py`, 20 cases, models scripted through `ScriptedBackend` or `MockSim`):
- `test_the_drafter_prompt_offers_the_problems_key_in_the_shape_the_pass_reads`: the prompt names the three cases.
  The example key it shows, sent back as the reply, becomes the warning `drafter reports a problem: one sentence for
  the owner`.
- `test_each_drafter_problem_becomes_one_warning_line_and_a_reply_without_the_key_gives_none`: `\n`, `\r\n` and
  `\u2028` inside a problem are collapsed. A reply without the key leaves `res.warnings == []` and no `warnings:` line.
- `test_drafter_problems_are_redacted_cut_to_300_characters_and_at_most_5_are_kept`: seven problems. They include a
  secret, a 700-character problem and a secret that straddles character 300. The test checks the exact five warnings,
  and that no `sk-ant-` reaches the result, the summary or the `dream_runs` row.
- `test_a_drafter_problem_in_any_shape_is_reported_and_an_empty_one_is_not` (10 cases): a string, an object, a
  number, a list with an object in it, and six empty shapes.
- `test_a_drafter_that_reports_a_problem_without_proposals_is_heard_and_still_retried`: the error is as before, the
  warning is added, no `dream_checks` row is written, and no model proposal is filed.
- `test_drafter_problems_never_change_what_the_pass_files_or_what_approve_applies` (4 cases): two seeded stores, one
  drafter with problems and one without. Before the pass the two stores are equal. After it, every table and file is
  equal except the pass's own `dream_runs` row: proposals, ledger statuses and reasons, `dream_checks`, notes,
  MEMORY.md, the wiki and the stamp. The judge's prompts are identical, and approving the waiting edit in both leaves
  both stores equal again.
- `test_drafter_problems_show_in_the_summary_even_after_five_other_warnings`: six missing transcripts give six
  warnings before the drafter's. The summary line shows five of them, then the problem, then ` ...`.
- `test_a_drafter_problem_reaches_the_dream_command_s_output_and_the_pass_record`: `ideasim.cli.main(["dream",
  "--backend", "mock", ...])` on the seeded store, with `MockSim._dream` patched to report two problems: a two-line
  one and one with a secret. Both appear on the `warnings:` line of stdout, each on one line and redacted. The
  `dream_runs` row's `warnings` holds exactly those two, and no `sk-ant-` is in stdout or the row.

**Red, then green** (`/tmp/claude-0/s/211866069032/scratchpad/dream_problems/`):
```
# tests first, dream.py as at 3a6b55e                                   (red_tests.txt)
$ pytest tests/test_dream.py -k problem
14 failed, 6 passed, 77 deselected in 1.81s
  the 6 that passed are the "empty shape gives no warning" cases, true before the change as well
  e.g. AssertionError: missing  (the prompt);  assert [] == ['drafter reports a problem: ...'];
       ValueError: not enough values to unpack (expected 1, got 0)  (no warnings: line in the CLI output)
# after the change                                                     (green_tests.txt)
20 passed, 77 deselected in 1.35s
```
The prompt check (`prompt_diff.py`, `prompt_diff.txt`) compares every module-level string constant at 3a6b55e with
the tree. Only `DRAFTER_SYSTEM` changed, plus the new `PROBLEM` constant. The old prompt is a prefix of the new one,
and the 211 added characters are the one sentence. `JUDGE_SYSTEM` is unchanged. The prompt pins in
`tests/test_harness.py` (unchanged file) pass: `11 passed` with `-k "prompt or booster or dream or system"`
(`harness_pins.txt`). Those include `test_no_prompt_uses_boosters_scripted_reasoning_or_effort_wording` and
`test_dream_prompts_ask_for_a_one_sentence_reason_for_the_owner`.

**Mutants** (`mutants.py`). Each one runs all of `tests/test_dream.py` from a scratch copy, with
`PYTHONPATH=<copy>/src`, and the script asserts that `ideasim.__file__` is in the copy. 18 of 18 were caught
(`mutants_run.txt`; `handling-removed` was run again on the final file, in `mut2/`):

| Mutant | Tests that fail |
|---|---|
| `handling-removed` (no problem becomes a warning) | 14, including the CLI test |
| `no-redact` (problem text not redacted) | 2: the cap and redaction test, the CLI test |
| `cut-before-redact` | 1: the cap and redaction test (the straddling secret) |
| `no-300-cap` / `no-5-cap` | 1 each: the cap and redaction test |
| `not-one-line` (newlines kept) | 3 |
| `string-split-into-chars` / `other-type-dropped` / `item-of-other-type-dropped` | 1 / 3 / 4: the shape cases |
| `no-key-warns` (a missing key gives a warning) | 5 |
| `blank-kept` / `null-kept` | 2 / 1: the empty shapes |
| `problem-stops-filing` (a problem ends the model phase) | 5: the 4 "never change" cases, problems-without-proposals |
| `problem-skips-check-rows` (no `dream_checks` row when there are warnings) | 5: the 4 "never change" cases, and the existing `test_property_running_twice_equals_running_once` |
| `problem-goes-to-judge` (problems added to the judge's `why`) | 4: the "never change" cases |
| `only-after-valid-proposals` (the audit's placement) | 1: the problems-without-proposals test |
| `summary-hides-past-five` | 1: the summary test |
| `prompt-sentence-removed` | 1: the prompt test |

Under every mutant but `problem-skips-check-rows`, only the new tests failed. No existing assertion changed:
`git diff --numstat` gives `153 0 tests/test_dream.py`. `tests/test_harness.py`, `src/ideasim/cli.py` and
`tests/test_cli.py` are unchanged.

**Gate and smoke** (shared tree; the backtest unit's uncommitted edits to `backtest.py` and `test_backtest.py` were in
it too):
- `bash scripts/check.sh -o addopts= -q -p no:cacheprovider -rfEXs`, 06:45:49-06:50:06 UTC: `717 passed in
  254.23s`, exit 0. There was no skip, xfail, xpass or error (`gate.txt`). The sha256 of every `src/ideasim/*.py`
  and `tests/*.py` file was the same at the start and the end of the run (`gate_tree_hashes_*.txt`).
- `bash scripts/smoke_cli.sh <empty dir>`, 06:50:20-06:52:12 UTC: `# result: every step exited as expected`, exit 0.
  All 15 `rc=` lines match their expected codes (`smoke2.txt`).
- After the gate, one string in a new test held a literal U+2028 character. I replaced it with the escape `\u2028`,
  which is the same string. `ast.dump` of the file before and after is identical, and `tests/test_dream.py` then
  gave `97 passed` (`test_dream_final.txt`). The mutants ran on `c3429763`, the file before that edit. The gate was
  run again on the final tree, 06:54:05-06:58:42 UTC: `717 passed in 274.61s`, exit 0, with no skip, xfail, xpass or
  error, and no source or test file changed during the run (`gate2.txt`).

**Limits:**
- A note the drafter reported a problem about is still marked checked, as after any reply that parses, so the drafter
  is not asked about it again until the note or its cited event changes. The problem is reported once: in that pass's
  output and in its `dream_runs` row. No CLI command reads `dream_runs`; the owner reads the `ideasim dream` output,
  or the table with sqlite3.
- The drafter sees each event cut at `EVENT_CHARS` (600) with no mark that it was cut. A longer event can therefore
  look "cut short", and the drafter may report the harness's own cut as a problem. Mock runs never show this: in the
  smoke store, none of 4608 events is over 600 characters, and the longest is 69. Real worker answers or seed
  excerpts can be longer. The fix changes the data the drafter is shown, which this round's criteria leave alone, so
  it is proposed to the orchestrator instead.
- A problem is redacted only for the secret patterns `gateway.redact` knows. It is collapsed to one line but not
  otherwise filtered: a control character that is not whitespace, such as an ANSI escape, reaches the terminal. This
  is the same as the model text that `describe()` prints.
- The smoke run's dream pass checks 0 notes (its store holds no notes yet, only patterns to mine), so the smoke
  does not reach the drafter. The CLI path is covered by the CLI test above.

### Applied at integration (12-15, orchestrator): the two limits above

- **Events the pass cuts are marked.** `_shown(corpus, run_id, off)` gives `{"event": text[:EVENT_CHARS]}`, plus
  `"event_cut": true` only when the text is longer than `EVENT_CHARS`. It is used for the drafter's evidence and
  context and for the judge's evidence. `DRAFTER_SYSTEM` gains one sentence of fact after the quote rule: `An event
  longer than 600 characters is shown cut, with "event_cut": true.` A drafter can now tell the harness's cut from an
  event cut short in the transcript. When the cut is what stops it from checking a note, it can still say so, and
  that report is now accurate. Test: `test_an_event_shown_cut_is_marked_so_the_models_can_tell_the_cut_from_the_data`.
  It failed before the change, and it pins the prompt's 600 to `EVENT_CHARS`.
- **No control character reaches the terminal.** `_one_line` now calls `gateway.one_line`. That function collapses
  whitespace, shows each C0 or C1 control character and each bidi control character as U+FFFD, then redacts, then
  cuts. For text without such characters, the output is exactly the old `redact(" ".join(s.split()))[:n]`. This
  covers the drafter's problems, `describe()`, the judge's reasons and the wiki pages. Tests:
  `test_a_drafter_problem_cannot_drive_the_owner_s_terminal` (dream) and
  `test_one_line_text_cannot_drive_the_owner_s_terminal_and_is_redacted_before_the_cut` (gateway). Both failed
  before the change.

### Second integration round (12-15, after an independent spec and standards check)

- **A quote past the cut is shown inside a window around it.** The cut alone left a real gap. A quote past character
  600 passes the script's check, which uses the full event. But the drafter and the judge read an event without the
  quote. The judge's rule is "its quoted evidence, read in its event, supports the change", so it would reject a
  sound proposal. Worse, the drafter could propose deleting a note whose evidence it cannot see.
  - `_shown(corpus, run_id, off, quote)` now shows the `EVENT_CHARS` characters around the quote (clamped to the
    event's end) with `"event_start"`. A quote longer than the window is shown from its start.
  - Both the drafter's and the judge's evidence pass the quote. Context rows have no quote, so they show the first
    600 characters, as before.
  - Tests: `test_a_quote_past_the_cut_is_shown_inside_the_window_around_it` and
    `test_the_drafter_and_the_judge_see_the_window_around_a_cited_quote_past_the_cut`.
- **A missing event is marked.** An event that cannot be read (no such run, offset or line) is
  `{"event": "", "event_missing": true}`, so the drafter can tell it from an empty event. The prompt already invites
  it to report "an event that is missing". Test: `test_an_event_is_shown_whole_up_to_event_chars_and_cut_and_marked_past_it`,
  which also pins the 600/601 boundary.
- **Both prompts state the marks as facts.**
  - `DRAFTER_SYSTEM` says what `event_cut`, `event_start` and `event_missing` mean.
  - `JUDGE_SYSTEM` says what `event_cut` and `event_start` mean, and that a script has checked that each quote is in
    its full event. That is true: `_vet` rejects an edit or a delete whose evidence does not check, and promotes and
    merges carry no evidence.
  - Test: `test_the_models_are_told_what_the_event_marks_mean`, pinned to `EVENT_CHARS`.
- **Format characters too.** `gateway.one_line` now shows every Unicode Cc and Cf character as U+FFFD. Cf covers the
  bidi controls, zero-width characters, U+FEFF and the tag characters that can hide text in a line the owner reviews.
  `_problems` uses the shared `gateway.one_line_items`, which skips an item with nothing visible.


### Third check (2026-12-15)

- **Redact before the window.** `_shown` redacts the whole event, and the quote it looks for, before it cuts the
  600-character window. Before this, a key that straddled either edge of the window was cut first, and the half
  that was shown no longer matched `SECRET_RE`. Test: `test_a_key_that_straddles_either_edge_of_what_is_shown_is_redacted_whole`
  (failed on 56a2be9). The quote is searched in redacted text, so a quote holding a key is still found.
- **The boundary.** A quote that ends exactly at character 600 is in the first part, so no window and no
  `event_start` are added. Test: `test_a_quote_ending_exactly_at_the_cut_is_shown_in_the_first_part`.
- **Kept characters.** `gateway.one_line` keeps the soft hyphen, ZWNJ and ZWJ (`KEPT_FORMAT`); every other Cc, Cf
  and Cs character is shown as U+FFFD. A lone surrogate from a JSON escape no longer makes a print or a store fail.
- **Gateway errors.** A `GatewayError` in a pass becomes one redacted line of at most 300 characters in the summary.
  Test: `test_a_gateway_error_in_a_pass_is_one_line_in_the_summary`.
- **Limit, not changed.** `_check_key` does not re-check notes promoted before the window existed. Their quotes were
  checked against the full event then, as now.

### Fourth check (2026-12-15)

- **Mining skips a line that holds a key.** `_quote` keeps a line's first 100 characters, and the quote must match
  the stored line, so it cannot be redacted. A key crossing character 100 left a part too short for `SECRET_RE`.
  `_redacted` now also counts a line that `redact` would change, so `_first_quotable` passes over it, as it does a
  line the owner redacted. Test: `test_a_mined_pattern_never_quotes_a_line_holding_a_key_even_where_the_quote_cuts_through_it`.
- **The quote search is pinned.** `test_a_quote_holding_a_key_is_found_in_the_redacted_event_and_the_window_is_centred_on_it`
  catches searching for the raw quote and centring by the raw quote's length.
- **Correction to the third check.** The 600-character boundary was already right on 56a2be9; its test is a pin.
- **Limit.** A quote that starts or ends inside a key is not found in the redacted event, and the first part is
  shown. Only a quote that checks against the raw event can do this.

### Fifth check (2026-12-15)

- Transcript lines are read through `gateway.no_lone_surrogates` (the pass's `_load`, `MemoryStore.read_event` and
  `events`), so a store written before replies were decoded that way, or edited by hand, cannot stop a pass. Test:
  `test_a_stored_line_with_a_lone_surrogate_cannot_stop_the_pass`.
- `mine_patterns`' docstring now says a line holding a key is passed over like a redacted one. When every line that
  could be quoted holds a key, the pattern is not mined, as with redacted lines.
