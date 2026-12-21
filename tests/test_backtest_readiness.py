"""What has to hold before the one sealed, paid backtest on real ventures: each test here is a fault an independent
review found, which would have wasted that run or misled the owner about it.

Everything runs for real except the model: the scripted stand-in, wrapped where a test needs a failure."""
import json
from pathlib import Path

import pytest

from ideasim import backtest as bt, cli, gateway as g, sim
from test_cli import _bt_copy, _cli, _printed_path, _real_set
from test_crates_backtest_build import build, full

FROZEN = {bt.SPLIT_NAME, bt.MANIFEST_NAME, bt.LEDGER_NAME}
# Small enough to run in a second: one persona per segment, the lexical scorer, no controls and no self-check.
QUICK = ("--per-segment", "1", "--no-controls", "--scorer", "hashing", "--selfcheck-worlds", "0")


def _results(out: str) -> tuple[dict, str]:
    """metrics.json and metrics.md of the run whose printed text is `out`."""
    page = _printed_path(out, "metrics:")
    return json.loads(page.with_name("metrics.json").read_text()), page.read_text()


# ---------------------------------------------------------------- freezing a real set needs the split spelled out

def test_freezing_a_real_set_without_fractions_is_refused_and_leaves_it_unfrozen(tmp_path, capsys):
    """A freeze cannot be undone, and the default split put 21 and 21 items in a sealed test whose proposed size was
    42 and 42."""
    sd = _real_set(tmp_path / "real-v1")
    rc, out, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1")
    assert (rc, out) == (5, "") and "--fractions" in err and "nothing was frozen" in err
    assert not FROZEN & {p.name for p in sd.iterdir()}
    rc, out, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1", "--fractions", "0.2,0.2,0.6")
    assert rc == 0, err
    assert bt.load_frozen(sd).split["fractions"] == [0.2, 0.2, 0.6]


def test_a_synthetic_set_still_freezes_with_the_default_split(tmp_path, capsys):
    sd = _bt_copy(tmp_path)
    for name in FROZEN:
        (sd / name).unlink()
    rc, _, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1")
    assert rc == 0, err
    assert bt.load_frozen(sd).split["fractions"] == list(bt.DEFAULT_FRACTIONS)


def test_the_build_prints_a_freeze_command_that_leaves_the_split_to_the_owner(tmp_path, capsys):
    """The command in final.json is the one the owner copies. It names --fractions with nothing chosen, so it is
    refused until the owner has filled it in."""
    b, _, fin, _ = full(tmp_path)
    command = fin["freeze"]
    assert command == f"ideasim backtest freeze {b.out / 'set'} --seed 7 --fractions DEV,VALIDATION,TEST"
    assert "--fractions DEV,VALIDATION,TEST" in build.__doc__
    with pytest.raises(SystemExit) as stop:
        cli.main(command.split()[1:])
    assert stop.value.code == 2 and "--fractions" in capsys.readouterr().err


# ---------------------------------------------------------------- the results say who answered

@pytest.mark.parametrize("backend, name, says", [
    ("mock", "mock", "Backend: mock. A scripted stand-in answered, not a model"),
    ("claude-cli", "claude-cli", "Backend: claude-cli."),
    ("record:{tmp}/r.jsonl", "claude-cli+recording", "Backend: claude-cli+recording."),
])
def test_the_results_name_the_backend_next_to_the_panel(tmp_path, capsys, monkeypatch, backend, name, says):
    """A free rehearsal on the mock and a paid run used to leave the same results behind."""
    monkeypatch.setattr(g, "ClaudeCLIBackend", sim.MockSim)
    rc, out, err = _cli(capsys, "backtest", "evaluate", _bt_copy(tmp_path), *QUICK, "--split", "dev", "--predictors",
                        "hybrid,base_rate", "--backend", backend.format(tmp=tmp_path), "--spend-ok", "--out",
                        tmp_path / "out")
    assert rc == 0, err
    m, page = _results(out)
    assert m["backend"] == name
    lines = page.splitlines()
    k = next(i for i, x in enumerate(lines) if x.startswith("Panel: "))
    assert lines[k + 1] == "" and lines[k + 2].startswith(says)


# ---------------------------------------------------------------- who may answer, and which panel is asked

DEMO = Path(bt.DEFAULT_GROUNDING)
RUST = DEMO.with_name("rust_developer_population.csv")
GATE = ("--predictors", "hybrid,single_call,base_rate", "--selfcheck-worlds", "20", "--selfcheck-fpr-worlds", "1000")


@pytest.fixture
def claude(monkeypatch) -> list:
    """Every request the paid backend was sent; the scripted stand-in answers in its place."""
    asked = []

    class StandIn(sim.MockSim):
        def __call__(self, req):
            asked.append(req)
            return super().__call__(req)

    monkeypatch.setattr(g, "ClaudeCLIBackend", StandIn)
    return asked


@pytest.fixture
def real(tmp_path) -> Path:
    """A frozen set of real-looking ventures: 8 dev items, 4 validation items, 8 in the sealed test."""
    sd = _real_set(tmp_path / "real-v1")
    bt.freeze(sd, seed=1, fractions=(0.4, 0.2, 0.4))
    return sd


def _scorings(sd: Path) -> list:
    return [e["kind"] for e in bt.Ledger(sd / bt.LEDGER_NAME).entries()]


def _evaluate(capsys, sd: Path, *argv) -> tuple[int, str, str]:
    return _cli(capsys, "backtest", "evaluate", sd, *QUICK, "--spend-ok", "--out", sd.parent / "out", *argv)


def _bare_copy(tmp_path: Path, sidecar: str | None) -> Path:
    """The made-up table under another name, with this text as its sidecar, or none."""
    panel = tmp_path / "panel.csv"
    panel.write_bytes(DEMO.read_bytes())
    if sidecar is not None:
        panel.with_suffix(".meta.json").write_text(sidecar)
    return panel


def test_the_mock_never_scores_a_real_sets_sealed_test(capsys, real):
    """The sealed test is scored once. The rehearsal command with --split test used it up for nothing, and could print
    an open gate."""
    rc, out, err = _evaluate(capsys, real, *GATE, "--split", "test", "--backend", "mock", "--grounding", RUST)
    assert (rc, out) == (5, "") and "the mock" in err and "--split dev" in err
    assert _scorings(real) == [] and not (real.parent / "out").exists()


def test_a_script_that_does_not_name_its_backend_cannot_score_a_real_sets_sealed_test(tmp_path, claude, real):
    with pytest.raises(bt.BacktestError, match="backend_name"):
        bt.evaluate(bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="test", grounding_path=RUST,
                                      scorer="hashing", per_segment=1, controls=False, selfcheck_worlds=20),
                    g.ClaudeCLIBackend())
    assert claude == [] and _scorings(real) == [] and not (tmp_path / "o").exists()


@pytest.mark.parametrize("panel", ["made up", "unlabelled"])
def test_a_replay_on_the_sealed_test_refuses_a_made_up_or_unlabelled_panel(tmp_path, capsys, real, panel):
    """A replay costs nothing, but the one scoring is spent all the same."""
    (rec := tmp_path / "r.jsonl").write_text("")
    path = DEMO if panel == "made up" else _bare_copy(tmp_path, None)
    rc, _, err = _evaluate(capsys, real, *GATE, "--split", "test", "--backend", f"recorded:{rec}", "--grounding", path)
    assert rc == 5 and "--grounding" in err and "sealed test" in err
    assert _scorings(real) == [] and not (real.parent / "out").exists()


@pytest.mark.parametrize("sidecar", [None, "{}", '{"fidelity": " "}', '{"fidelity": null, "source": "a survey"}'])
def test_a_paid_run_on_real_ventures_refuses_a_panel_that_does_not_say_what_it_is(tmp_path, capsys, claude, real,
                                                                                  sidecar):
    """Copy the made-up table without its sidecar and nothing says it is made up any more: 224 paid calls went out."""
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--backend",
                           "claude-cli", "--grounding", _bare_copy(tmp_path, sidecar))
    assert (rc, claude) == (5, []) and "panel.meta.json" in err and "--grounding" in err
    assert not (real.parent / "out").exists()


def test_a_script_gets_the_same_panel_refusal_as_the_command(tmp_path, claude, real):
    """evaluate's own default panel is the made-up one, and a script that calls it never passed the command's check."""
    with pytest.raises(bt.BacktestError, match="made-up"):
        bt.evaluate(bt.BacktestConfig(set_dir=real, out_dir=tmp_path / "o", split="dev", scorer="hashing",
                                      per_segment=1, controls=False, selfcheck_worlds=0), g.ClaudeCLIBackend())
    assert claude == [] and not (tmp_path / "o").exists()


def test_a_run_that_asks_no_panel_neither_checks_nor_names_one(tmp_path, capsys, claude, real):
    rc, out, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "single_call,base_rate", "--backend",
                             "claude-cli", "--grounding", tmp_path / "no-such-table.csv")
    assert rc == 0 and claude, err
    m, page = _results(out)
    assert m["panel"] is None and "\nPanel: none asked" in page


def test_every_item_is_asked_on_the_panel_the_results_name(tmp_path, capsys, monkeypatch, real):
    """The file changes under a run that is hours long. The results named the first table; 27 of 28 items were asked on
    the second."""
    panel = tmp_path / "panel.csv"

    def put(source: Path) -> None:
        for suffix in (".csv", ".meta.json"):
            panel.with_suffix(suffix).write_bytes(source.with_suffix(suffix).read_bytes())

    class Swaps(sim.MockSim):
        def __call__(self, req):
            if req.role == "planner":
                put(DEMO)
            return super().__call__(req)

    monkeypatch.setattr(g, "ClaudeCLIBackend", Swaps)
    put(RUST)
    rc, out, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--backend",
                             "claude-cli", "--grounding", panel)
    assert rc == 0, err
    named = _results(out)[0]["panel"]["source"]
    reports = list((real.parent / "out").rglob("report.json"))
    assert len(reports) == 8 and "State of Rust" in named
    assert {json.loads(p.read_text())["grounding"]["source"] for p in reports} == {named}


@pytest.mark.parametrize("table, sidecar", [("name,region\nAna,EU\n", None), ("id,region\np1,EU\n", "not json"),
                                            ("id,region\np1,EU\n", '["a list"]')])
def test_a_panel_that_cannot_be_read_is_refused_by_name(tmp_path, capsys, claude, real, table, sidecar):
    panel = _bare_copy(tmp_path, sidecar)
    panel.write_text(table)
    rc, _, err = _evaluate(capsys, real, "--split", "dev", "--predictors", "hybrid,base_rate", "--backend",
                           "claude-cli", "--grounding", panel)
    assert (rc, claude) == (5, []) and f"cannot read the panel {panel}" in err and "Traceback" not in err
