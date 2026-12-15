"""The model check passes a real run of the fixed task and fails each way a run can go wrong.

One run of the real CLI on the mock backend (the only thing mocked is the Claude call) feeds every test; each failure
case edits a copy of that run's output."""
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import model_check as mc  # noqa: E402

PINS = ["worker=claude-haiku-5-5", "planner=claude-opus-5-5", "judge=claude-opus-5-5"]


@pytest.fixture(scope="module")
def good_run(tmp_path_factory):
    out = tmp_path_factory.mktemp("mc") / "check"
    assert mc.main(["run", str(out), "--seeds", "0", "--backend", "mock", *sum((["--expect", p] for p in PINS), [])]) == 0
    return out


@pytest.fixture
def copy(good_run, tmp_path):
    dst = tmp_path / "check"
    shutil.copytree(good_run, dst)
    return dst


def _report(out: Path) -> Path:
    (p,) = out.glob("seed-0/run-*/report.json")
    return p


def _edit(out: Path, fn):
    p = _report(out)
    r = json.loads(p.read_text())
    fn(r)
    p.write_text(json.dumps(r))


def test_a_real_run_of_the_fixed_task_passes(good_run, capsys):
    assert mc.main(["verify", str(good_run), *sum((["--expect", p] for p in PINS), [])]) == 0
    s = json.loads(capsys.readouterr().out)
    assert (s["seeds"], s["passed"], s["pass_rate"], s["backend"]) == (1, 1, 1.0, "mock")
    assert s["usd"] > 0 and s["tokens"] > 0 and s["seconds"] > 0
    assert s["models"]["worker"] == "claude-haiku-5-5"


def test_a_flagged_report_fails_and_names_the_flag(copy):
    _edit(copy, lambda r: r.update(status="flagged", flags=["control failed: framing_flip"]))
    s = mc.verify(copy, {})
    assert not s["ok"] and s["pass_rate"] == 0.0
    assert "control failed: framing_flip" in s["per_seed"][0]["problems"][0]


def test_the_wrong_arm_winning_fails(copy):
    def swap(r):
        for a in r["arms"]:
            a["rank"] = 2 if a["arm"] == mc.WINNER else 1
        for p in r["pairwise"]:
            p["diff"] = -p["diff"]
    _edit(copy, swap)
    problems = mc.verify(copy, {})["per_seed"][0]["problems"]
    assert any("ranked 2" in x for x in problems) and any("not clearly ahead" in x for x in problems)


def test_a_difference_that_is_not_clear_fails(copy):
    _edit(copy, lambda r: [p.update(clear=False) for p in r["pairwise"]])
    assert not mc.verify(copy, {})["ok"]


def test_a_model_other_than_the_expected_one_fails(copy):
    s = mc.verify(copy, {"worker": "claude-haiku-9-9"})
    assert not s["ok"] and "worker ran 'claude-haiku-5-5', expected 'claude-haiku-9-9'" in s["per_seed"][0]["problems"]


def test_a_nonzero_exit_fails_even_with_a_good_report(copy):
    rec = copy / "seed-0" / mc.RECORD
    rec.write_text(json.dumps({**json.loads(rec.read_text()), "exit": 4}))
    assert "the run exited 4" in mc.verify(copy, {})["per_seed"][0]["problems"][0]


def test_one_failing_seed_out_of_two_gives_half_and_fails(copy):
    shutil.copytree(copy / "seed-0", copy / "seed-1")
    p = next((copy / "seed-1").glob("run-*/report.json"))
    p.write_text(json.dumps({**json.loads(p.read_text()), "status": "blocked", "flags": ["judge blocked the report"]}))
    s = mc.verify(copy, {})
    assert (s["seeds"], s["passed"], s["pass_rate"], s["ok"]) == (2, 1, 0.5, False)


def test_seeds_on_different_models_cannot_be_pooled(copy):
    shutil.copytree(copy / "seed-0", copy / "seed-1")
    p = next((copy / "seed-1").glob("run-*/report.json"))
    r = json.loads(p.read_text())
    r["models"]["worker"] = "claude-haiku-9-9"
    p.write_text(json.dumps(r))
    s = mc.verify(copy, {})
    assert not s["ok"] and "same backend and models" in s["problems"][0]


def test_nothing_to_check_is_a_failure_not_a_pass(tmp_path):
    s = mc.verify(tmp_path, {})
    assert not s["ok"] and s["seeds"] == 0 and s["problems"]
    (tmp_path / "seed-0").mkdir()
    assert not mc.verify(tmp_path, {})["ok"]


def test_run_refuses_a_folder_that_already_has_the_seed(good_run):
    with pytest.raises(SystemExit, match="already exists"):
        mc.run_seed(good_run, 0, "mock", 5.0)


def test_expect_needs_role_equals_model():
    with pytest.raises(SystemExit, match="role=model"):
        mc.main(["verify", ".", "--expect", "worker"])
