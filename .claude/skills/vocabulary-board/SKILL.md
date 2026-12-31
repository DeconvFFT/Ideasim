---
name: vocabulary-board
description: Create a standalone interactive image grid that teaches the vocabulary of a specific task, plus a glossary file agents can reuse. Use when someone wants a visual glossary, wants to learn the words for their work, needs to name details so they can ask for precise changes, or says they don't know what something is called. Also use before a round of visual, UI, motion, audio or design feedback when the request is vague ("make it feel better", "that bit looks off").
---

# Vocabulary board

Based on Olaf Bobryk's `vocabulary-board` skill (github.com/olafBobryk/skills, MIT, copyright 2026 Olaf Bobryk; original kept unchanged in `upstream/`). This version keeps every rule of the original and adds a ready template, a checker, a glossary for agents and a step order. `IMPROVEMENTS.md` lists each change and why.

Give the user one self-contained HTML file they can open offline. The page is just a grid of visual examples. Each tile teaches one term through one pointed example and one request the user could make.

## Steps

1. **Read the material.** Look at what the user is working on (files, screenshots, the running app, the repo) before you pick a single term.
2. **Settle the scope.** Ask one short question only if several scopes are plausible and the user hasn't chosen (see "Decide what belongs").
3. **Write the term ledger.** For each candidate, write the term, the evidence it comes from (file, screenshot, source link) and one request that is clearer because of the term. Drop any term whose request doesn't get clearer. Save the terms one per line as `<topic>-scope.txt`.
4. **Build from the template.** Copy `assets/board-template.html` and replace only the JSON in `<script id="tiles">`. The template already has the grid, markers, pointer lines, hover, focus, tap, second tap, outside tap, Escape, one-note-at-a-time, screen-reader text, dark mode and reduced motion. `examples/form-controls-board.html` shows 14 finished tiles, including two that change over time.
5. **Check it.** Run `node scripts/check-board.mjs <board>.html --scope <topic>-scope.txt --glossary <topic>-vocabulary.md`. It needs `jsdom` for the interaction checks (`npm i jsdom` in any parent folder). Fix every FAIL. Then look at it: open the file in a browser at 390 px and desktop width, or render the tiles to an image, and confirm each marker sits on the exact feature it names.
6. **Deliver.** Give a direct file link to the board. Mention any material evidence gaps briefly outside the board. Point to the glossary file.

## Decide what belongs

- Start from the user's work and task. Inspect the available material first. Infer the relevant fields from what you find. Never carry over a fixed list of disciplines, terms or examples from another task (the example board is a format reference, not a term list).
- If the subject is missing, ask for it. If several scopes are plausible and the user hasn't chosen one, ask one short question before building. Offer concrete choices drawn from this material, including the whole subject. Respect an explicit scope without asking again.
- Within scope, cover every distinct, useful term you can support, even when the grid gets long. Look beyond obvious parts to states, relationships, changes over time, hidden mechanisms and ways of evaluating the work where relevant. Check each candidate by writing a specific request that becomes clearer with that term. Merge duplicates and drop filler.
- Work in the user's language. Ground terms in the supplied evidence or an appropriate reliable source. Separate observed facts from proposed changes. Never imply that a diagram proves an unseen mechanism, or invent outcomes. Keep private details out of embedded assets, including areas outside visible crops. Leave the underlying work unchanged.

## Make the grid

- Choose the clearest visual for **each** term. Crop an image with enough context to recognize the subject, draw a diagram for a relationship, or illustrate a change with successive states or a short replay. Use any other visual form that teaches it better. A marker must point to the exact feature, transition or connection being named.
- At rest show only visuals and small markers. Keep relevant text intrinsic to the example. No page heading, labels outside the visuals, prose panels, tabs, separate prompt, script or video. Group related tiles by proximity. Give each visual enough room at phone and desktop sizes.
- Hover anywhere on a tile, focus it by keyboard, or tap it to reveal a pointer from the marker to the **term** and **one short, natural request using that term**. Show what someone could actually ask an agent to do with this material. Skip standalone definitions. Keep the target visible and the annotation readable without shifting the grid.
- Let users dismiss with pointer exit, blur, a second tap, an outside tap or Escape as appropriate. Show one annotation at a time. Make the same content accessible with keyboard and assistive technology. Respect reduced motion and provide a still way to see the change.
- Embed all assets, styles and interaction code. Reuse shared imagery efficiently. No network calls, external dependencies or server required. Verify offline rendering, correct marker placement, narrow layouts, open and dismiss interactions and coverage against the selected scope. Deliver a direct file link. Mention any material evidence gaps briefly outside the board.

## Template notes

- Tile fields: `id`, `group`, `term`, `request`, `alt`, `visual` (inline `<svg>` or `{"img": "data:..."}`), optional `frames` (a list of `<svg>` states for a change over time) and `marker` (`x`, `y` in percent of the tile).
- Tiles are 4:3. Draw SVGs with `viewBox='0 0 400 300'` and the marker is simply `x = cx / 4`, `y = cy / 3`. For a cropped screenshot, crop to 4:3 so the same rule holds.
- `frames` are drawn on top of each other: a faint onion skin at rest (the still view, also used for reduced motion) and a replay while the tile is open. Keep every frame on the same canvas so the states line up.
- Put the marker on the edge of a word or control, not over its text, so the example stays readable.
- Requests must contain the term (the checker enforces it) and should name a concrete change: a size, a colour, a timing, a position.
- Never put `<script>` or `on…=` attributes inside a visual; the checker fails them.

## Give the words to agents

The board is for the person. The glossary (`--glossary`) is the same terms and requests as a Markdown table, for agents. In a repo, save both under `docs/vocabulary/` and add one line to CLAUDE.md, for example: `Design words for this project: docs/vocabulary/<topic>-vocabulary.md. Use these terms in plans and PR descriptions.` Update the board and glossary when the work gains new parts.
