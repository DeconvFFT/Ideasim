"""A backtest's summary says which items were scored without all the people their study planned to ask.

Each item's own report says it too, but nobody opens 140 reports: a score that leaves out the engineering leads, or
asks two of them, has to show where the scores are read."""
import json
import re
from pathlib import Path

import pytest

from ideasim import backtest as bt, gateway as g, sim

PANEL = Path(__file__).resolve().parent.parent / "fixtures" / "grounding" / "demo_population.csv"
FILLED = {"name": "Engineers", "filter": {"role": ["ml_engineer", "researcher"]}, "n_weight": 1}
THIN = {"name": "Small product leads", "filter": {"role": ["ai_product_lead"], "company_size": ["1-50"],
                                                  "price_sensitivity": ["mid"]}, "n_weight": 1}  # 2 rows of the table
NOBODY = {"name": "Students at big companies", "filter": {"role": ["student"], "company_size": ["500+"]},
          "n_weight": 1}


def _frozen_set(d: Path) -> dict:
    """12 items, frozen; returns the split."""
    d.mkdir()
    (d / "items.jsonl").write_text(bt.dump_items([bt.parse_item({
        "id": f"c-{i:02d}", "title": f"Crate {i}", "brief": f"A crate.\n\n## Arm: main\nA free library, c-{i:02d}.",
        "category": "library", "outcome_definition": "Reached 1,000 downloads", "outcome_date": "2026-03-01",
        "outcome": i % 2, "outcome_value": 10.0 * i, "sources": [{"url": f"https://example.invalid/{i}", "note": "x"}],
        "licence": "facts only", "provenance": "test", "synthetic": True}) for i in range(12)]))
    bt.freeze(d, seed=1)
    return json.loads((d / "split.json").read_text())


def _evaluate(tmp_path, plans: dict) -> tuple[dict, str, dict]:
    """Score the validation split on the mock; an item's plan has the segments plans[item id], else FILLED alone.
    Returns metrics.json, the summary's part on who was asked, and the swarm's rows of predictions.jsonl by item."""
    mock = sim.MockSim()

    def backend(req):
        r = mock(req)
        if req.role != "planner":
            return r
        segments = plans.get(re.search(r"A free library, (c-\d\d)\.", req.prompt).group(1), [FILLED])
        return g.Reply(json.dumps({**json.loads(r.text), "segments": segments}), 1, 1)

    out = tmp_path / "out"
    bt.evaluate(bt.BacktestConfig(set_dir=tmp_path / "set", out_dir=out, split="validation", grounding_path=PANEL,
                                  controls=False, n_boot=200, selfcheck_worlds=0, scorer="hashing",
                                  predictors=("hybrid", "base_rate")), backend)
    rows = [json.loads(line) for line in (out / "predictions.jsonl").read_text().splitlines()]
    (said,) = re.findall(r"\n## Who was asked[^\n]*\n\n(.*?)\n\n## ", (out / "metrics.md").read_text(), re.S)
    return (json.loads((out / "metrics.json").read_text()), said,
            {r["id"]: r for r in rows if r["predictor"] == "hybrid"})


def test_the_summary_names_the_items_scored_without_a_planned_segment(tmp_path):
    split = _frozen_set(tmp_path / "set")
    (lost, thin, *_), (dev_lost, *_) = split["validation"], split["dev"]
    m, said, rows = _evaluate(tmp_path, {lost: [FILLED, NOBODY], thin: [FILLED, THIN], dev_lost: [THIN, NOBODY]})
    n = len(split["validation"]) + len(split["dev"])
    assert m["segments"]["hybrid"] == {"runs": n, "unasked": sorted([lost, dev_lost]), "thin": sorted([thin, dev_lost])}
    assert f"2 of {n}" in said and {lost, dev_lost} == set(re.findall(r"c-\d\d", said))
    assert rows[lost]["segments_unasked"] == [NOBODY["name"]] and rows[lost]["segments_thin"] == []
    assert rows[dev_lost]["segments_thin"] == [THIN["name"]]


def test_the_summary_says_so_when_every_segment_was_filled(tmp_path):
    split = _frozen_set(tmp_path / "set")
    n = len(split["validation"]) + len(split["dev"])
    m, said, _ = _evaluate(tmp_path, {})
    assert m["segments"]["hybrid"] == {"runs": n, "unasked": [], "thin": []}
    assert "every planned segment" in said and f"all {n}" in said and not re.search(r"c-\d\d", said)


@pytest.mark.parametrize("segment, key", [(THIN, "thin"), (NOBODY, "unasked")])
def test_the_summary_leaves_out_the_half_that_did_not_happen(tmp_path, segment, key):
    split = _frozen_set(tmp_path / "set")
    m, said, _ = _evaluate(tmp_path, {split["validation"][0]: [FILLED, segment]})
    assert [k for k in ("unasked", "thin") if m["segments"]["hybrid"][k]] == [key]
    assert "0 of" not in said and "every planned segment" not in said


def test_an_item_whose_plan_fits_nobody_at_all_is_a_failure_and_not_a_run_that_asked_everyone(tmp_path):
    split = _frozen_set(tmp_path / "set")
    m, said, _ = _evaluate(tmp_path, {split["validation"][0]: [NOBODY]})
    n = len(split["validation"]) + len(split["dev"])
    assert m["cost"]["hybrid"]["failures"] == 1
    assert m["segments"]["hybrid"] == {"runs": n - 1, "unasked": [], "thin": []} and f"all {n - 1} runs" in said
