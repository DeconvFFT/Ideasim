# Frame to build: first releases on crates.io, 2026-09-17 to 2026-10-14, organic downloads at day 60

Written 2026-12-15; owner answers and the frozen hashes added 2026-12-16 (sections 2 and 11). Base: the design
work for registries, GitHub and Hugging Face (scratch notes, not in the repo), with four corrections from re-checking
(section 10). Everything below is fixed before any label of the build set is
read. The 47 pilot crates and every other crate whose download count was seen during design are barred from the
set (rule I1, list in `seen_crates.txt`), so rules added after the pilot were still written without seeing any build
label.

## 0. Why this frame

| | GitHub launches | HF Spaces | crates.io first releases |
|---|---|---|---|
| 1. launch at or after 07-01, fixed horizon passed, timestamped label | yes on paper. Success labels need stargazer timestamps, and this environment refuses them (re-checked: per-repo REST and GraphQL both refused). 0 of 7 pilot successes has an exact label | yes. Label rerun for 2026-09-02 came out identical | yes. S rerun for oxijolt and mido came out identical (section 10) |
| 2. binary, fixed, the same for all | yes | yes. Day set and clone screen were changed on the dev days | yes. T was set before any eligible label |
| 3. real launches, no leaking filter | yes | yes, but the pool is mostly hobby demos | yes |
| 4. brief as at launch, licence | yes (README at most 7 days after creation) | yes, but the card brief is a tagline of 60 characters or less | yes. The README as crates.io rendered it at publish, which cannot change |
| 5. at least 30 per class, measured | yes (search counts reproduced) | yes, but only just (about 48 sealed positives, estimated from 18 calibration items) | yes. 12 successes and 34 failures labelled exactly in 700 crates; about 340 successes estimated in the window |
| 6. offer that personas can judge | yes (widest range of offers) | no (tagline plus model ids; reach and model hype drive likes) | yes, for developer personas only |

crates.io is the only frame that passes all six and can be labelled exactly from the hosts allowed here. Its brief
is also the most tamper-proof: a file published with the release that cannot change. GitHub would give more
product-like pitches, but it can only be built on the owner's machine (owner answer 2 keeps crates.io).

## 1. Unit, launch, window

- **Unit:** one crate on crates.io. **Launch L:** the `created_at` of its first version (its first publish).
  **D0:** the UTC date of L.
- **Window:** D0 from 2026-09-17 to 2026-10-14 inclusive. That is 2.5 months or more after the June 2026 training
  cutoff, and every horizon (D0+59) ends by 2026-12-12.
- **Pre-declared extension (the only one allowed):** if 120 pages (section 3) give fewer than 60 eligible successes,
  extend the window back to D0 = 2026-07-01, using the archive (section 5) for older dates. No rule or threshold
  changes with it.

## 2. Inclusion criteria (frozen as `scripts/crates_backtest/rules_v2.py` before Stage A)

Frozen 2026-12-16, before Stage A. sha256 of each file the build reads its rules from:

| file | sha256 |
|---|---|
| `scripts/crates_backtest/rules_v2.py` (I1 to I8, the kind rule; pins `seen_crates.txt`) | `c0cab1482f7956bdd13ae058022945f8b3b8fc1efef917ecb65cc79203299d6e` |
| `scripts/crates_backtest/seen_crates.txt` | `c793b3f97a42a9c490c3fbfe85966d47b8ca2e8102e83025644c461253c9013f` |
| `scripts/crates_backtest/frame.py` (seed, page caps, target, control ratio, User-Agent, request gaps) | `b6fcb62e9da365838ba1fa8fe60604dfce45cad8c019ea59d2e73a828e192b2d` |
| `scripts/crates_backtest/brief.py` (section 6) | `913a4389961153685f508bd44b8f72003822f12c1045a9441107c0e4d97f4ff0` |
| `scripts/crates_backtest/label.py` (section 5) | `86b19e8540d419dc238d31b8ef83a7a6d62a5b0e83f91557c34fda0ec944ad86` |

Seed: 20261216. Where these rules leave a choice open, the build follows the choices written in
`notes/slices/crates-backtest-selection.md` and `notes/slices/crates-backtest.md`, adopted with this freeze.

All rules read only the first version's record (`GET /api/v1/crates/<name>` -> `versions[]`, the one with the
earliest `created_at`, yanked or not), its README at publish, and GitHub search for the repository's creation date.
Nothing measured after launch (download, version, yank or star counts) decides inclusion.

| rule | test |
|---|---|
| I1 | D0 in the window. The crate is not in `scripts/crates_backtest/seen_crates.txt` (1,100 crates whose download figures were seen during design: the designer's 7 pilot pages, 2 judge pages, and detail and calibration records) |
| I2 | The first version's `license` is an SPDX expression in which every identifier is in {MIT, Apache-2.0, Apache-2.0 WITH LLVM-exception, BSD-2-Clause, BSD-3-Clause, ISC, Zlib, 0BSD, Unlicense, CC0-1.0, MIT-0, BSL-1.0, BlueOak-1.0.0} |
| I3 | Main crate of its own GitHub repository. The first version's `repository` is `github.com/<o>/<r>`. `norm(name) == norm(r)`, where norm lowercases, maps `_` to `-` and strips a `rust-`/`rs-` prefix and a `-rs`/`.rs`/`-rust` suffix. The name has none of the sub-crate suffixes listed in `rules_v2.SUBCRATE_SUFFIX` |
| I4 | The first version has a README (`readme_path` set; the static file at `https://static.crates.io/readmes/<name>/<name>-<num>.html` returns 200) with at least 1,000 characters of prose once code, HTML, images and URLs are removed. The first version's `description` is not empty |
| I4b (new) | The README prose is English: at least 300 letters, at least 90 percent of them ASCII Latin, and an English stop-word share of at least 0.12. This is `rules_v2.i4b`, read on the README in its markdown form (`brief.html_to_md`), the only form that gives the pilot's count: it removed 5 of the 47 pilot READMEs |
| I5 | Not a non-offer. No match on the name, the first version's description, or the first 600 characters of README prose for the `rules_v2.EXCLUDE` list (placeholder, reserved, do not use, internal only, homework/course assignment, tutorial, exercises, my first, for learning, project/starter template, boilerplate, starter kit, dummy, ...). New patterns, taken from GitHub amendment 2: `\bfork of\b`, `\bforked from\b`, `\bmirror of\b`, `\bre-?upload\b`, `\b(formerly\|previously) (known as\|called\|published as)\b`, `\brenamed from\b` |
| I5b | The first version is not a name reservation: `num` does not start with `0.0.0`, and `linecounts.total_code_lines >= 100` |
| I6 | The repository is not an older project or a fork. GitHub search `q = "repo:o1/r1 repo:o2/r2 ... fork:true"` (at most 8 repos per call) returns `created_at` and `fork`. Exclude if `created_at < 2026-07-01T00:00Z` or `fork` is true (`fork:true` is new: without it search hides forks, and they would pass as "not found"). A repository search cannot find is kept and flagged `repo_unverified`, so a later deletion never removes an item |
| I7 | One item per repository owner `<o>`, judged without labels: among **all** prefiltered crates on the processed pages, only the one with the earliest `created_at` for each owner can be an item. If that crate then fails I2 to I8, the owner contributes nothing |
| I8 (new) | Not a bulk publisher. The first version's `published_by.id` owns at most 9 other crates whose `created_at` falls in [L - 30 days, L) (`GET /api/v1/crates?user_id=<id>&sort=new&per_page=100`). Checked only for candidates that pass I1 to I7 |

Kind (also the `category` field): `bin_names` of the first version not empty -> "Developer tool (Rust CLI/app)";
empty -> "Developer library (Rust)".

## 3. Listing candidates (the query)

- Listing endpoint: `GET https://crates.io/api/v1/crates?sort=new&per_page=100&seek=<t>`. Here
  `t = base64url(JSON [epoch microseconds of a time T, 2147483647])` with padding stripped (`listing.py`). It
  returns the 100 crates created just before T, newest first. Plain page numbers above about 1,000 are refused.
- Draws: `rng = random.Random(20261216)`. The pilot used 20261215, so the pilot times are not drawn again. Draw
  `T = rng.uniform(2026-09-17T00:00Z, 2026-10-15T00:00Z)` (epoch seconds) and read one page per draw, in draw order.
  Crates already seen on an earlier page are counted once.
- Prefilter, on listing data only and used only to choose which crates get a detail call: I3 applied to the listing's
  `name` and current `repository`. On the pilot pages 145 of 700 crates passed; on the judge's page 28 of 100.
- Client: one request per second (crates.io crawler policy), a fixed User-Agent, and every request logged with its
  time.

## 4. Sampling (case-control within kind)

- **Stage A, all successes on the drawn pages (cases).** On each page, every prefiltered crate whose listing
  all-time `downloads >= 500` gets the full I1 to I8 check and an exact label. S can never exceed all-time downloads,
  so this finds every success on the page. All-time downloads only decide which crates get checked first. They never
  put a crate in or out of the frame, and crates that turn out to be y = 0 are not used as failures here. Process
  pages in draw order and stop after the page on which the count of eligible y = 1 crates reaches 90, or after 120
  pages (then apply the extension rule in section 1). The extension draws up to 120 more pages, as draws 121 onward
  of the same random stream, with T uniform over the whole extended window (2026-07-01 to 2026-10-15); I1 then uses
  the extended window for every crate, earlier pages included, and the target stays 90.
- **Stage B, random failures (controls) from the same pages.** Sort every prefiltered crate on the processed pages
  by `sha256("20261216:" + name)`, whatever its downloads, and check and label them in that order. An eligible
  y = 0 crate joins its kind's control list until each kind has 1.2 times as many controls as it has cases. Every
  crate checked in Stage B (y = 1 ones included) is kept for the prevalence estimate.
- **Final draw (after the leakage probe, section 8).** For each kind k, set n_k = min(cases_k, controls_k). Take n_k
  of each class in sha256 order. If the total number of cases is above 90, scale the n_k down in proportion. Expected
  result: about 75 to 90 per class (roughly 85 percent libraries), 150 to 180 items in all, which is above the spec's
  range as the owner approved.
- **Why balance within kind:** libraries collect downloads from other crates that depend on them, and tools do not
  (pilot: 10 of 23 libraries succeeded against 2 of 24 tools). Balancing removes a counting artefact that a scorer
  could exploit without judging the pitch. As a result, the harness's category base-rate baseline is flat (AUROC
  0.5). Owner answer 3 keeps this balance.
- **Weights:** π̂_k is the share of eligible Stage B crates of kind k with y = 1 (Wilson 95 percent CI). Item weights
  are π̂_k / 0.5 for cases and (1 - π̂_k) / 0.5 for controls, times kind k's share of eligible Stage B crates. They
  are used for Brier, for population-weighted AUROC, and for any base rate. Plain AUROC uses no weights.
- **Split:** the harness's own seeded split (per outcome class, sha256 order, 0.4 / 0.3 / 0.3), with the seed
  written down before labels are joined to briefs.

## 5. Outcome definition, horizon, and how the label is measured

- `outcome_definition`, the same string on every item:
  "y = 1 if organic downloads S >= 500, where S = sum over versions v and UTC dates t in [D0+3, D0+59] of crates.io
  daily downloads(v, t), leaving out each version's own publish date and the two following dates; D0 = UTC date of
  the crate's first publish. Fixed 2026-12-15 before any eligible label was read."
- Horizon: dates D0 to D0+59 (60 UTC days). `outcome_date` = D0+59. `outcome_value` = S, an exact integer for every
  item, failures included.
- **Daily counts, per version v of the crate (all versions created by D0+59, yanked ones included):**
  - Dates at or after X - 89, where X is the UTC build date. Use `GET /api/v1/crates/<name>/downloads`; it itemises
    the 5 newest versions. For each other version use `GET /api/v1/crates/<name>/<num>/downloads` (checked: it
    returns that version's own daily rows). Never use the lumped `extra_downloads`.
  - Dates at or before X - 92. Use the archive `https://static.crates.io/archive/version-downloads/<date>.csv` (rows
    `version_id,downloads`). A file appears at date + 91 days, 23:30 UTC (checked: 2026-08-15 returns 200,
    last-modified 2026-11-14 23:30). Fetch each needed date once and keep its sha256.
  - **Gap (correction to the registries design):** on any build day, dates X - 91 and X - 90 are in neither source.
    If an item needs such a date, wait for the archive file (at most 2 days). Never impute.
- Spike rule: for version v published on date p_v, leave out its counts on p_v, p_v + 1 and p_v + 2. Leave out every
  date before D0 + 3.
- Shortcut that is still exact: all-time downloads below 500 already prove y = 0, but S is still computed (one series
  call) so `outcome_value` is exact.
- Sensitivity labels (stored in provenance, never used to select): S >= 1,650 (the first-registered T), and raw
  downloads over D0 to D0+59 >= 1,000.
- Reproducibility: store every raw response (gzip, sha256, retrieval time). Once archive files exist for every
  horizon date (the last, 2026-12-12, appears 2027-03-13 23:30 UTC; `recompute.py` refuses to start before), recompute
  S for all items from the archive alone and report any disagreement. The owner asked for this after 2027-03-14.

## 6. The brief (as it stood at launch) and the licence check

- Source: the first version's README as crates.io rendered it at publish,
  `https://static.crates.io/readmes/<name>/<name>-<num>.html`. It is packaged with the release and cannot be edited
  later. Never use a later README or the crate's current description.
- Text: built by `scripts/crates_backtest/brief.py`, a port of the pilot's `brief.py` (sha256 `24354a34...`) with its
  rules unchanged; it gives the pilot's text for 67 of 67 stored pilot READMEs.
  HTML becomes markdown; code blocks are cut to 12 lines; images and badges are removed (shields.io badges are live
  counters), as are URLs. Sentences matching `brief.TRACTION` are dropped and logged. The text is capped at 6,000
  characters at a line boundary, ending "[README truncated]". It starts with the line
  "**<name> <num>** (Rust crate, first release on crates.io). <first-version description>".
- Item fields: `id` "crates-<name>"; `title` <name>; `category` the kind; `brief` is front matter (title, category),
  then `## Arm: main`, then the text above; `synthetic` false.
- `sources`:
  - `https://crates.io/crates/<name>/<num>` (first release, publish time, publisher)
  - the README static URL ("README as rendered at first publish")
  - the downloads API URLs with retrieval time
  - the archive files used
  - the first version's repository URL, with the creation date GitHub search returned
- Licence check:
  1. I2 on the first version's declared licence.
  2. Fetch the first version's package `https://static.crates.io/crates/<name>/<name>-<num>.crate` (its `dl_path`).
     Unpack it into a new, empty folder and treat it as untrusted data. Read the `LICEN[CS]E*`, `COPYING*` and
     `NOTICE*` files at the package root, plus `Cargo.toml` `authors`. Confirm the text matches the declared licence
     (`licence.licence_from_text`). Store the text as `licences/crates-<name>.txt`.
  3. `licence` = "<SPDX>; README text (c) <holder>, used under <MIT if offered, else the first permissive id>;
     licence text in licences/crates-<name>.txt". The holder is the copyright line of the licence file, else
     `authors`, else the publisher's login.
  4. If the package has no licence file, keep the item with the SPDX standard text and flag
     `licence_text_source: spdx` (owner answer 5; stored as `provenance.licence.text_source`). The SPDX
     standard texts come from a folder of `<id>.txt` files given to the build (`--spdx-texts`).
  5. This fetch adds one download on the build date, after every horizon, so no label moves.
- `provenance`: stage (A or B) and Stage B rank; seed and page time; rules_v2 sha256; retrieval times and raw hashes;
  scrub log; the I6 result (`repo_unverified` if not found); the I8 count; kind and weight. It also holds these
  launch-time features, for extra baselines: README prose length, first version number, how many crates the
  publisher owned before L, and the GitHub owner type (org or user).

## 7. Leakage rules

1. **Time.** D0 is 2026-09-17 or later. The repository was created on or after 2026-07-01 (I6). Re-uploads, forks
   and renamed older projects are excluded (I5, I6).
2. **Brief.** Only the README rendered at first publish. No live badges or URLs. Traction sentences are removed and
   logged. In the pilot the filter dropped nothing in 47 READMEs, as expected for a first release.
3. **Inclusion.** No post-launch count decides inclusion. Listing data is used only for the prefilter (name and
   current repository) and to order Stage A. All-time downloads never put an item in or out.
4. **Seen items.** Every crate in `seen_crates.txt` is barred (I1).
5. **Model probe (spec rule).** Run the harness leak probe (`backtest probe`) on every candidate before freezing.
   Drop any item a pinned model can name the outcome of, then rebalance within kind by sha256 order.
6. **Blindness.** rules_v2 and the seed are frozen and hashed before Stage A. Before labels are joined, read 20
   randomly chosen eligible candidates with their stage and downloads hidden, and record whether each is a real
   offer. Record any disagreement, and change no rule after labels are joined.
7. **Category** comes from the first version's `bin_names`, so it is known at launch.

## 8. Pre-registered secondary analyses (reported, never used to select)

- **Self-use cut.** Flag successes with no reverse dependency (`/api/v1/crates/<name>/reverse_dependencies`) from
  another owner. Report AUROC without them. In the pilot, loqui's dependents were its own author's crates, and
  bake-readme is part of its author's tool family.
- **Spike cut** (the counterpart of GitHub's fake-star audit). Flag a success when more than half of S falls on 3 or
  fewer dates. Report AUROC without the flagged items.
- **Other cuts:** AUROC within each kind; AUROC weighted to the population; user-owned repositories only (the brand
  cut); README prose of 3,000 characters or more (the hard cut); the two sensitivity labels.
- **Launch-time baselines** next to the harness's (single call, base rate, random): README length, publisher's earlier
  crate count (reach), and owner type.

## 9. Build steps and cost

1. Write `scripts/crates_backtest/rules_v2.py` (I1 to I8 above), and record its sha256 and the seed in this file.
   Done 2026-12-16 (section 2). The build is one command per stage: `python scripts/crates_backtest/build.py
   select|labels|blind|briefs|final|recompute --out <dir> [--dry-run]`, with its output under `private/`.
2. Stage A. About 53 pages are expected for 90 eligible successes (pilot: 1.71 per 100 crates). That is about 230
   case checks of 3 requests each.
3. Stage B. About 220 control checks of 2 to 3 requests each.
4. Search calls: GitHub search for I6, about 60 calls at no more than 30 a minute. I8 calls: about 200.
5. Package fetches for the licence check: about 180.
6. Total: about 1,500 crates.io requests at one per second (about 30 minutes) plus about 60 GitHub search calls.
   The owner approved this budget (owner answer 1).
7. Leakage probe, rebalance, split, freeze with manifest, and back up `SEALED_LEDGER.jsonl`.

## 10. Measured supply and the re-checks behind this frame (2026-12-15)

- **Designer's pilot** (7 seeded pages, 700 crates):
  - 145 crates passed the prefilter; 78 of them, drawn at random, got the full check; 38 were eligible (49 percent).
  - 4 successes and 34 failures among the 38. The census of all 30 crates with 500 or more all-time downloads
    brought the total to 12 eligible successes, all labelled exactly.
  - Successes run at 1.71 per 100 crates, so the window (about 19,600 crates) holds about 340 eligible successes
    (95 percent range 86 to 590) and about 1,700 eligible failures. Tools: about 2 successes per 700 crates.
- **Judge re-checks:**
  - oxijolt and mido recomputed with identical results under the pilot's method. **Acceptance for the build
    (corrected 2026-12-16): oxijolt S = 7,512, raw 7,734, y = 1; mido S = 9, raw 63, y = 0.** The 5,499 written here
    before was the pilot's lumped approximation: when any of oxijolt's 8 grouped older versions was 0 to 2 days old,
    it dropped the whole group's downloads for that day. Correction (c) below counts each version on its own, which
    adds 2,013 downloads on 10 dates. The per-version answers of the lumped versions add up exactly to
    `extra_downloads` on all 73 dates, so the split is exact. y and the S >= 1,650 sensitivity label are the same
    either way. Both crates are in `seen_crates.txt`.
  - Fresh page 2026-10-08 (not a pilot page): 100 crates in 2.85 hours; 28 passed the prefilter; 3 had 500 or more
    all-time downloads.
  - The per-version downloads endpoint returns daily rows for a version the crate-level endpoint lumps.
  - Archive file 2026-08-15 returns 200. The README static file returns 200.
- **Corrections to the base design:**
  - (a) The two-day gap between the API and the archive (section 5).
  - (b) I7 is now judged over all prefiltered crates, so the earliest-crate choice cannot depend on which crates
    were checked because of their downloads.
  - (c) S is computed exactly per version from the per-version endpoint. The pilot's lumped approximation is no
    longer used.
  - (d) `fork:true` is added to the I6 search.
- **Deleted crates are an unmeasured gap.** crates.io lets owners delete low-download crates, so some failures are
  missing. Crate ids are not dense (1,023 ids are missing within one 100-crate page), so id gaps cannot measure it.
  The likely effect is to make failures look slightly better, which makes the test harder, not easier.

## 11. Owner answers (2026-12-16)

The owner approved these answers on 2026-12-16, before Stage A.

1. **Request budget:** about 1,500 crates.io requests at one per second, about 60 GitHub search calls and about 180
   package fetches.
2. **Scope:** Rust developers, as in section 0. Every item is a free Rust package pitched to developers, the persona
   panel includes Rust developers and engineering leads, and the result says nothing about paid consumer or business
   products.
3. **Kind balance:** equal cases and controls within each kind (section 4).
4. **Size:** 75 to 90 per class. `final` refuses fewer than 75 per class unless told a lower floor.
5. **Licence strictness:** keep packages with no licence file, flagged `licence_text_source: spdx`.
6. **User-Agent:** the repository URL, not an email: `ideasim-backtest/1.0 (+https://github.com/DeconvFFT/Ideasim)`.
7. **Limits accepted:** downloads include the author's own CI and sibling crates (sections 7 and 8), the deletion gap,
   and the 60-day horizon, which stays fixed.
8. **Follow-up:** recompute every label from the archive alone after 2027-03-14 (section 5). `ideasim backtest
   freeze` and `verify` accept a `licences/` folder next to `items.jsonl`; each item's provenance pins its licence
   file's sha256.

Not approved: sealed scoring. The build ends at the frozen set; the leak probe's real-model cost is estimated and
asked for first.

Revised 2026-12-16 by the owner: answer 1's budget is up to 5,000 crates.io requests and 100 GitHub searches, the
frame unchanged. Counting each version on its own (correction (c)) cost about 24 requests a page, not 3 a check.

## 12. Build record

- **Selection** (2026-12-16, `private/backtest/crates-2026-12`, backed up to the owner's private repository
  DeconvFFT/ideasim-private): 3,557 crates.io requests and 41 GitHub searches in all, stopped by the frame's own rule
  ("core page cap", 120 pages, no extension: the extension starts below 60 successes).
  - Stage A: 357 crates checked, 121 eligible, 70 successes: 52 libraries and 18 tools (about 0.6 a page, against
    the pilot's 1.71).
  - Stage B: 511 of 1,954 prefiltered crates checked in sha256 order, controls filled to 1.2 times the cases (63
    libraries, 22 tools). Eligible: 72 libraries with 9 successes (12.5%), 81 tools with 8 (9.9%).
  - So the final draw holds 70 per class (52 libraries, 18 tools), 140 items, below answer 4's floor of 75. The stop
    rule is frozen, so no more pages are drawn; the floor is the owner's call.
- **Labels:** y and S are final for all 252 labelled crates. Ten raw-download sensitivity labels wait for the
  2026-09-17 archive file (due 2026-12-17 23:30 UTC); none changes y.
- **Split seed:** 20261217, written here before labels are joined to briefs.
- **Blind read (7.6), 2026-12-16:** two readers in separate contexts, each given only `blind/read.md` (stage and
  downloads hidden), judged the 20 drawn candidates. They agreed on all 20: 18 real offers, 2 not. orasust covers
  only the oras subset one project's publication pipeline needs, a CI helper for that project. mangel encodes one
  company's internal rules for Swedish product data, for its own app. The rules call both eligible, so these are
  the recorded disagreements (2 of 20). No rule changes. `blind/read.json` sha256 `40b5dab8…7e58d28`.
- **Briefs wait for the labels.** The briefs stage builds items only from `labels_complete.jsonl`, which the labels
  stage writes once the ten raw sensitivity labels above are in. So briefs and the leak probe run after
  2026-12-17 23:30 UTC.
- **Labels and briefs (2026-12-18 00:07 UTC).** The labels stage found the 2026-09-17 archive and wrote
  `labels_complete.jsonl` (252 crates). Briefs with split seed 20261217: 155 probe items (libraries 52 cases and 63
  controls, tools 18 cases and 22 controls), 1 sentence scrubbed, `probe/items.jsonl` sha256 `a9bf1413…0cc81793`.
  Backed up to the owner's private repository (38ed105).
- **Leak probe cost, estimated, not yet run:** 155 items times 3 models (Haiku, Opus, Sonnet 5.5), prompts about
  6,000 characters (931K in all, about 230K to 310K input tokens a model). The probe answers short JSON, as the judges
  do (70 to 140 output tokens a call on Opus and Sonnet in the real runs): about $0.05 Haiku, $1.9 to $2.2 Opus and
  $0.9 to $1.1 Sonnet, so $3.0 to $3.5 in all. At 1,500 output tokens a call it would be $8.9. Waiting on the owner,
  as section 11 says; `final` waits for the full probe.
- **Leak probe, run (2026-12-18 03:15 to 03:29 UTC, owner's yes).** A 5-item canary first ($0.096, so about
  $2.97 projected for 155), then all 155 items at $2.20 a model at most, recorded in `probe-record.jsonl` (the canary's
  5 replayed free). Spend: $3.163 in all (canary $0.096; full run Haiku $0.064, Opus $2.006, Sonnet $0.998). All 465
  answers say the model does not know the outcome (`knows` false, outcome unknown), so the probe drops nothing.
  `leakage.jsonl` sha256 `100a6354…5cd02d71`.
- **What the probe models flagged:** 42 reports on 35 items (29 in the final set), none naming an outcome.
  - 20 on the question's dates: the label's measurement date (D0+59, shown "as of") comes before the line "Fixed
    2026-12-15", and D0 is not in the brief.
  - 5 read "organic" or "eligible label" as undefined.
  - 16 on briefs whose README contradicts its own header (for example "not yet published on crates.io" in the README
    of a first release). These READMEs are quoted as published, so they stay.
  - 1 said there was no problem.
  None changes an item or the draw. The "as of" date is in the probe's own prompt only (`backtest.PROBE_TEMPLATE`);
  the predictors see the definition alone (`BASELINE_TEMPLATE`), which ends with the frame's "Fixed 2026-12-15
  before any eligible label was read".
- **Final draw (2026-12-18 03:33 UTC).** `build.py final --min-per-class 70`: 140 items, 70 cases and 70 controls
  (libraries 52 and 52, tools 18 and 18). Dropped by the probe: 0. Dropped by the licence check: 0, none
  unrecognised. `set/items.jsonl` sha256 `2ba21019…afb5267c`, `final.json` sha256 `decd29dd…880cfcd7`.
  Backed up to the owner's private repository (6a7ceef). Not frozen: `ideasim backtest freeze
  private/backtest/crates-2026-12/set --seed 20261217` waits for the owner.
- **SPDX texts** for packages without a licence file: npm spdx-license-list 6.12.0 (CC0-1.0), integrity checked,
  in `private/backtest/spdx-texts/` with its source note.
- **Floor (owner, 2026-12-16):** the set is built at 70 per class, below answer 4's floor of 75, because the frozen
  stop rule ended the selection there. `final` runs with `--min-per-class 70` once the full leak probe has run; no
  other frame parameter changes.
- **Panel, built (2026-12-21, before any item was scored).** `fixtures/grounding/rust_developer_population.csv`, for
  answer 2's "Rust developers and engineering leads": 400 rows in the shares the 2025 State of Rust survey publishes
  (rust-lang/surveys at e8a4cb1, MIT OR Apache-2.0) and 80 more rows of people who manage developers, whom the survey
  counts at 5.76% of those employed. It was written from the survey alone, without reading a label or a brief. The
  survey does not publish how answers go together, so that part is assumed; the generator only rules out people who
  could not exist. The harness's default panel is a made-up table of machine-learning roles, travellers and students,
  so `backtest evaluate` now refuses it for a paid run on a real set, before any call.
- **Panel, rebuilt (2026-12-21, still before any item was scored).** This table replaces the one in the entry above;
  the rest of that entry stands. A review found that the 80 added rows made one person in five a manager, where the
  survey counts 4.3%, and that some rows were hard to believe. The file now holds 20,000 rows, all in the survey's own
  role shares, with nobody added: 863 of them manage developers, at least 12 in each of the 19 domains, so a filter
  for leads in one domain finds the 4 people a segment asks for. The domain column is now
  `one_of_the_orgs_rust_domains`, because people named several domains for one organisation. File sha256
  `5e3cd776…5b597417`; the reasons, the size included, are in `scripts/make_rust_developer_population.py`. Two things
  about who is asked changed with it. The planner sees how many rows hold each value. And a segment that fewer people
  fit than planned asks each of them once, not the same person several times; each report names such a segment, and
  `metrics.md` counts the runs that had one.
- **Split, proposed (2026-12-21, figures corrected 2026-12-22; waiting for the owner, and section 4 still says
  0.4 / 0.3 / 0.3).** Freezing is one-way, and the pre-declared split puts 21 and 21 items in the sealed test.
  0.2 / 0.2 / 0.6 puts 42 and 42 there. No score has been read, so this can still be declared in advance. How often the
  gate's comparison with the single call passes when the swarm is really better, if the single call's true AUROC is
  0.69 and the two scores are correlated 0.5 (an assumption; nobody has measured it):

  | True AUROC of the swarm | 21 and 21 (now) | 42 and 42 (proposed) | 49 and 49 (0.2 / 0.1 / 0.7) |
  |---|---|---|---|
  | 0.77 | 27% | 44% | 49% |
  | 0.81 | 45% | 71% | 76% |
  | 0.84 | 62% | 88% | 93% |
  | 0.87 | 77% | 97% | 99% |

  The correlation matters as much as the size: at 42 and 42 and correlations 0, 0.25, 0.5 and 0.75, a true 0.77 passes
  both comparisons 31, 35, 44 and 64% of the time, and a true 0.84 passes 69, 77, 89 and 99%.

  The price is fewer items before the sealed test. 28 development items instead of 56 fit the calibration, which moves
  Brier only: a swarm's AUROC and Spearman read its raw order (`backtest.swarm_order`). 28 validation items instead of
  42 accept a real improvement less often: 29, 44, 58 and 72% against 37, 56, 74 and 86% at the four rows above. So
  0.2 / 0.2 / 0.6 is right if the swarm will be tuned on validation, and 0.2 / 0.1 / 0.7 if it will not be.
- **Cost of the real run, estimated (2026-12-21, corrected 2026-12-22).** Without the self-checks each person is asked
  once: about $0.17 an item, between $0.11 and $0.29, because the planner decides how many people it asks. That is
  about $9 ($6 to $16) for the 56 development and validation items and $23 ($16 to $40) for all 140. With the
  self-checks it is $0.53 to $2.41 an item. Until 2026-12-29 the predictions were the same either way (on the mock, 56 of
  56 agreed to 0.0002 on the 1 to 5 scale). Since O24 the two ask different questions, so they need not agree (the mock
  ignores the wording and still agrees): with controls on, people are asked a fixed set of questions owned by the code,
  and with `--no-controls` a one-offer item keeps the planner's. So `--no-controls` leaves out the control pass rate,
  which SPEC 5.1 lists as a metric, and the judge, and a later run with controls does not check the same predictions: it
  replays the planner's replies from the recording but asks every person again, so it costs more than the $23 first
  estimated here (not re-estimated). All-Opus, the plan's cost comparison, costs an estimated $0.9 to $1.7 an item: $25
  to $48 on the development split alone, $95 to $185 on development and the sealed test.
- **Commands for the real run, rehearsed (2026-12-22).** On a scratch copy of the set, with a stand-in for the `claude`
  program that replies in its format with the real runs' output token counts, so every step but the model ran
  (`notes/evidence/2026-12-22-real-run-dress-rehearsal.txt`). Nothing here has been run on the real set.

  ```
  S=private/backtest/crates-2026-12
  ideasim backtest freeze $S/set --seed 20261217 --fractions 0.2,0.2,0.6      # one-way; needs the owner's yes
  cp $S/probe-record.jsonl $S/real.jsonl                                       # the leak probe's answers replay free
  E="ideasim backtest evaluate $S/set --backend record:$S/real.jsonl --spend-ok
     --grounding fixtures/grounding/rust_developer_population.csv --predictors hybrid,single_call,base_rate,random
     --no-controls"
  $E --split validation --budget-usd-total 1 --out runs/backtest-canary        # stops at the cap: 4 to 9 items
  python scripts/backtest_people.py runs/backtest-canary/backtest/<evaluation> work_role
  $E --split validation --budget-usd-total 16 --out runs/backtest-val          # goes on; the canary's replies are free
  ```

  `evaluate` has no option for the first few items, so the canary is a cap: the run stops there with exit 3, and the
  recording holds every reply it paid for. Read its reports before the rest. The caps count new spend only, and each
  command has its own. The sealed test (`--split test`) is a separate yes, later.
- **Split, decided (owner, 2026-12-29, before any item was scored).** 0.2 / 0.2 / 0.6 replaces section 4's
  0.4 / 0.3 / 0.3: 28 development, 28 validation and 84 sealed test items, half with the outcome in each. The owner also
  approved a $1 trial, then the development and validation items under a $16 cap. The sealed test needs its own yes.
  Before freezing: `set/items.jsonl` still has sha256 `2ba21019…afb5267c` and matches the private backup, and the
  commands ran again on a scratch copy with the mock at 550461e.
- **Development and validation, scored (2026-12-29).** The $1 trial and the run cost $9.07 at list prices. First
  scoring: Idea Sim 0.64 AUROC, one plain call 0.67, base rate 0.54. It dropped 73 whole replies that numbered their
  answers instead of naming the questions, so 4 of 28 items fell back to the base rate. With those read: Idea Sim 0.68,
  one plain call 0.67, base rate 0.54; difference to the plain call +0.010 (95% CI -0.281 to +0.301), to the base rate
  +0.143 (-0.177 to +0.463). Validation does not accept Idea Sim over either. 28 items cannot settle it either way.
  Evidence: `notes/evidence/2026-12-29-backtest-validation-first-scoring.txt` and `-corrected-scoring.txt`. The sealed
  test has not been scored and needs its own yes.
