# The inverse pyramid (poteto)

Where this comes from:
- "You don't need a software factory, you need solid software engineering" and "The Inverse Pyramid of Trusting Agents" (poteto.fyi copies of poteto's X posts, URLs in `sources.md`). Put most effort into the deterministic top of the pyramid, prose and human review at the bottom.
- The talk "All Code Is Slop (Except Mine)" (AI Engineer CODE 2026) draws three or four layers: deterministic code and static analysis, runtime and formal verification, prose, human review.
- The seven-rung table below is the kit's expansion of poteto's Dec 7 2026 X post (https://x.com/poteto/status/2130046873268334977), which this environment could not open (robots). Treat the tool picks as ours.
- The Dec 11 2026 "software factories as code" QR posts are a joke on the term. One decodes to an ASCII potato labelled "software factory". There is nothing in them to install.

The point, in our words: what makes agents reliable is code the repo owns and runs, not prose that needs evals and tokens to work. Agents copy what they see, so the codebase itself is the memory.

## Layers, most effort first

| # | Layer | What it buys | Python picks | TypeScript picks |
|---|-------|--------------|--------------|------------------|
| 1 | Codebase shape | The right thing is the easy thing | types, dataclasses or pydantic, deep modules, illegal states unrepresentable, constraints in file paths (`*_hot.py`) plus a path-scoped lint, libcst codemods, delete dead code and legacy APIs | strict types, discriminated unions, branded types, path conventions (`*.hot.ts`) plus lint, ts-morph or jscodeshift codemods |
| 2 | Static analysis | Catch before anything runs | pyright or mypy strict, ruff, import-linter, vulture, build-failing budgets | tsc --noEmit strict, eslint custom rules with root-cause messages, dependency-cruiser, knip, bundle budgets |
| 3 | Empirical checks | Behaviour on real paths | pytest integration and e2e, inline snapshots, hypothesis, mutmut, the repo's verify skill driving the app, evals | vitest, playwright, inline snapshots, fast-check, stryker, verify skill, evals |
| 4 | Runtime | What really happens | asserts and invariants, record and replay, deterministic simulation, tracing, canaries | same |
| 5 | Formal, where a part needs it | Conformance to a spec, under its assumptions | statechart first, TLA+ with TLC, z3, Dafny, Lean | statechart, TLA+ with TLC, z3 |
| 6 | Feedback loop | Makes 1 to 5 fast enough for agents | one verify command, CI gate, pre-commit, hermetic builds, sandboxes per agent | same |
| 7 | Prose | Only what no check can decide | CLAUDE.md lines, skills, prompts, each passing an ablation | same |
| 8 | Owner review | Judgment on the environment, not every diff | artifacts (video, screenshots, statecharts, checker output), sampled PRs, revert rate | same |

The order is effort, not a strict pipeline. Formal methods are selective: they go where a part is costly to get wrong, after types, lint and tests (see `formal-verification.md`). Prefer tests of behaviour through public paths over unit tests of internals, and use mutation testing to show a test can catch a bug.

## How to use it in a session

1. Correction, review comment or new rule: run `correct.md`. Find the highest layer that can enforce it, build that check, show it fails on the real past mistake, wire it into the verify command. Prose only if no layer can decide it, and then it must pass `prose-audit.md`.
2. Starting in a repo: `python3 <skill>/scripts/ladder_audit.py <repo>`. It lists the layers present and the next cheapest gate. Propose that gate. Adding tools or CI goes through the owner's ask-first rule.
3. Before automating a loop (overnight runs, auto-fix bots): a lint stops new cases, old cases are cleaned, verification is strong. Then automate.
4. Done means the repo's gates pass, run for real, with the output and an evidence artifact.
5. Comments: none that restate code or justify a workaround. Encode the constraint (type, lint, test, runtime check) or delete the code that needs it. Keep notes only on things we cannot change. A workaround comment spreads because agents copy it.
