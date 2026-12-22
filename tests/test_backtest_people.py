"""scripts/backtest_people.py: who a backtest asked, per split, on the evaluation's own files."""
import json
import shutil
import sys
from pathlib import Path

from ideasim import cli

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import backtest_people as bp  # noqa: E402

RUST = ROOT / "fixtures" / "grounding" / "rust_developer_population.csv"


def test_each_split_says_in_how_many_items_someone_of_each_kind_was_asked(tmp_path, capsys):
    argv = ["backtest", "evaluate", str(ROOT / "fixtures" / "backtest" / "synthetic-v1"), "--split", "validation",
            "--backend", "mock", "--scorer", "hashing", "--no-controls", "--per-segment", "2",
            "--selfcheck-worlds", "0",
            "--predictors", "hybrid,base_rate", "--grounding", str(RUST), "--out", str(tmp_path / "out")]
    assert cli.main(argv) == 0
    out = next(p for p in (tmp_path / "out").rglob("predictions.jsonl")).parent
    capsys.readouterr()

    # One dev item's people become managers, so the count has to tell them from the rest.
    rows = [json.loads(x) for x in (out / "predictions.jsonl").read_text().splitlines()]
    dev = [r["run_id"] for r in rows if r["predictor"] == "hybrid" and r["split"] == "dev"]
    for run in dev:
        f = out / "runs" / "hybrid" / run / "personas.jsonl"
        people = [json.loads(x) for x in f.read_text().splitlines()]
        for p in people:
            p["traits"]["work_role"] = "manages_developers" if run == dev[0] else "writes_software"
        f.write_text("".join(json.dumps(p) + "\n" for p in people))
    found = bp.people(out, "work_role")
    assert set(found) == {"dev", "validation"} and found["dev"]["items"] == len(dev)
    assert found["dev"]["with"]["manages_developers"] == 1 and found["dev"]["people"]["manages_developers"] == 2
    assert found["dev"]["with"]["writes_software"] == len(dev) - 1
    assert 0 in found["dev"]["with"].values()  # a kind the panel has and nobody asked is shown, as 0

    assert bp.main([str(out), "work_role"]) == 0
    assert f"  manages_developers: asked in 1 of {len(dev)} items, 2 people in all" in capsys.readouterr().out
    (out / "predictions.jsonl").unlink()  # as when the run stopped at its cap
    shutil.rmtree(out / "runs" / "hybrid" / dev[1])
    assert set(stopped := bp.people(out, "work_role")) == {"so far"}
    assert stopped["so far"]["items"] == found["dev"]["items"] + found["validation"]["items"] - 1
