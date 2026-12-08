import json
from pathlib import Path

import pytest

from ideasim import cli

ROOT = Path(__file__).resolve().parent.parent
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"


def test_cli_run_with_mock_backend_writes_a_report(tmp_path, capsys):
    rc = cli.main(["run", str(IDEA), "--backend", "mock", "--out", str(tmp_path), "--per-segment", "4",
                   "--no-controls", "--seed", "3"])
    assert rc == 0
    out = capsys.readouterr().out
    run_dir = Path(out.strip().splitlines()[-1].split("report: ", 1)[1]).parent
    assert (run_dir / "report.md").exists()
    assert json.loads((run_dir / "report.json").read_text())["backend"] == "mock"


def test_cli_report_prints_an_existing_report(tmp_path, capsys):
    cli.main(["run", str(IDEA), "--backend", "mock", "--out", str(tmp_path), "--per-segment", "3", "--no-controls"])
    run_dir = Path(capsys.readouterr().out.strip().splitlines()[-1].split("report: ", 1)[1]).parent
    assert cli.main(["report", str(run_dir)]) == 0
    assert "# Idea Sim report" in capsys.readouterr().out


def test_cli_refuses_unknown_backend(tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["run", str(IDEA), "--backend", "zep-cloud", "--out", str(tmp_path)])


def test_cli_budget_stop_returns_nonzero(tmp_path, capsys):
    rc = cli.main(["run", str(IDEA), "--backend", "mock", "--out", str(tmp_path), "--budget-usd", "0.0001",
                   "--no-controls"])
    assert rc == 3
    assert "budget" in capsys.readouterr().err.lower()
