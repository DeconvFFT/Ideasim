# Slice: crates.io backtest pipeline (parts 1 and 2)

Files: `scripts/crates_backtest/` (a package of small modules and `seen_crates.txt`), `tests/crates_fakes.py`,
`tests/test_crates_backtest_*.py`. Part 1 (selection) is described in detail in `crates-backtest-selection.md`.
This note covers both parts. The frame is the approved one of 2026-12-15 with the owner's answers to its section 11.

## Answer first

- The whole build is in the repo and tested on fakes: selection (part 1), then labels, the blind read, briefs,
  licence check, items, the final draw and the recompute (part 2). One command runs each stage. The build was not run.
- Hashes (sha256, at commit time):
  - `rules_v2.py`: `c0cab1482f7956bdd13ae058022945f8b3b8fc1efef917ecb65cc79203299d6e` (unchanged since part 1)
  - `frame.py`: `b6fcb62e9da365838ba1fa8fe60604dfce45cad8c019ea59d2e73a828e192b2d` (unchanged since part 1)
  - `brief.py`: `913a4389961153685f508bd44b8f72003822f12c1045a9441107c0e4d97f4ff0` (the port of the pilot's
    `reg/bin/brief.py`, which is `24354a34...`)
  - `label.py`: `86b19e8540d419dc238d31b8ef83a7a6d62a5b0e83f91557c34fda0ec944ad86`
  - Every item records the rules_v2, frame, brief and label hashes in its provenance.
- **Acceptance on real data.** mido reproduces: S = 9, raw = 63. oxijolt's raw count reproduces (7,734), but its
  S is 7,512, not 5,499. The reason is below: 5,499 is the pilot's lumped approximation, which the frame's own
  correction (c) retires. y = 1 and S >= 1,650 either way. The frame's acceptance line should read 7,512.
- **`ideasim backtest freeze` and `verify` accept a `licences/` folder.** No change to `backtest.py` was needed. The
  manifest does not cover the licence files, but each item's provenance holds its licence file's sha256, and the
  manifest covers `items.jsonl`. `items.licence_problems(set_dir)` reports a missing, changed or extra licence file.
- 16 choices the frame does not spell out are listed at the end, for the orchestrator to record or change.

## Modules

| Module | What it does |
|---|---|
| `label.py` | The label of section 5. S per version and per date, exact, for failures too. Dates from X - 89 on come from the crate-level downloads endpoint (5 newest versions) and the per-version endpoint for the rest; older dates from the archive files. `extra_downloads` is never read. Gap dates wait, never imputed. Sensitivity labels and the spike flag go in the label. |
| `brief.py` | The pilot's brief rules, unchanged. The one change: it returns the dropped traction sentences (the scrub log), not only their count. |
| `licence.py` | Fetches the first version's `.crate`, unpacks only root licence files and `Cargo.toml` into a new empty folder as untrusted data, matches the text against the declared licence, and builds the `licence` string. |
| `items.py` | One harness item per crate: fields, sources and provenance of section 6, launch-time features and the section 8 flags. Checks the licence files against the provenance. |
| `blind.py` | The blind read of section 7.6: 20 eligible candidates in a fixed random order, with stage, rank, downloads and labels hidden. |
| `recompute.py` | Every label again from the archive alone. Refuses to start before the last horizon date's archive file is due. |
| `build.py` | The one driver, with a dry run. |

## How to run it

All stages take `--out DIR` (the build folder). Each reads the raw store first, so a stopped stage resumes when run
again. `--dry-run` prints the planned requests of every stage from what the folder holds, and makes none.

```
PY=/home/user/Ideasim/.venv/bin/python
$PY scripts/crates_backtest/build.py select --out DIR --dry-run
$PY scripts/crates_backtest/build.py select --out DIR --expect-rules-sha256 c0cab1482f79...  # the full hash
$PY scripts/crates_backtest/build.py labels --out DIR    # exit 75: some count waits; it prints until when
$PY scripts/crates_backtest/build.py blind --out DIR     # a person then fills in DIR/blind/read.json
$PY scripts/crates_backtest/build.py briefs --out DIR --split-seed SEED
ideasim backtest probe DIR/probe --out runs              # writes runs/backtest/probe-probe/leakage.jsonl
$PY scripts/crates_backtest/build.py final --out DIR --leakage runs/backtest/probe-probe/leakage.jsonl \
    --spdx-texts SPDX_DIR                                # SPDX standard texts, <id>.txt
ideasim backtest freeze DIR/set --seed SEED
ideasim backtest verify DIR/set
$PY scripts/crates_backtest/build.py recompute --out DIR # after 2027-03-14
```

- `select` refuses to start without the rules hash the frame records. Run it by 2026-12-18 UTC: then no S in the
  core window needs a date that neither the API nor the archive holds.
- `labels` fills every count that waited for an archive file. Raw counts of crates launched on the first two or three
  days of the window wait at most 2 days.
- `briefs` refuses to start until every `real_offer` in `blind/read.json` is true or false. It writes the split seed
  to `split_seed.json` before writing the probe set, and refuses a different seed later.
- `final` refuses a set under 75 cases or 75 controls (owner's answer 3) unless `--min-per-class` says less. It never
  rewrites a frozen set.

## What is tested

- 201 tests pass in `tests/test_crates_backtest_*.py` plus the line-length test, in about 8 s, with no network:
  155 from part 1 and 44 new ones (label 15, brief 5, licence 8, build 16), plus 2 line-length tests.
- The made-up crates.io (`FakeRegistry`, `FakeCratesWorldFull` in `tests/crates_fakes.py`) serves downloads the
  way crates.io does: 5 versions itemised, the rest only per version, archive files that appear at date + 91 days,
  23:30 UTC, and `.crate` packages with or without licence files.
- One test runs every stage on the made-up crates.io, then loads `items.jsonl` with `ideasim.backtest.load_items`,
  freezes it with `freeze`, and verifies it with `ideasim backtest verify`, with the `licences/` folder in place.
- Other tests cover: exact S and raw by hand, the `+` in version numbers, archive files fetched once, the two-day
  gap (wait, never impute), a due archive file that is missing, the settle guard, inclusive thresholds, a version
  published on D0+59, downloads of an unlisted version, the proven y, the sources and provenance of every item,
  equal cases and controls within each kind, the probe drops and the licence rebalance, the blind guard and what the
  blind read hides, the split seed, the floor of 75, the recompute, the dry run and the script's `--help`.
- Unpacking is tested with links, `..` paths, files below the root, a non-gzip file, a missing package and the
  size limits.
- **Mutants.** 35 deliberate bugs in the part 2 modules, one at a time. 34 are caught. 10 of those first got
  through, and each now has a test (thresholds, a version on D0+59, the 6,000-character cap, the 3,000-character
  flag, a changed label, a frozen set, a probed item that changed, a raw disagreement in the recompute, an unlisted
  version, the sensitivity threshold). The one left is equivalent: starting S at D0+2 instead of D0+3 changes
  nothing, because the first version's own spike days already cover D0 to D0+2.
- **Brief port.** On the 67 READMEs stored by the pilot, the port gives the same text and the same number of dropped
  sentences as the pilot's `brief.py` (67 of 67, offline).

## Acceptance on real data (2026-12-16)

- 12 requests, 1.00 s apart, 01:27:41 to 01:27:52 UTC, both crates in `seen_crates.txt`: oxijolt's record, its
  crate-level downloads and 8 per-version downloads; mido's record and its crate-level downloads. No archive file
  was needed. A re-run from the store made 0 requests and gave the same numbers.
- mido: D0 2026-09-20, 4 versions in the horizon, all itemised. S = 9, raw = 63, y = 0. Same as the frame.
- oxijolt: D0 2026-10-04, 11 versions in the horizon, 8 of them lumped by the crate-level endpoint. Raw = 7,734,
  the same as the frame. S = 7,512, y = 1, spike flag false (the top 3 dates hold 2,773).
- **Why S is not 5,499.** The pilot's `outcome.stats`, run on today's stored answer, still gives 5,499, so the data
  did not change. The pilot had only the lumped total for the 8 older versions. On any date when one of them was 0 to
  2 days old, it left out the whole lumped total. The frame's rule leaves out only that version's own downloads.
  The other versions' downloads on those dates add up to 2,013: 10-09 4, 10-10 67, 10-11 127, 10-12 51,
  10-21 1,212, 10-22 4, 10-23 11, 10-27 82, 10-28 448, 10-29 7. 5,499 + 2,013 = 7,512.
- **Licence check on the same two crates** (2 more requests, 01:40:58 and 01:41:06 UTC):
  - oxijolt 0.4.0+jolt-5.6.0 (declared "MIT OR Apache-2.0"): the package (553,996 bytes) has no licence file at its
    root, so the item would use the SPDX text and be flagged `licence_text_source: spdx`. The package URL needs the
    `+` written as `%2B`; it returned 200.
  - mido 0.4.0 (declared MIT): the package (101,457 bytes) has a `LICENSE` that reads as MIT, so the check is
    "match", and the holder comes from its copyright line.
  - A stand-in SPDX folder was used for oxijolt in the scratchpad. No licence text was committed or printed.

## Request budget

- Frame section 9: about 1,500 crates.io requests at 1 a second (about 30 minutes) and about 60 GitHub searches.
- Labels: 1 crate-level downloads call per labelled crate, plus 1 call per horizon version the crate-level endpoint
  lumps (oxijolt: 8; mido: 0).
- Archive files: none for S if `select` runs by 2026-12-18 UTC. Raw counts of crates launched in the first days of
  the window need up to 3 files (about 3.3 MB each), fetched by `labels`. If the extension runs, crates launched in
  July and August need archive files for their whole horizon: up to about 80 files (about 265 MB).
- Final: 1 package per drawn item (up to 180, plus redraws), and the reverse dependencies of each success (up to 90
  calls, more for a crate with many dependents). Briefs and the blind read make no request.
- Recompute (after 2027-03-14): 1 archive file per horizon date, about 87 files (about 290 MB) for the core window.

## Choices the frame does not spell out (part 2)

1. **Proven y while S waits.** If S needs a gap date, y = 1 is proven when S over the readable days is already 500
   or more, and y = 0 when all-time downloads are under 500 (the frame's shortcut). Then the label carries y,
   `y_proof`, S None and `S_wait`, and `labels` fills S later. Otherwise the label waits.
2. All-time downloads prove y = 0 only if the crate record was read once the horizon settled (D0+61, 00:00 UTC).
3. **Settle guard.** No downloads request before D0+61, 00:00 UTC. In the core window this has passed already.
4. Each API answer covers dates from its own retrieval date minus 89 days, with a 10-minute margin around midnight.
   An archive file is asked for from date + 91 days, 23:45 UTC (15 minutes after it should appear). A due file that
   returns 404 is not kept and is asked for again a day later.
5. Horizon downloads of a version the crate record does not list stop the label with an error (never an undercount).
6. **Licence mismatch.** An item whose licence text reads as an undeclared licence is dropped, and the draw is redone
   within kind in the same sha256 order. A text that matches no known licence is kept and listed in `final.json`.
7. Texts that are the same licence count as a match: MIT for MIT-0, ISC for 0BSD, BSD-2 for BSD-3, Apache-2.0 for
   Apache-2.0 WITH LLVM-exception, and the reverse.
8. **Holder.** The first copyright line that is not a template placeholder, with years and e-mail addresses removed;
   else the names in `Cargo.toml` authors; else the publisher's login.
9. **Self-use flag.** A success none of whose reverse dependencies were published by someone other than the crate's
   own publishers. "Owner" is read as publisher; the crates.io owners list is not fetched.
10. **Publisher's crates before launch:** the I8 listing total minus the crates created at or after launch, from the
    stored I8 pages (no new request).
11. **Blind guard.** `briefs` refuses to start before the blind read is recorded, and records its sha256.
12. **Split seed** is written down at `briefs`, before the probe, and cannot change.
13. **Floor of 75 per class**, checked before any package is fetched and again after licence redraws.
14. `final` checks that each drawn item equals the item the probe saw (title, brief, category, definition, date,
    outcome).
15. **SPDX texts** are supplied by whoever runs `final` (`--spdx-texts`, files `<id>.txt` from SPDX license-list-data).
    The client fetches only crates.io and static.crates.io. oxijolt is one crate that needs it.
16. A package over 20 MiB, or one that unpacks to more than 600 MiB or 50,000 files, stops `final` with an error for
    the orchestrator to decide. A licence file over 1 MiB is skipped and logged.

## Blindness

- No page drawn with seed 20261216 was fetched. Part 2's real requests touched only oxijolt and mido, both in
  `seen_crates.txt`. Tests use made-up crates and made-up README and licence text.
- The blind read page shows name, kind, first version, publish date, description and brief. It hides the stage
  (Stage A means 500 or more all-time downloads), the Stage B rank, downloads and labels, and it reads no labels.

## Not done here

The build itself, the leakage probe with real models, the split and the freeze. Reverse dependencies were not tried on
the real network.
