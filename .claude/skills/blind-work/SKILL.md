---
name: blind-work
description: Make a script, film, page, demo, copy or eval without marking your own work. Formal model first, then separate blind agents write the tests, write the work and score it. Load before starting any creative work or eval, and before sending one.
---

# Blind work

The session that runs the job writes none of the three: not the tests, not the work, not the scores. It writes the brief, starts the agents and passes files along. A hook (`check.py --hook`) refuses to send creative files without a passing receipt.

## Order

1. **Brief.** `brief.md`: the owner's words, the true facts, what the thing is for. No opinions about how to do it and no tests. Everyone may read it.
2. **Formal model.** A Sonnet agent reads the brief and pstack's `statechart` skill (`.claude/pstack/skills/statechart/SKILL.md`; set `TLA2TOOLS=~/tools/tla/tla2tools.jar` and `JAVA=/usr/bin/java`, so mise is not needed). It models what the audience knows after each step, and writes each promise as an `INVARIANT`. Output: `formal/clean/` passing, and one `formal/broken-<rule>/` per rule, each failing on its rule.
3. **Tests.** A different Sonnet agent reads the brief and writes `tests.md`. It never sees the work.
4. **Try the tests on the past.** Fresh Sonnet scorers run `tests.md`, blind, on work the owner liked and work the owner rejected. If rejected work scores as high as liked work, a new test agent starts again. Tell it only that the tests do not separate good from bad.
5. **Work.** A Sonnet writer gets the brief and the rules from the formal model. It never sees the tests or a score. An editor agent, separate again, may tell it in plain words what does not land.
6. **Final scores.** At least three fresh Sonnet scorers who have scored nothing before. Give the file a neutral name. Never say who made it, which version it is, or what result is hoped for. Haiku agents play plain viewers who say back what they understood.
7. **Receipt.** `python3 .claude/skills/blind-work/check.py blind-receipt.json` prints PASS on every line. Then send.

Three failed rounds: stop, and bring the owner the evidence in words.

## Receipt

`blind-receipt.json`, next to the work. Agent ids are the names of the transcript files.

| Field | Holds |
|---|---|
| `work`, `tests`, `brief` | file names |
| `formal`, `rules` | folder, and the invariant names |
| `roles` | `formal`, `tests`, `writer`, `scorers` (and `editor`): agent ids |
| `owner_verdicts` | list of `name`, `owner` (`liked` or `rejected`), `score`, `scorer` |
| `votes` | scorer id to `pass` or `fail` |
| `ships` | file name to sha256 of each file that will be sent |

## What the check cannot see

It cannot hear, and it cannot tell whether a line is good. It does not see text typed straight into a chat reply. A video is tied to its script only by the receipt. A person still has to look and listen, so say so every time.
