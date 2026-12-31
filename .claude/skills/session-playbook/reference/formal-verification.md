# Formal verification

Source: poteto, "The limits of formal methods, and how to layer them", "/statechart goes stable", "State machine modeling plus flow chart prompt", and pstack `statechart`, `create-formal-verification-skill` (MIT). URLs in `sources.md`.

Formal methods are one layer, not a silver bullet. They go where a part is costly to get wrong (concurrency, retries, distributed state, multi-device sync, money, auth, permissions, queues), after types, lint and tests already hold.

What they show: the code or model conforms to a spec under stated assumptions. Not that the spec is right, and not behaviour on all inputs.
- TLA+ checks a model of the design. The model drifts from the code.
- Bounded checkers (CBMC, Kani) check real code, only up to N steps.
- Dafny, Lean and z3 prove only the properties you wrote down.

## Steps

0. Statechart first. Extract the states and transitions from the code into a Mermaid `stateDiagram-v2` and have the owner confirm it is what they intend. Only a human can say the spec is right.
1. Write the invariants in plain words, one per line, each tied to a failure it prevents.
2. Encode them. TLA+ with TLC by default (every rule an INVARIANT). Keep the model small and state the bound (3 nodes, 4 messages).
3. Mutation check: a deliberately broken copy per property, and show the checker fails on it.
4. Drop each rule in turn and rerun, to see which states it was guarding. Draw the shortest path to each broken state on the statechart.
5. Reproduce every counterexample in the real code (a test or a driven run) before calling it a bug. A counterexample that does not reproduce means the model drifted.
6. One spec per subsystem, aligned to its boundary: `specs/<subsystem>/<name>.tla` with `<name>.mmd` beside it.
7. Run the checker in the verify command. Its output is evidence.
8. Never weaken a property to get green. If the property is wrong, say so and ask.
9. When the design changes, update the spec and the chart in the same change.

pstack's `/statechart` automates steps 0 to 4 but installs TLC and Java on first run, so it needs the owner's yes. Saumya's repos already use TLA+ with TLC (easerdr, aiengineerhq): reuse their layout before inventing a new one.
