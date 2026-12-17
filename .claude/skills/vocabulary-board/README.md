# vocabulary-board

Turns a task into an offline visual glossary: a grid of pictures where hovering or tapping a tile shows the right word and a request that uses it. It also writes the same words as a glossary agents can read. From Olaf Bobryk's skill (MIT), improved here.

## What's here

- `SKILL.md`: the skill.
- `assets/board-template.html`: the board, ready to fill in.
- `scripts/check-board.mjs`: checks a board before it's delivered and writes the glossary.
- `examples/`: a finished 14-tile board, its scope file and its glossary.
- `upstream/`: the original skill and license, unchanged.
- `SOURCE.md`: where it came from, with proof. `IMPROVEMENTS.md`: what changed and why. `proof/`: screenshots.

## Add it to a repo

1. Copy this folder (without `proof/`) to `.claude/skills/vocabulary-board/`.
2. Add a line to CLAUDE.md: "When a request about how something looks, moves or sounds is vague, or the user doesn't know what a part is called, use the vocabulary-board skill. Save boards and glossaries in docs/vocabulary/."
3. Verify: `node .claude/skills/vocabulary-board/scripts/check-board.mjs .claude/skills/vocabulary-board/examples/form-controls-board.html` ends with `PASS`.

## Use it in claude.ai

Upload `vocabulary-board.zip` as a skill.
