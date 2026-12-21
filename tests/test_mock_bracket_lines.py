"""A real backtest brief is a README: it can hold TOML headers and end with a bracketed note. The mock planner reads
offer names from bracketed lines, so such a line must not stop a mocked run (found by rehearsing the crates set)."""
import json
from pathlib import Path

from ideasim import run as run_mod
from ideasim import sim
from ideasim.gateway import Budget, Gateway

POP = Path(__file__).resolve().parents[1] / "fixtures" / "grounding" / "demo_population.csv"
BRIEF = """---
title: tidy-crate
category: Developer library (Rust)
---

## Arm: main

**tidy-crate 0.1.0** sorts a workspace's manifest.

[dependencies]
tidy-crate = "0.1"

Run it before each commit.

[README truncated]
"""


def test_a_brief_with_toml_headers_and_a_bracketed_last_line_runs_on_the_mock(tmp_path):
    idea = tmp_path / "tidy-crate.md"
    idea.write_text(BRIEF)
    res = run_mod.run(run_mod.RunConfig(idea_path=idea, grounding_path=POP, out_dir=tmp_path / "out", seed=1,
                                            per_segment=2, controls=False),
                      Gateway(backend=sim.MockSim(), budget=Budget(usd=50.0)))
    assert [a["arm"] for a in res.report["arms"]] == ["main"]
    assert list(json.loads((tmp_path / "out" / res.run_id / "plan.json").read_text())["degraded"]) == ["main"]
