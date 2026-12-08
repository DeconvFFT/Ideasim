# Formal verification

When: the cost of a wrong invariant is high: concurrency, retries, distributed state, multi-device sync, money, auth, permission models, queues.

Pick the tool
- TLA+ with TLC (default): state machines, protocols, workflows. Model the design, not the code.
- Lean: critical math, algorithms, libraries where a proof pays.
- Property-based tests (Hypothesis, fast-check): data transforms, parsers, UI state.
- Runtime assertions and contracts for invariants that must hold in production.

Steps
1. Write the invariants in plain words first, one per line, each tied to a failure it prevents.
2. Encode them (spec + properties). Keep the model small; state the bound (e.g. 3 nodes, 4 messages).
3. Mutation check: make a deliberately broken copy for each property and show the checker fails on it. A property that never fails proves nothing.
4. Run the checker in CI or a hook; the result is evidence in the report.
5. Never weaken a property to get green. If the property is wrong, say so and ask.
6. Keep spec and code in step: when the design changes, update the spec in the same change.

Saumya's repos already use TLA+/TLC (easerdr, aiengineerhq): reuse their layout before inventing a new one.
