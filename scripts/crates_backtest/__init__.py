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

Labels (frame section 5) are not computed here: `selection.run` takes a labeler callable, written in part 2.
"""
