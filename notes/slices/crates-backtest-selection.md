# Slice: crates.io backtest pipeline, part 1 (selection)

Files: `scripts/crates_backtest/` (a package of small modules and `seen_crates.txt`), `tests/crates_fakes.py`,
`tests/test_crates_backtest_*.py`. No other file was edited. The frame is the approved one of 2026-12-15
(`frame.md` in the orchestrator's scratchpad), with the owner's answers to its section 11.

## Answer first

- The selection half of the build is in the repo and tested on fakes: the inclusion rules, the polite client, the
  GitHub search, the page draws, Stage A, Stage B, the stop rules and the extension. The build was not run.
- Hashes to record in the frame before Stage A (sha256, at commit time):
  - `rules_v2.py`: `c0cab1482f7956bdd13ae058022945f8b3b8fc1efef917ecb65cc79203299d6e`
  - `seen_crates.txt`: `c793b3f97a42a9c490c3fbfe85966d47b8ca2e8102e83025644c461253c9013f` (pinned inside
    rules_v2.py, so the first hash covers it)
  - `frame.py` (seed, caps, target, control ratio, User-Agent, rates):
    `b6fcb62e9da365838ba1fa8fe60604dfce45cad8c019ea59d2e73a828e192b2d`
- Part 2 writes the labels (frame section 5), the brief and licence steps (section 6), the items and the command
  that runs the build. `HANDOFF.md` at the worktree root lists what part 2 must do.
- Ten choices the frame does not spell out are listed below. The orchestrator should record them in the frame
  before Stage A, or change them.

## What was built

| Module | What it does |
|---|---|
| `rules_v2.py` | I1 to I8 and the kind rule as pure functions over fetched records, plus `evaluate(record)`. Standard library only, so its hash pins its behaviour. Refuses `seen_crates.txt` if the list's hash changes. |
| `frame.py` | The fixed numbers: seed 20261216, target 90, 120 core pages, extension below 60, 1.2 controls per case, 500 downloads for Stage A, the approved User-Agent, 1 s and 2 s request gaps. |
| `store.py` | Every answer kept as a gzip body plus a JSON note (key, status, sha256, retrieval time). Atomic writes; the sha256 is checked on every read. |
| `client.py` | GET on crates.io and static.crates.io only. Store first, then one request a second at most. Every request is logged in `requests.jsonl` with its UTC time. 200 and 404 are kept. 429, 5xx and dropped connections are retried 4 times (pauses 5, 10, 20, 40 s) and never kept. Any other status stops the build. |
| `github.py` | I6 search through `gh api -X GET search/repositories -f q=...`, 8 repositories a call, 2 s apart (30 a minute). Answers are reused per repository from the store, whatever batch asked first. |
| `listing.py` | Seek tokens as the pilot's seek.py; page times from `random.Random(20261216)`, uniform over the window; crates counted once; the prefilter. |
| `checks.py` | One crate's check in order of cost: seen list and I7 (no request), crate record, README, GitHub search, publisher's crates. Stops at the first failure. |
| `selection.py` | Stage A, Stage B, the stop rules and the extension. Takes a `labeler(check) -> {"y": 0 or 1, ...}`. Writes `pages.jsonl`, `prefiltered.jsonl`, `candidates.jsonl`, `labels.jsonl`, `selection.json`, and appends `runs.jsonl`. |
| `final.py` | The final draw within kind and the weights with Wilson intervals (section 4), as pure functions for part 2. |
| `smoke.py` | A guarded real-network check (below). |

## What I measured

- **The rules reproduce the pilot.** I re-judged the pilot's stored records with rules_v2 (local files, all seen
  crates, no network). Agreement: I2 65 of 65, I3 65 of 65, I4 50 of 50, I5b 65 of 65, I5 46 of 49. All 3 I5
  differences are the new `\bfork of\b` pattern, which the frame adds.
- **I4b reads the README's markdown form.** On that form (pilot `brief.html_to_md`) it removes 5 of the 47 pilot
  READMEs, the frame's count. On plain prose it removes 4, and on raw HTML 11. So rules_v2 uses the markdown form.
- **Strict readings change nothing on the pilot.** None of the 108 stored pilot first versions lacks line counts
  (I5b) or a publisher (I8).
- **Seek tokens** equal the pilot's own tokens for its page times (from its request log).
- **The lazy pipeline makes the same selection as a literal reading.** A test reference re-applies
  `rules_v2.evaluate` to every Stage A crate after every page. On a made-up crates.io of 1,514 crates, in 4 cases
  (target reached, core cap, extension then target, extension cap), the stop page, stop reason, cases, controls and
  Stage B length are the same.
- **GitHub calls stay batched.** In those 4 cases the pipeline asked about 16 to 52 repositories in 2 to 8 calls.
  The frame's estimate for the real build is about 60 calls; the batching should keep it under that.
- **Resume.** A second run on the same folder made 0 requests and wrote the same bytes. A build stopped halfway
  and resumed made exactly the clean run's requests, each once, and wrote the same files apart from retrieval times.
- **Real-network smoke** (2026-12-16, 4 requests in all): a 10-crate listing page at the pilot's page time
  2026-09-26T23:29:35Z (all 10 crates in seen_crates.txt), then agentchan's record, its README and one GitHub
  search. Requests ran 1.00 s apart with the approved User-Agent. The answers match the pilot's record: first
  publish 2026-09-26T21:11:16Z, repository created 2026-09-26T21:04:47Z, MIT, kind tool, 1,220 prose characters,
  459 code lines. A re-run made no request. I8 was not tried on the real network, because a publisher's crate list
  shows other crates' download counts.
- **Mutants.** 18 deliberate bugs, one at a time, each caught by a test: no request gap, no store lookup, keeping a
  500, 9 repositories a call, dropping a re-upload pattern, I8 off by one, I6 date off by a day, I4b on raw HTML,
  no extended window in draws, no early settle before the target check, Stage A at 900 downloads, I7 not re-judged
  after each page, quota without the 1.2, extension without the wider I1 window, a wrong Stage B salt, I8 paging
  stopped early, no largest-remainder fix in the final draw, and the smoke keeping an unseen page. The I7 mutant
  first got through; a targeted test now catches it.
- **Tests:** 155 in `tests/test_crates_backtest_*.py`, 2.6 s, no network.

## Choices the frame does not spell out

1. **Extension.** After 120 core pages with fewer than 60 eligible successes: up to 120 more pages
   (`EXTENSION_PAGES`), draws 121 onward from the same random stream, T uniform over the whole extended window
   (2026-07-01 to 2026-10-15). I1 then uses the extended window for every crate, earlier pages included. The target
   stays 90. The frame says neither the number of extra pages nor the draw window.
2. **I7 owner** comes from the listing's current repository URL (lower-cased): the only repository known for every
   prefiltered crate. A tie on created_at goes to the lower name.
3. **I5b** fails a first version with no line counts, and **I8** fails one with no publisher. Neither case occurs in
   the 108 pilot records.
4. A crate record that does not list all its versions **stops the build** rather than guess the first version.
5. A crate whose record returns 404 (deleted after listing) fails, recorded as "crate record not found".
6. Seek-token microseconds are **rounded to the nearest**. The pilot's whole-second times give the same tokens.
7. **Final draw:** "the total number of cases" is read as the sum of n_k after n_k = min(cases_k, controls_k), and
   the scale-down uses largest remainders to land on exactly 90.
8. **I6:** a repository missing from an answer GitHub marks incomplete is asked again alone; if still missing it
   counts as not found (kept, `repo_unverified`).
9. **Stage B look-ahead:** to fill a GitHub call, Stage B checks the next crates in sha256 order early. Crates past
   the stop point may have their record and README fetched, but they are not part of Stage B and get no label.
10. Matching is case-blind for the `github.com` host, for SPDX operators and for the I3 sub-crate suffixes (the
    pilot matched suffixes on the name as written), and runs of spaces inside an SPDX `WITH` are treated as one.

## Blindness

- No page time drawn with seed 20261216 was fetched. Tests compute the seeded draws offline to check the draw logic.
- The smoke reads only pilot page times and seen crates. If a page holds an unseen crate, its stored copy is deleted
  unread and the smoke stops. No download count is printed or kept in any output except the raw store.
- `candidates.jsonl` holds no label and no download count; labels are in `labels.jsonl`. The blind read of 20
  candidates (frame section 7.6) should hide the `stage_a` field, which tells a crate had 500 downloads or more.

## Not done here

Labels, briefs, licence fetches, items, the build command, the leakage probe and the freeze are part 2 and later.
