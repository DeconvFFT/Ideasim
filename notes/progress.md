# Progress (append-only)

## 2026-12-08

- M0-M2 committed earlier (09e5d19, 50a5b9e, aa4461e).
- M3 committed 831ec7f: controls with frozen reference set incl. probe and degraded pair; two-lens judge; scorer
  qualification gate in every report. Owner chose a local neural embedder over relaxing the gate.
- Scorer: fresh labelled data (800 agent-written answers, double-labelled blind), selection on dev/validation,
  one sealed run: Spearman 0.920 sealed (0.834 on natural answers), 0.943 on the pre-committed blind set (was 0.747).
  Details: notes/scorer_hillclimb.md.
- sentence-transformers dropped: it pulls scipy, whose wheel bundles GPL (runtime-exception) Fortran libraries that
  the licence gate flags. Embeddings use transformers + torch directly; the licence gate was not relaxed.
- Controls measured on a sampled mock, 40 seeds per cell: SPEC rules false-alarm 17% (order) and up to 12% (framing)
  on honest runs; calibrated paired tests hold 5% and detect 0.2-point biases 97% of the time. Shipped rules
  unchanged pending owner decision (notes/control_rules.md).
- New personal cloud environment "Ideasim" (owner-approved prompts) allowing Hugging Face hosts for the one-time
  model download; runs stay offline.
- In flight: slices web+security, backtest harness, dream pass, local worker backend (implement, two reviewers,
  fixer, verifier); backtest candidate research (post-cutoff crowdfunding and Show HN outcomes) for owner review.

## 2026-12-15

- Playbook v2 kit from DeconvFFT/aiengineerhq main (3a1f932) committed f642487, with notes/model-check.md and its
  tested checker scripts/model_check.py. v1's research/ files kept pending the owner; hooks not wired.
- M4 (backtest harness, read-only web UI, local worker backend, CLI) and M5 (dream pass) integrated, plus the harness
  changes from the unhobbling audit (notes/audit/harness-audit.md). One commit, because cli.py, gateway.py and
  tests/test_cli.py carry both milestones and a split tree would not be the one that was tested.
- Evidence: full gate (scripts/check.sh) passes with no xfail; user-path transcript
  notes/evidence/2026-12-15-m4-m5-cli-smoke.txt from scripts/smoke_cli.sh (mock backend, every exit code as expected).
- Not run: anything on real models (spends the owner's subscription), TLC on specs/dream_gate.tla (no jar).
- Backtest candidate hosts (HN, Kickstarter, Indiegogo, Gamefound) were declined by the owner on 2026-12-09; the real
  backtest set (O1) waits on the owner. Open decisions and code items: notes/open-items.md.
- Harness audit check: one finding still missing (usage not logged by billing class) and three note fixes; taken up
  in the next coding round with the C-items from notes/open-items.md.
