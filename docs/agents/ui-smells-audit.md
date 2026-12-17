# UI smells audit: ideasim
Date: 2026-12-17. Scanner: ui-smells 1.0.0. Commit: 0752150.
Scanner: 0 smell candidates, 0 hints across 5 UI files (by smell: none).
Reviewed: 0 confirmed, 0 false alarms, 0 fine on purpose.
Scanner 1.1.2, tuned from this review (same commit): 5 UI files, 0 smell candidates, 0 hints. The periodic `ui-smells-advisor` run compares against this report.

The UI is two pages: a run list and a report view (`src/ideasim/web.py`). The report page's copy is built in `src/ideasim/report.py` (`render_md`), which the scanner does not read. All findings below are eye only, from reading both files. The look is clean: system font, one link blue, a dark mode, plain tables. No gradients, emoji, badges, cards or hype copy.

## Top fixes (highest impact first, at most 8)
1. `src/ideasim/web.py:295` (S11 machinery before the value): the run id is the link and the idea title is plain text. Make the title the link and keep the id as a small second column. People look for a run by its idea.
2. `src/ideasim/report.py:184` (S13 said twice): "controls not run" shows in Flags and again as "CONTROLS: NOT RUN". "judge not run" shows in Flags and again as "Status: not run." (190). Keep the flag and cut the repeat, or the reverse.
3. `src/ideasim/report.py:156` (S11 machinery first): every report opens with run id, seed, persona count and backend, before the verdict. Lead with Status and Summary, and move the run details down next to Cost.
4. `src/ideasim/report.py:157` (S7 mixed tone): status words switch case. "Status: **OK**", "CONTROLS: PASS" and "LEAN YES" shout, while the index (`web.py:294`) shows "ok" and the controls list shows "pass". Use one case, and keep capitals for FAIL and BLOCKED only.
5. `src/ideasim/web.py:291` (S10 internal names): "(unreadable report.json)" and "(report.json too large to summarise)" put file names in the Idea column. "Title unavailable" says the same to the person.
6. `src/ideasim/web.py:306` (S10 and S13): the report nav labels its links "report.md" and "report.json", and the index has a "Files" column with "md" and "json". Name them once, by what they give ("Markdown", "JSON"), in one place.
7. `src/ideasim/report.py:198` (S13 too many panels): the cost table has eight columns, two of them "of which cache" splits. At phone width it scrolls sideways. Keep Role, Model, Calls, Tokens and USD in the page, and leave the cache split in report.json.

## Smells the scanner can't see
- The fixes above are all of them. None is loud. The main pattern is internal names (run ids, file names, stage words) standing where a reader expects the idea and the verdict.
- No restated buttons (there are no buttons), no server-state lines, no leaked build or prompt details, no cards in cards.

## Left alone on purpose
- The token prompt (HTTP Basic, token pasted from `<out>/.ui_token`): it is a step in front of the value, but the threat model at the top of `web.py` explains why. Keep it.
- The Flags list: flags are exceptions (failed control, blocked judge, unusable replies). That is the right use of a status marker.
- Caveats on persona simulation and on the scorer's fidelity: they tell the reader how far to trust the numbers.
- Claim ids such as `[C1]` in Findings: the judge's reasons cite them ("claim C1 has no evidence").
- Persona ids in objection quotes: they let the owner trace a quote back.
- Plain error pages ("401 Unauthorized"): fine for a local, read-only tool.

## False alarms and scanner tuning
- The scanner reads `web.py` but not `report.py`, where the visible report copy is built. Proposal: a hint-level gate for Python files that build Markdown headings into a served page, for example `L += ["", "## Controls", ""]` (`report.py:182`).
- Its UI gate is loose the other way. Four of the five "UI files" are CLI scripts that only match because of `<a directory outside git>` (`scripts/control_t.py:5`), `<label>` in argparse help (`scripts/controls_offline.py:82`) or `text/html` in an Accept header (`scripts/crates_backtest/client.py:96`). Proposal: do not count `<a ` or `<label>` when followed by a lower-case word and no `>` tag syntax, and skip `text/html` inside header dicts.
- New hint idea: all-caps status words in UI strings, e.g. `"CONTROLS: NOT RUN"` (`report.py:184`).

## Biggest single win
Make the idea title the link on the run list and lead each report with its status and summary, so the first thing a reader sees is the answer, not the run id.
