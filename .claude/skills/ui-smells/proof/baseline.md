# Real-repo baselines

Scans on Dec 17, 2026, at each repo's default branch, before any fixes. Scanner 1.0.0 ran first on the whole repo, and a reviewer then read every candidate by hand. Version 1.1.0 came out of what that review caught and missed, 1.1.1 fixed what the first Fable review found, and 1.1.2 skips trailing comments in TS/JS/CSS (re-scanned Dec 17, with the same counts in all 12 repos). The 1.1.1 columns use each repo's ignore file (easerdr and protocolai skip `docs/design/`, localgranola skips `skills/`, `vendor/` and `setup-kit/`), so they match the "Scanner 1.1.1" line at the top of each repo's audit. The periodic advisor run compares against these columns.

| Repo | Smells 1.0.0 | Hints 1.0.0 | Reviewed 1.0.0: confirmed / false alarm / fine on purpose | UI files 1.1.1 | Smells 1.1.1 | Hints 1.1.1 | Scan time 1.1.1 |
|---|---|---|---|---|---|---|---|
| portfoliov2 | 105 | 112 | 55 / 7 / 1 in rendered files, plus 42 in 6 files nothing imports | 38 | 102 | 128 | 0.39s |
| pptmaker | 33 | 22 | 21 / 0 / 12 | 44 | 34 | 20 | 0.36s |
| aiengineerhq | 179 | 72 | 94 / 32 / 53 | 46 | 185 | 78 | 0.73s |
| easerdr | 11 | 113 | 4 / 4 / 3 | 16 | 8 | 56 | 0.54s |
| protocolai | 4 | 15 | 5 / 7 / 7 (smells and hints together) | 35 | 19 | 89 | 1.89s |
| fini-ai | 90 | 0 | 86 / 0 / 4 | 5 | 96 | 0 | 0.21s |
| ideasim | 0 | 0 | none to review; 7 found by reading the pages | 5 | 0 | 0 | 0.22s |
| localgranola | 0 | 2 | no app UI yet | 0 | 0 | 0 | 0.05s |
| jobautoapply | 0 | 0 | skipped, no UI | 0 | 0 | 0 | 0.56s |
| jobsearch-engine | 0 | 0 | skipped, no UI (the 2 files are `engine/render/html_template.py` and `richtext.py`, which build résumé and letter HTML for PDF, not app UI) | 2 | 0 | 0 | 0.09s |
| jobsearch-saumya | 0 | 0 | skipped, no UI | 0 | 0 | 0 | 0.11s |
| jobsearch-goral | 0 | 0 | skipped, no UI | 0 | 0 | 0 | 0.05s |

Precision on real code. The fixtures prove recall on smells we planted (79 of 79), not precision on real repos. The only hand count is 1.0.0's: 94 confirmed of 179 in aiengineerhq (about 52%), 21 of 33 in pptmaker (64%), 86 of 90 in fini-ai (96%). 1.1.x has not been re-counted by hand. Target for the first weekly advisor runs: at least 70% of smell-level candidates confirmed across the reviewed repos. If a run counts under 50%, tune or demote the noisiest rule before the next run.

## What changed in 1.1.2 and why

From the second Fable review on Dec 17: inline `/* ... */` notes and trailing ` // ...` notes in TS, JS, CSS, Vue, Svelte, Astro, Swift and Rust files are no longer read as UI (a comment like `// was bg-indigo-600` used to raise a purple finding). Counts in the 12 repos did not change.

## What changed in 1.1.1 and why

From the Fable review on Dec 17:
- `--changed` now also scans new files that git doesn't track yet, and handles paths with spaces. Before, a brand-new page was skipped at "before saying done".
- Colour and copy rules skip trailing Python comments and multi-line HTML comments (protocolai's deck generator flagged a cream colour named in a comment).
- `.repeatForever(` counts as unmotivated motion (SwiftUI, for localgranola's Mac app).
- An ignore file can live at `.claude/ui-smells-ignore` for repos that keep agent files there (aiengineerhq's tracked-file check flags new root files).

## What changed in 1.1.0 and why

Every change below came from a reviewer's note in one of the audits.

- `mono-label` is now a hint: all 6 hits in aiengineerhq were code panels, a slug or a colour value.
- `eyebrow-tracking` skips nav links, selects, options, summaries and hidden text as well as buttons and links (25 of 110 aiengineerhq hits were controls). It still misses a control whose class sits on a different line from its tag.
- New `eyebrow-class`: plain-CSS blocks that style small uppercase, wide-tracked labels. protocolai's `.eyebrow` (used 31 times) and easerdr's `.kicker` were invisible to 1.0.0. It is a smell when the selector is named like an eyebrow and a hint otherwise.
- `numbered-eyebrow` catches "§ I ·" labels; `slash-heading` catches "Label // Label" in the middle of text (aiengineerhq had 19).
- New `typed-metric` and a wider `fake-status` ("Yahoo Finance: Connected") for fini-ai's hard-coded monitoring numbers and status lines. `fake-status` no longer fires on tag lists like `["Real-time", ...]`.
- `leak-stack` catches "LangGraph-powered", "rendered with 3Dmol.js" and "per DESIGN §"; `buzzword` catches "Building the Future of AI".
- New `css-content-text` hint for words injected with CSS `content:` (protocolai's fake "STATUS UPDATED" stamps).
- `cream-paper` tests a colour's hue and lightness instead of a fixed list (it missed #efe9da). `purple-hex` also matches violet `oklch()` tokens; `accent-bar` catches `w-24` bars; `unmotivated-motion` catches framer-motion `repeat: Infinity`.
- Fewer false alarms: `thin-font` ignores `@font-face` weight ranges (10 of 10 easerdr hits were these), lines inside multi-line comments are skipped, `em-dash-flood` counts only dashes between words (placeholder bars of dashes no longer count), `diagonal-gradient` skips one-colour fades, `pulse-dot` skips loading skeletons, `-webkit-` twins are reported once, `page_icon=` emoji are not UI, and hints are not reported in `components/ui/`.
- Rust files with a `view!`, `html!` or `rsx!` macro are scanned (easerdr's copy lives in Leptos), and SwiftUI gets pulse, purple, diagonal gradient and material checks ahead of localgranola's Mac app.

Known limits after 1.1.0: dead controls, duplicate footers, scaffold page titles and plain-text invented numbers still need the read-through. easerdr and protocolai's internal design boards in `docs/design/` go in each repo's `.ui-smells-ignore`.
