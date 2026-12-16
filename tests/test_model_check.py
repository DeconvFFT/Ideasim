"""The model check passes a real run of the fixed task and fails each way a run can go wrong.

One run of the real CLI on the mock backend (the only thing mocked is the Claude call) feeds every test; each failure
case edits a copy of that run's output."""
import json
import re
import shutil
import subprocess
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
    expect = [x for p in PINS for x in ("--expect", p)]
    assert mc.main(["run", str(out), "--seeds", "0", "--backend", "mock", *expect]) == 0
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
    w = s["per_role"]["worker"]
    assert w["calls"] > 0 and w["p99_seconds"] is not None and w["unusable_share"] == 0.0


def test_a_flagged_report_fails_and_names_the_flag(copy):
    _edit(copy, lambda r: r.update(status="flagged", flags=["control failed: framing_flip"]))
    s = mc.verify(copy, {})
    assert not s["ok"] and s["pass_rate"] == 0.0
    assert "control failed: framing_flip" in s["per_seed"][0]["problems"][0]


def test_a_planner_caveat_does_not_fail_a_seed_and_the_seed_lists_it(copy):
    # O20: a careful planner nearly always names some limit on reading a result; only a blocker fails a seed.
    caveat = "income_band does not say whether it is household or business income"
    _edit(copy, lambda r: r.update(plan_caveats=[caveat]))
    s = mc.verify(copy, {})
    assert s["ok"] and s["per_seed"][0]["passed"]
    assert (s["per_seed"][0]["planner_blockers"], s["per_seed"][0]["planner_caveats"]) == ([], [caveat])


@pytest.mark.parametrize("key", ["plan_blockers", "plan_problems"])  # a report from before O20 fails closed
def test_a_planner_blocker_fails_a_seed_even_if_the_report_says_ok(copy, key):
    blocker = "no grounding column picks out the buyer the brief names"
    _edit(copy, lambda r: r.update({key: [blocker]}))
    row = mc.verify(copy, {})["per_seed"][0]
    assert not row["passed"] and row["planner_blockers"] == [blocker]
    assert f"the planner named a blocker: {blocker}" in row["problems"]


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


def _log(out: Path, rows: list[dict]) -> None:
    (out / "seed-0" / "cost.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_the_summary_gives_each_role_s_calls_unusable_replies_effort_and_p99_seconds(copy):
    rows = [{"role": "worker", "usd": 0.01, "seconds": float(i), "effort": "medium"} for i in range(100, 0, -1)]
    rows[5]["incident"], rows[6]["incident"] = "cut_off", "refused"
    rows += [{"role": "planner", "usd": 0.5, "seconds": 7.0, "effort": "high"},
             {"role": "writer", "usd": 0.25, "effort": "medium", "incident": "empty"}]
    _log(copy, rows)
    s = mc.verify(copy, {})["per_role"]
    assert s["worker"] == {"calls": 100, "replayed": 0, "cut_off": 1, "refused": 1, "empty": 0, "unusable_share": 0.02,
                           "efforts": ["medium"], "p99_seconds": 99.0, "max_seconds": 100.0, "usd": 1.0}
    assert (s["planner"]["calls"], s["planner"]["p99_seconds"], s["planner"]["efforts"]) == (1, 7.0, ["high"])
    assert (s["writer"]["p99_seconds"], s["writer"]["unusable_share"]) == (None, 1.0)


def test_per_role_figures_pool_every_seed(copy):
    _log(copy, [{"role": "worker", "usd": 0.01, "seconds": 1.0, "effort": "medium"}])
    shutil.copytree(copy / "seed-0", copy / "seed-1")
    (copy / "seed-1" / "cost.jsonl").write_text(json.dumps({"role": "worker", "usd": 0.02, "seconds": 3.0,
                                                            "effort": "low", "incident": "cut_off"}) + "\n")
    w = mc.verify(copy, {})["per_role"]["worker"]
    assert (w["calls"], w["cut_off"], w["max_seconds"], w["usd"]) == (2, 1, 3.0, 0.03)
    assert w["efforts"] == ["low", "medium"]


def test_a_seed_records_its_cap_and_the_share_of_it_spent(copy):
    s = mc.verify(copy, {})["per_seed"][0]
    assert s["budget_usd"] == 5.0 and s["cap_share"] == round(s["usd"] / 5.0, 4)


def test_a_call_answered_from_a_recording_is_counted_but_never_timed(copy):
    _log(copy, [{"role": "worker", "usd": 0.01, "seconds": 9.0, "effort": "medium"},
                {"role": "worker", "usd": 0.01, "seconds": 0.0, "effort": "medium", "replayed": True},
                {"role": "judge", "usd": 0.05, "seconds": 0.0, "effort": "medium", "replayed": True}])
    s = mc.verify(copy, {})["per_role"]
    assert (s["worker"]["calls"], s["worker"]["replayed"], s["worker"]["p99_seconds"]) == (2, 1, 9.0)
    assert (s["judge"]["replayed"], s["judge"]["p99_seconds"], s["judge"]["max_seconds"]) == (1, None, None)


# --- the fixed task's inputs: a careful planner must find no blocker in them (open items O17 and O20) ---

from ideasim import idea as idea_mod  # noqa: E402
from ideasim import plan as plan_mod  # noqa: E402
from ideasim.run import RunConfig  # noqa: E402

TASK = idea_mod.load(mc.IDEA)
TABLE = plan_mod.Grounding.load(mc.GROUNDING)
JUDGEMENT_WORDS = ("simple", "easy", "saves", "hassle", "expensive", "cheap", "thorough", "complicated", "best",
                   "powerful", "tedious", "burden")


def _prompt_text() -> list[str]:
    """Everything of the task that a prompt reads: the brief, each offer, each degraded variant and the table."""
    return [TASK.brief, *(a.text for a in TASK.arms), *TASK.degraded.values(),
            *TABLE.columns, *(v for vals in TABLE.columns.values() for v in vals)]


def test_no_text_a_prompt_reads_says_the_task_is_a_fixture_or_a_test():
    hits = [t for t in _prompt_text() if re.search(r"fixture|\btest|model.check", t, re.I)]
    assert hits == []


def test_the_offers_and_the_degraded_variant_share_one_layout_of_labelled_facts():
    def labels(text):
        return tuple(line.split(":", 1)[0] for line in text.splitlines() if line.strip())
    layouts = {labels(a.text) for a in TASK.arms} | {labels(t) for t in TASK.degraded.values()}
    assert len(layouts) == 1 and len(next(iter(layouts))) >= 3, layouts
    assert all(":" in line for a in TASK.arms for line in a.text.splitlines() if line.strip())


def test_no_offer_describes_itself_with_a_judgement_word():
    texts = [a.text for a in TASK.arms] + list(TASK.degraded.values())
    assert [w for t in texts for w in JUDGEMENT_WORDS if re.search(rf"\b{w}", t, re.I)] == []


def test_the_table_picks_out_the_one_buyer_the_brief_names_with_room_for_a_full_segment():
    assert set(mc.BUYER) <= set(TABLE.columns)
    assert all(set(v) <= set(TABLE.columns[c]) for c, v in mc.BUYER.items())
    pool = [r for r in TABLE.rows if all(r[c] in v for c, v in mc.BUYER.items())]
    assert len(pool) >= 3 * RunConfig.per_segment  # the largest segment (weight 3) samples with no repeats
    assert all(phrase in TASK.brief for phrase in mc.BUYER_WORDS)


def test_only_employees_have_no_business_and_every_employee_has_none():
    business = [c for c in TABLE.columns if c != "work_status" and "not_applicable" in TABLE.columns[c]]
    assert business
    for r in TABLE.rows:
        employee = r["work_status"] == "employee"
        assert all((r[c] == "not_applicable") == employee for c in business), r


def test_the_generator_writes_the_committed_table_byte_for_byte(tmp_path):
    out = tmp_path / mc.GROUNDING.name
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_solo_bookkeeping_population.py"), str(out)],
                   check=True, capture_output=True)
    assert out.read_bytes() == mc.GROUNDING.read_bytes()
    meta = mc.GROUNDING.with_suffix(".meta.json")
    assert out.with_suffix(".meta.json").read_bytes() == meta.read_bytes()
    assert json.loads(meta.read_text())["fidelity"] == "synthetic-fixture"


def test_a_mock_run_of_the_task_has_no_planner_blocker_or_caveat(good_run):
    r = json.loads(_report(good_run).read_text())
    assert (r["plan_blockers"], r["plan_caveats"]) == ([], [])


def test_a_run_of_the_task_reads_the_model_check_s_own_table(good_run):
    r = json.loads(_report(good_run).read_text())
    assert r["grounding"]["source"] == TABLE.source
    assert TABLE.source != plan_mod.Grounding.load(ROOT / "fixtures" / "grounding" / "demo_population.csv").source
    assert r["idea"]["sha256"] == TASK.sha256
