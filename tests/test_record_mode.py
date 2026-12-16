"""Record mode never changes the experiment: a `record:` run makes the calls a live run makes, and a replay of it
gives the same report.

The first real model check (2026-12-15) failed order_wording because the control's identical re-run sent the same
request as the base ask, so the recording answered it with the base reply: the re-run flip rate was 0 by
construction. Two more gaps came out of it: the report named the backend "record" live and "recorded" on replay, so
the judge's prompt changed and the replay stopped at the judge; and a run with another seed on the same recording got
the first seed's planner reply. Only the Claude call is mocked here (MockSim with sampling noise stands in for a
sampled model)."""
import json
from collections import Counter
from pathlib import Path

import pytest

from ideasim import cli, gateway as g, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent
IDEA, POP, REFS = (ROOT / "fixtures/ideas/pocket-bookkeeper.md", ROOT / "fixtures/grounding/demo_population.csv",
                   ROOT / "fixtures/reference")
BASE = dict(role="worker", model="claude-haiku-5-5", prompt="p", system="s")


def test_seed_0_and_draw_0_keep_every_existing_key_and_any_other_sample_gets_its_own():
    # Pinned from the code before seed and draw existed: recordings and prompt_sha values made then stay valid.
    pinned = "26b6bc258198b5867bc90878eb8165b50356069fa07b059dcb2795aa2b8f6755"
    assert g.Request(**BASE, effort="medium").key() == pinned
    assert g.Request(**BASE, effort="medium", seed=0, draw=0).key() == g.Request(**BASE, effort="medium").key()
    assert g.Request(**BASE).key() == "8dec2f36e63f65be55ec8bd749a79959711ad72aa2ea42f31eca8d7533477b84"
    keys = {g.Request(**BASE, effort="medium", seed=s, draw=d).key() for s in (0, 1, 2) for d in (0, 1, 2)}
    assert len(keys) == 9


def test_seed_and_draw_never_reach_the_model():
    cli_backend = g.ClaudeCLIBackend()
    assert cli_backend.argv(g.Request(**BASE, effort="medium", seed=7, draw=2)) == \
        cli_backend.argv(g.Request(**BASE, effort="medium"))
    lb, bodies = g.LocalBackend("http://127.0.0.1:9/v1", "m"), []
    lb._request = lambda method, path, body=None: bodies.append(body) or {
        "choices": [{"message": {"content": "x"}}], "usage": {"prompt_tokens": 1, "completion_tokens": 1}}
    lb(g.Request(**dict(BASE, model="m")))
    lb(g.Request(**dict(BASE, model="m"), seed=7, draw=5))
    assert bodies[0] == bodies[1]


class Counting:
    """The stand-in model behind a recording: counts the calls that reach it."""

    def __init__(self, noise=0.6):
        self.inner, self.calls = sim.MockSim(sampling_noise=noise), []

    def __call__(self, req):
        self.calls.append(req)
        return self.inner(req)


def _run(out: Path, backend, seed=11, judge=False, label="mock", gateway=g.Gateway):
    calls = []
    gw = gateway(backend=lambda r: calls.append(r) or backend(r), budget=g.Budget(usd=50.0),
                 log_path=out / "cost.jsonl")
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=out, seed=seed, per_segment=5, controls=True,
                            judge=judge, references_dir=REFS, scorer="hashing", max_workers=4, backend_name=label)
    return run_mod.run(cfg, gw), calls


def _rows(out: Path) -> list[dict]:
    return [json.loads(x) for x in (out / "cost.jsonl").read_text().splitlines()]


@pytest.mark.parametrize("gateway", [g.Gateway, g.RoutedGateway])
def test_a_record_run_sends_every_call_to_the_model_including_the_identical_re_run(tmp_path, gateway):
    model = Counting()
    res, calls = _run(tmp_path / "o", g.RecordedBackend(tmp_path / "rec.jsonl", fallback=model), gateway=gateway)
    assert len(model.calls) == len(calls)  # no call of the run was answered from another call's reply
    rows = _rows(tmp_path / "o")
    assert len({r["prompt_sha"] for r in rows}) == len(rows) and not any(r.get("replayed") for r in rows)
    ow = res.report["controls"]["results"]["order_wording"]["offers"]
    fr = res.report["controls"]["results"]["framing_flip"]["offers"]
    n_personas = len((res.out_dir / "personas.jsonl").read_text().splitlines())
    # two identical re-runs per target and persona (framing's, then order's), each a new sample
    assert Counter(r.draw for r in model.calls if r.draw) == {1: len(ow) * n_personas, 2: len(ow) * n_personas}
    assert all(o["rerun_noise"] > 0 for o in [*ow.values(), *fr.values()])


def test_a_record_run_gives_the_same_controls_as_calling_the_model_directly(tmp_path):
    direct, _ = _run(tmp_path / "d", sim.MockSim(sampling_noise=0.6))
    rec, _ = _run(tmp_path / "r", g.RecordedBackend(tmp_path / "rec.jsonl", fallback=sim.MockSim(sampling_noise=0.6)))
    assert rec.report["controls"]["results"] == direct.report["controls"]["results"]


def test_a_replay_with_controls_and_judge_on_reproduces_the_recorded_run_under_the_cli_s_labels(tmp_path):
    live, calls = _run(tmp_path / "a", g.RecordedBackend(tmp_path / "rec.jsonl", fallback=Counting()), judge=True,
                       label=cli.backend_label("record:rec.jsonl", local=False))
    assert {"planner", "worker", "writer", "judge", "judge_b"} <= {r.role for r in calls}
    assert all(r.seed == 11 for r in calls)  # every call names its run's seed, not only those whose text shows it
    replay, _ = _run(tmp_path / "b", g.RecordedBackend(tmp_path / "rec.jsonl"), judge=True,  # a miss would raise
                     label=cli.backend_label("recorded:rec.jsonl", local=False))
    assert live.report["judge"]["status"] in ("pass", "flagged")
    for f in ("report.json", "report.md", "answers.jsonl"):
        assert (live.out_dir / f).read_bytes() == (replay.out_dir / f).read_bytes(), f
    assert all(r.get("replayed") for r in _rows(tmp_path / "b"))


def test_the_backend_label_is_the_same_for_recording_and_replaying_and_says_where_the_replies_came_from():
    rec, rep = cli.backend_label("record:x.jsonl", local=False), cli.backend_label("recorded:y.jsonl", local=False)
    assert rec == rep and "claude-cli" in rec and "record" in rec
    assert cli.backend_label("claude-cli", local=False) == "claude-cli"
    assert cli.backend_label("mock", local=True) == "mock+local"
    assert cli.backend_label("record:x.jsonl", local=True) == rec + "+local"


@pytest.mark.parametrize("gateway", [g.Gateway, g.RoutedGateway])
def test_a_run_with_another_seed_on_the_same_recording_is_an_independent_sample(tmp_path, gateway):
    rec = tmp_path / "rec.jsonl"
    _run(tmp_path / "s11", g.RecordedBackend(rec, fallback=Counting()), seed=11, gateway=gateway)
    model = Counting()
    _, calls = _run(tmp_path / "s12", g.RecordedBackend(rec, fallback=model), seed=12, gateway=gateway)
    assert len(model.calls) == len(calls)
    assert sum(r.role == "planner" for r in model.calls) == 1


def test_a_resumed_record_run_marks_each_replayed_call_and_calls_the_model_for_nothing_else(tmp_path):
    rec = tmp_path / "rec.jsonl"
    _run(tmp_path / "first", g.RecordedBackend(rec, fallback=Counting()))
    model = Counting()
    _, calls = _run(tmp_path / "again", g.RecordedBackend(rec, fallback=model))
    rows = _rows(tmp_path / "again")
    assert model.calls == [] and len(rows) == len(calls) and all(r["replayed"] is True for r in rows)
    assert sum(r.get("draw") == 1 for r in rows) > 0  # the re-run's draw is logged
    live = _rows(tmp_path / "first")
    assert not any("replayed" in r for r in live)


def _context(tmp_path, seen):
    gw = g.Gateway(backend=lambda r: seen.append(r) or sim.MockSim()(r), budget=g.Budget(usd=50.0))
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path, seed=3, per_segment=2,
                            controls=False, judge=False, references_dir=REFS, scorer="hashing", max_workers=2)
    ctx = run_mod.Context(cfg, gw)
    raw = gw.call("planner", run_mod.plan_mod.planner_prompt(ctx.idea, ctx.grounding, ""),
                  system=run_mod.plan_mod.PLANNER_SYSTEM)
    ctx.plan = run_mod.plan_mod.validate(run_mod.plan_mod.extract_json(raw), ctx.idea, ctx.grounding)
    ctx.personas = run_mod.plan_mod.sample_personas(ctx.plan, ctx.grounding, 2, 3)
    seen.clear()
    return ctx


def test_every_repeat_of_a_request_within_a_run_is_numbered_as_a_new_draw(tmp_path):
    """Whatever control repeats an earlier request of the run (the identical re-run, the degraded control's re-ask
    of the reference), the k-th repeat is draw k, so a recording can never stand in for a fresh sample."""
    seen = []
    ctx = _context(tmp_path, seen)
    offer = ctx.idea.arms[0].text
    for variant in ("base", "rerun", "again"):
        ctx.ask(variant, {"a": offer})
    n = len(ctx.personas)
    assert [r.draw for r in seen] == [0] * n + [1] * n + [2] * n
    assert all(r.seed == 3 for r in seen)
    seen.clear()
    ctx.ask("other wording", {"a": offer}, wording="alt")  # a different request starts at draw 0
    assert {r.draw for r in seen} == {0}


def test_two_offers_with_the_same_text_in_one_ask_are_numbered_in_offer_order(tmp_path):
    seen = []
    ctx = _context(tmp_path, seen)
    offer = ctx.idea.arms[0].text
    out = ctx.ask("twins", {"first": offer, "second": offer})
    draws = {}
    for r in seen:
        draws.setdefault((r.system, r.prompt), []).append(r.draw)
    assert all(sorted(v) == [0, 1] for v in draws.values()) and len(draws) == len(ctx.personas)
    assert {k for _, k in out} == {"first", "second"}
