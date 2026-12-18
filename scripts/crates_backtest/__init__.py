"""Build pipeline for the crates.io backtest set (frame: first releases 2026-09-17 to 2026-10-14, organic downloads).

Modules, each small and tested on its own (tests/test_crates_backtest_*.py):

- `frame`     the fixed sampling numbers: seed, page caps, case target, control ratio, User-Agent, rates.
- `rules_v2`  inclusion rules I1 to I8 and the kind rule, pure and frozen (its sha256 goes into the frame).
- `store`     raw responses kept gzip-compressed with their sha256 and retrieval time; re-runs read from here.
- `client`    crates.io and static.crates.io GET, one request per second, every request logged.
- `github`    GitHub search for I6 through `gh api`, at most 30 calls a minute, batched 8 repositories a call.
- `listing`   seek tokens, the seeded page-time draws and the listing prefilter (frame section 3).
- `checks`    fetches what one crate needs and applies the rules in order, stopping at the first failure.
- `selection` Stage A, Stage B, the stop rules and the extension (sections 1 and 4); writes candidates.
- `final`     the final draw within kind and the weights of section 4, as pure functions.
- `smoke`     a guarded real-network check that touches only crates already in seen_crates.txt.
- `label`     the label of section 5: organic downloads S per version, exact, waiting rather than imputing.
- `brief`     the launch-time brief of section 6, ported from the pilot's brief.py (its sha256 goes into provenance).
- `licence`   the package's licence files read as untrusted data and matched against the declared licence.
- `items`     harness items with sources, provenance, launch-time features and section 8 flags.
- `blind`     the blind read of section 7.6: 20 eligible candidates with stage and downloads hidden.
- `recompute` every label again from the archive alone, after 2027-03-14.
- `build`     the one command: `python scripts/crates_backtest/build.py <stage> --out DIR`, plus --dry-run.
"""
