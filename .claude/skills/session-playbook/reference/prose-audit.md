# Prose audit

Source: poteto, "Unstructured text in your codebase is a liability" and "Audit all unstructured agent-facing text (four-step prompt)". URLs in `sources.md`.

Agent-facing prose (CLAUDE.md, AGENTS.md, skills, agent files, hook injections, rules) costs tokens on every run and can make results worse. Keep a line only if it is judgment no check can make and it measurably helps.

## Step 1. Inventory

`python3 <skill>/scripts/prose_audit.py <repo>` lists every agent-facing text file with bytes, estimated tokens and lines, and flags lines that look like rules ("always", "never", "must", "do not"). It writes nothing unless you pass `--out`.

Classify each rule line:
- **Restates code**: the repo already shows it (config, types, file layout). Delete.
- **Enforceable**: a type, lint, test or hook could decide it. Convert with `correct.md`, then delete.
- **Judgment**: only a reader can decide it. Keep, concise.

## Step 2. Prune and enforce

Do the deletes and conversions. Each conversion is proved by a failing run on a real past mistake.

## Step 3. Ablation eval (before keeping judgment prose that is not obviously needed)

`prose_audit.py --plan` prints a plan to fill in. Shape:
- Conditions: A full text, B domain-only text, C minimal (owner rules only).
- 3 replicates per condition on the same frozen task set (real past tasks with known good outcomes).
- Pre-registered prune rule, written before any run, e.g. "drop the larger set unless its median beats the smaller by at least 2 points on the rubric".
- Leak check: from each transcript, list the files the agent actually opened. A condition that read the removed text through another path is invalid.
- Blinded grading: a separate judge sees outputs without condition labels, scores binary criteria, plus probe tests that run.

## Step 4. Scorecard, then delete

Table: item | bytes | class | action | evidence. Delete what lost or tied. Record kept items with the eval result.

Until an ablation has run, say so: "kept on judgment, not yet ablated". Do not claim a prose line helps without one.
