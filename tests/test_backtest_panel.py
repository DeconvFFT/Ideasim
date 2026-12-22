"""A backtest says who it asked, and a paid run on real ventures refuses a made-up panel.

The default --grounding is the demo table (machine-learning roles, travellers, students). A paid run of the crates set
with that default would cost the owner money and measure the wrong people."""
import json
from pathlib import Path

import pytest

from ideasim import backtest as bt
from ideasim import cli, plan, sim

ROOT = Path(__file__).resolve().parent.parent
PANEL = ROOT / "fixtures" / "grounding" / "rust_developer_population.csv"
FLAGS = ["--split", "dev", "--per-segment", "1", "--no-controls", "--scorer", "hashing", "--selfcheck-worlds", "0",
         "--predictors", "hybrid,base_rate"]


def _set(tmp_path: Path, synthetic: bool) -> Path:
    url = "https://example.invalid/synthetic/" if synthetic else "https://crates.io/crates/"
    items = [bt.parse_item({
        "id": f"c-{i:02d}", "title": f"Crate {i}", "brief": f"A crate.\n\n## Arm: main\nA free library, {i}.",
        "category": "library", "outcome_definition": "Reached 1,000 downloads", "outcome_date": "2026-03-01",
        "outcome": i % 2, "outcome_value": 10.0 * i, "sources": [{"url": f"{url}c{i}", "note": "page"}],
        "licence": "facts only", "provenance": "test", "synthetic": synthetic}) for i in range(12)]
    d = tmp_path / "set"
    d.mkdir()
    (d / "items.jsonl").write_text(bt.dump_items(items))
    bt.freeze(d, seed=1)
    return d


def _evaluate(monkeypatch, tmp_path, d, backend, *grounding) -> tuple[int, list]:
    """The real CLI; only the Claude call is mocked."""
    asked = []
    mock = sim.MockSim()
    monkeypatch.setattr(cli, "make_backend", lambda spec, spend_ok=False:
                        lambda req: (asked.append(req), mock(req))[1])
    argv = ["backtest", "evaluate", str(d), "--backend", backend, "--spend-ok", "--out", str(tmp_path / "out"),
            *FLAGS, *grounding]
    return cli.main(argv), asked


@pytest.mark.parametrize("backend", ["claude-cli", "record:calls.jsonl"])
def test_a_paid_run_on_a_real_set_refuses_the_made_up_panel_before_any_call(monkeypatch, tmp_path, capsys, backend):
    code, asked = _evaluate(monkeypatch, tmp_path, _set(tmp_path, False), backend)
    assert (code, asked) == (5, [])
    assert "--grounding" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("synthetic, backend, grounding", [
    (False, "claude-cli", ["--grounding", str(PANEL)]),  # a real set with the panel its owner approved
    (False, "mock", []),  # a rehearsal costs nothing
    (True, "claude-cli", []),  # a synthetic set only tests the harness
])
def test_every_other_run_goes_ahead(monkeypatch, tmp_path, synthetic, backend, grounding):
    code, asked = _evaluate(monkeypatch, tmp_path, _set(tmp_path, synthetic), backend, *grounding)
    assert code == 0 and asked


def test_the_results_name_the_panel(monkeypatch, tmp_path):
    code, _ = _evaluate(monkeypatch, tmp_path, _set(tmp_path, False), "mock", "--grounding", str(PANEL))
    (m,) = (tmp_path / "out").rglob("metrics.json")
    table = plan.Grounding.load(PANEL)
    assert code == 0
    assert json.loads(m.read_text())["panel"] == {
        "source": table.source, "fidelity": table.fidelity, "rows": len(table.rows), "sha256": bt._sha(
            PANEL.read_bytes())}
    assert f"{len(table.rows)} rows" in (page := m.with_suffix(".md").read_text()) and table.source in page
    assert table.fidelity in page
