import json
from pathlib import Path

import pytest

from ideasim import egress, gateway as g, idea as idea_mod, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"


def _run(tmp_path, backend=None, seed=7, **kw):
    calls = []
    inner = backend or sim.MockSim()

    def spy(req):
        calls.append(req)
        return inner(req)

    gw = g.Gateway(backend=spy, budget=g.Budget(usd=5.0), log_path=tmp_path / "cost.jsonl")
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / "out", seed=seed,
                            per_segment=6, controls=False, **kw)
    res = run_mod.run(cfg, gw)
    return res, calls


def test_idea_parser_reads_arms_and_degraded_variants():
    i = idea_mod.load(IDEA)
    assert i.title.startswith("Pocket Bookkeeper")
    assert [a.name for a in i.arms] == ["self-serve", "done-for-you"]
    assert "without automatic categorisation" in i.degraded["self-serve"]


def test_end_to_end_run_writes_report_json_and_md(tmp_path):
    res, calls = _run(tmp_path)
    rj = json.loads((res.out_dir / "report.json").read_text())
    md = (res.out_dir / "report.md").read_text()
    assert {a["arm"] for a in rj["arms"]} == {"self-serve", "done-for-you"}
    for a in rj["arms"]:
        assert a["ci"][0] <= a["mean"] <= a["ci"][1]
        assert len(a["distribution"]) == 5
    assert rj["arms"][0]["rank"] == 1
    assert "Caveats" in md and "synthetic-fixture" in md
    assert rj["grounding"]["fidelity"] == "synthetic-fixture"
    assert rj["objections"] and all(q["text"] for o in rj["objections"] for q in o["quotes"])
    assert len(rj["interview_targets"]) >= 1
    assert rj["cost"]["by_role"]["worker"]["calls"] > rj["cost"]["by_role"]["planner"]["calls"]


def test_the_mock_ranks_the_cheap_self_serve_arm_above_the_expensive_one(tmp_path):
    res, _ = _run(tmp_path)
    rj = json.loads((res.out_dir / "report.json").read_text())
    assert rj["arms"][0]["arm"] == "self-serve"


def test_roles_are_separated(tmp_path):
    _, calls = _run(tmp_path)
    roles = [c.role for c in calls]
    assert roles.count("planner") == 1
    assert all(c.model == g.PINNED[c.role] for c in calls)
    for c in calls:
        if c.role == "worker":
            assert "Return JSON" in c.prompt and "persona" not in c.system.lower().split("you are")[0]


def test_workers_never_see_other_personas_or_the_founder(tmp_path):
    _, calls = _run(tmp_path, founder_names=["Saumya", "Umang"])
    workers = [c for c in calls if c.role == "worker"]
    assert workers
    pids = {json.loads(c.system.split("PROFILE_JSON:", 1)[1].split("\n", 1)[0])["id"] for c in workers}
    for c in workers:
        me = json.loads(c.system.split("PROFILE_JSON:", 1)[1].split("\n", 1)[0])["id"]
        text = c.system + c.prompt
        assert "Saumya" not in text and "Umang" not in text
        assert not any(p in text for p in pids - {me})


def test_founder_name_in_the_brief_is_redacted_from_worker_prompts(tmp_path):
    brief = tmp_path / "idea.md"
    brief.write_text(IDEA.read_text().replace("Fixture idea for tests", "Saumya's fixture idea for tests")
                     .replace("Cancel any time.", "Cancel any time. Built by Saumya."))
    calls = []
    gw = g.Gateway(backend=lambda r: calls.append(r) or sim.MockSim()(r), budget=g.Budget(usd=5))
    run_mod.run(run_mod.RunConfig(idea_path=brief, grounding_path=POP, out_dir=tmp_path / "o", seed=1,
                                  per_segment=3, controls=False, founder_names=["Saumya"]), gw)
    assert not any("Saumya" in c.prompt + c.system for c in calls if c.role == "worker")


def test_same_seed_and_recorded_replies_give_a_byte_identical_report(tmp_path):
    rec = tmp_path / "rec.jsonl"
    r1, _ = _run(tmp_path / "a", backend=g.RecordedBackend(rec, fallback=sim.MockSim()))
    r2, _ = _run(tmp_path / "b", backend=g.RecordedBackend(rec))  # replay only: a miss would raise
    for f in ("report.json", "report.md"):
        assert (r1.out_dir / f).read_bytes() == (r2.out_dir / f).read_bytes()


def test_different_seed_changes_the_sample(tmp_path):
    r1, _ = _run(tmp_path / "a", seed=1)
    r2, _ = _run(tmp_path / "b", seed=2)
    p1 = (r1.out_dir / "personas.jsonl").read_text()
    p2 = (r2.out_dir / "personas.jsonl").read_text()
    assert p1 != p2


def test_full_mocked_run_makes_no_network_or_subprocess_egress(tmp_path):
    with egress.guard(allow_hosts={"api.anthropic.com"}, allow_exec={"claude"}) as log:
        _run(tmp_path)
    assert log.blocked == []


def test_budget_stop_aborts_the_run_cleanly(tmp_path):
    gw = g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=0.0005))
    with pytest.raises(g.BudgetExceeded):
        run_mod.run(run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / "o", seed=1,
                                      per_segment=6, controls=False), gw)
