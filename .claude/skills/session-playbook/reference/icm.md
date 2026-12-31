# ICM: Interpretable Context Methodology

What it is: a folder convention for agent pipelines (formerly MWP), used in DeconvFFT/aiengineerhq
(`_core/CONVENTIONS.md`, pinned to RinDig/Interpretable-Context-Methodology at 02ba5d8). Canonical text:
that file. This page is a pointer and a summary; where they differ, the repo's `_core/` wins.

Why it saves tokens: an agent reads down the layers and stops when it has enough, so no agent loads everything.

| Layer | File | Question |
|-------|------|----------|
| 0 | `CLAUDE.md` | Where am I? (always loaded, small) |
| 1 | workspace `CONTEXT.md` | Where do I go? (task routing) |
| 2 | stage `CONTEXT.md` | What do I do? (Inputs, Process, Outputs) |
| 3 | references, shared, skills | What rules apply? (load only listed sections) |
| 4 | `output/` artifacts | What am I working with? (per run) |

Rules that matter most:
- Stage contract: every stage CONTEXT.md has Inputs, Process (numbered), optional Checkpoints and Audit, Outputs.
- Handoffs are files: stage N writes `stages/0N-name/output/<slug>-<artifact>.md`; stage N+1 lists it as an input.
- Load sections, not files ("Voice Rules" through "What the Voice Is NOT").
- One-way references; one canonical home per fact; CONTEXT.md routes and never holds content (25-80 lines).
- Triggers `setup` (questionnaire, all questions at once) and `status` (pipeline diagram from output folders).

When to use: any repeatable multi-stage job (research, reports, content, data pipelines). Not for a one-off fix.
Scaffold: `python3 <skill>/scripts/icm_scaffold.py <repo> <workspace-name> <stage> [<stage> ...]`.
Check: where the repo has `tools/icm-okf-check.py`, run it (`--scaffold DIR` before setup); it is the gate.
