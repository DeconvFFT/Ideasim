# What changed from the original, and why

The original (`upstream/SKILL.md`) is a good set of rules, but every run starts from a blank page: the agent writes the grid, the hover and tap logic, the accessibility and the offline checks from scratch, and "verify" has no tool behind it. The changes below keep every original rule (each line is still in `SKILL.md` word for word, apart from one added note) and remove that blank page.

## Changes

1. **Ready template** (`assets/board-template.html`). The grid, markers, pointer lines, hover, focus, tap, second tap, outside tap, Escape, one note at a time, screen-reader text, dark mode and reduced motion are already built. The agent fills in a JSON list of tiles. Why: these were the parts most likely to break, and they don't change between boards.
2. **Changes over time as an onion skin.** A tile can have `frames`. At rest they're drawn faintly on top of each other, which is the still view the original asks for. When opened, they replay. Why: frames side by side were too small to read at phone size (found while testing).
3. **Checker** (`scripts/check-board.mjs`). It checks: no network calls or external files; viewport tag; reduced motion; no heading; no visible text at rest; every tile has a term, request, alt text, visual and a marker inside the tile; no duplicate terms or requests; each request uses its term and is under 140 characters; no scripts inside visuals; coverage against a scope file; and, in a simulated browser, hover, focus, tap, second tap, outside tap, Escape and one-at-a-time. Why: the original says "Verify..." but gives no way to do it.
4. **Glossary for agents** (`--glossary`). The same terms and requests as a Markdown table, with a suggested CLAUDE.md line. Why: the reel's point (and Lauren Tan's) is that knowing the words makes requests sharper. The board teaches the person; the glossary gives agents the same words.
5. **Step order.** Read the material, settle scope, write a term ledger, build, check, deliver. Why: the original's rules are grouped by topic, not by when to apply them.
6. **Wider trigger.** The description also fires when someone says they don't know what something is called, or before vague visual feedback. Why: that's when the skill helps most, and people rarely ask for a "visual glossary" by name.
7. **Example board** (`examples/form-controls-board.html`): 14 tiles on a multi-step form, modelled on the controls shown in the reel. One added note in the original's first bullet says the example is a format reference, not a term list, so the original's "never carry over a fixed list" rule still holds.

## Proof

- Template: checker PASS.
- Example board: checker PASS (14/14 scope terms), 25 KB, opens offline.
- The checker caught a real mistake while building the example: the "snap points" request didn't use the term. Fixed.
- Five boards broken on purpose (remote script, visible text, a heading, a request without its term, Escape removed): the checker failed each one.
- Marker placement: every tile rendered to an image with its marker (`proof/07-example-board-markers.png`) and checked by eye. That review moved seven markers off the text they covered and led to change 2.
- Not checked: the board in a real phone or desktop browser. This session couldn't download a headless browser (the download host is blocked). Open the example once on your phone to confirm.
