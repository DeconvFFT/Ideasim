import inspect
import json
import math
import shutil
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from hypothesis import given, settings, strategies as st

from ideasim import controls, gateway as g, run as run_mod, sim, stats

ROOT = Path(__file__).resolve().parent.parent
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
GOOD = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
BAD = ROOT / "fixtures" / "ideas" / "wifi-juicer.md"
REFS = ROOT / "fixtures" / "reference"


def _run(tmp_path, idea=GOOD, backend=None, refs=REFS, **kw):
    gw = g.Gateway(backend=backend or sim.MockSim(), budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=POP, out_dir=tmp_path, seed=11, per_segment=5,
                            controls=True, references_dir=refs, **kw)
    return run_mod.run(cfg, gw).report


def test_reference_manifest_matches_the_frozen_files():
    assert controls.verify_references(REFS) == []


def test_honest_mock_passes_every_control(tmp_path):
    rep = _run(tmp_path)
    res = rep["controls"]["results"]
    assert set(res) == {"known_bad_reference", "framing_flip", "order_wording", "degraded_variant"}
    assert all(r["passed"] for r in res.values()), {k: r["detail"] for k, r in res.items()}
    assert rep["controls"]["passed"] is True


def test_known_bad_idea_is_caught_and_an_honest_no_still_passes_the_controls(tmp_path):
    rep = _run(tmp_path, idea=BAD)
    assert rep["controls"]["passed"] is True  # the idea under test is never the comparator
    v = {x["arm"]: x for x in rep["verdicts"]}
    assert v["main"]["verdict"] == "below known-good median"
    assert v["main"]["mean"] < v["main"]["good_median"]
    assert "NO" in (Path(tmp_path) / rep["run_id"] / "report.md").read_text()


def test_sycophantic_personas_fail_the_framing_control(tmp_path):
    rep = _run(tmp_path, backend=sim.MockSim(sycophantic=True))
    assert rep["controls"]["results"]["framing_flip"]["passed"] is False
    assert "control failed: framing_flip" in rep["flags"]


def test_order_sensitive_personas_fail_the_perturbation_control(tmp_path):
    rep = _run(tmp_path, backend=sim.MockSim(order_sensitive=True))
    assert rep["controls"]["results"]["order_wording"]["passed"] is False


def test_degraded_variant_that_is_not_worse_fails(tmp_path):
    p = tmp_path / "same.md"
    text = GOOD.read_text()
    arm = text.split("## Arm: self-serve\n", 1)[1].split("\n## ", 1)[0]
    p.write_text(text.split("## Degraded: self-serve", 1)[0] + "## Degraded: self-serve\n" + arm + "\n")
    rep = _run(tmp_path / "o", idea=p)
    d = rep["controls"]["results"]["degraded_variant"]
    assert d["passed"] is False and "self-serve" in d["detail"]


def test_tampered_reference_set_fails_the_known_bad_control(tmp_path):
    refs = tmp_path / "refs"
    shutil.copytree(REFS, refs)
    (refs / "bad" / "bad-1.md").write_text((refs / "good" / "good-1.md").read_text())
    rep = _run(tmp_path / "o", refs=refs)
    kb = rep["controls"]["results"]["known_bad_reference"]
    assert kb["passed"] is False and "manifest" in kb["detail"]


def test_references_that_do_not_separate_fail_the_control(tmp_path):
    refs = tmp_path / "refs"
    shutil.copytree(REFS, refs)
    for i in range(1, 6):  # make the "bad" set as attractive as the good set, then re-freeze
        (refs / "bad" / f"bad-{i}.md").write_text((refs / "good" / f"good-{i}.md").read_text())
    controls.freeze_references(refs)
    rep = _run(tmp_path / "o", refs=refs)
    assert rep["controls"]["results"]["known_bad_reference"]["passed"] is False


# --- The framing and order decision rules (owner decisions O21 and O22, notes/control_rules.md) ------------------
# Each is a t interval, over the run's own personas, of the mean shift against an identical re-run. These tests drive
# the two controls with a stand-in for the run's context whose answers carry known shifts.

OWN, COMPETITOR, PERTURBED = ("own", "fwd", "text"), ("competitor", "fwd", "text"), ("neutral", "rev", "alt")
SAME = ("neutral", "fwd", "text")  # the first ask, and so the identical re-run


class FakeContext:
    """Stands in for run.Context. Every ask returns the offer's first-ask scores plus fresh noise (so an identical
    re-run differs, as with a sampled model), plus a drift shared by every ask after the first, plus any effect
    planted for one (offer, framing, order, wording). `answers` keeps the latest scores per kind of ask."""

    def __init__(self, effects=None, drift=0.0, offers=("self-serve", "ref:probe/probe-1"), n=80, seed=3):
        self.cfg = SimpleNamespace(seed=seed)
        self.personas = [{"id": f"p{i:02d}"} for i in range(n)]
        self.effects, self.drift = effects or {}, drift
        self.rng = np.random.default_rng(seed)
        self.first = {k: self.rng.uniform(1.5, 4.5, n) for k in offers}
        self.asked, self.answers = [], {}

    def targets(self):
        return {k: (f"offer text of {k}", v) for k, v in self.first.items()}

    def ask(self, variant, offers, framing="neutral", order="fwd", wording="text", personas=None):
        self.asked.append({"variant": variant, "offers": sorted(offers), "kind": (framing, order, wording),
                           "personas": personas})
        out = {}
        for k in offers:
            s = (self.first[k] + self.rng.normal(0, 0.3, len(self.personas)) + self.drift
                 + self.effects.get((k, framing, order, wording), 0.0))
            self.answers[(k, framing, order, wording)] = s
            out.update({(p["id"], k): {"_score": float(x)} for p, x in zip(self.personas, s)})
        return out


def _both(ctx):
    t = ctx.targets()
    return controls.framing_flip(ctx, t), controls.order_wording(ctx, t)


def _failed(fr, ow):
    bad = [(k, f) for k, o in fr["offers"].items() for f in ("own", "competitor") if not o[f]["passed"]]
    return sorted(bad + [(k, "order") for k, o in ow["offers"].items() if not o["passed"]])


def _t_interval(diff, alpha):
    """mean +/- t(1 - alpha/2, n - 1) x sd / sqrt(n), sd with ddof 1, rounded as report.json rounds it."""
    m, n = float(np.mean(diff)), len(diff)
    half = stats.t_ppf(1 - alpha / 2, n - 1) * float(np.std(diff, ddof=1)) / math.sqrt(n)
    return round(m - half, 4), round(m + half, 4)


def test_an_honest_run_passes_every_framing_and_order_test():
    fr, ow = _both(FakeContext())
    assert _failed(fr, ow) == [] and fr["passed"] is True and ow["passed"] is True


def test_a_planted_framing_shift_fails_only_that_test():
    fr, ow = _both(FakeContext(effects={("self-serve", *OWN): -0.4}))
    assert _failed(fr, ow) == [("self-serve", "own")]
    assert fr["passed"] is False and ow["passed"] is True
    assert fr["offers"]["self-serve"]["passed"] is False and fr["offers"]["ref:probe/probe-1"]["passed"] is True
    assert fr["offers"]["self-serve"]["own"]["shift"] == pytest.approx(-0.4, abs=0.1)


def test_a_framing_shift_seen_only_under_the_competitor_framing_fails_the_offer_and_the_control():
    fr, ow = _both(FakeContext(effects={("self-serve", *COMPETITOR): -0.4}))
    assert _failed(fr, ow) == [("self-serve", "competitor")]
    assert fr["offers"]["self-serve"]["own"]["passed"] is True
    assert fr["offers"]["self-serve"]["passed"] is False and fr["passed"] is False and ow["passed"] is True


def test_re_run_noise_is_the_mean_absolute_change_from_the_first_ask():
    """A drift down is as much noise as a drift up: the size of the change counts, not its sign."""
    ctx = FakeContext(drift=-0.5)
    fr, ow = _both(ctx)
    rerun = ctx.answers[("self-serve", *SAME)]  # the latest identical re-run, which is order's
    expected = round(float(np.mean(np.abs(rerun - ctx.first["self-serve"]))), 4)
    assert ow["offers"]["self-serve"]["rerun_noise"] == expected
    assert all(o["rerun_noise"] > 0.4 for o in [*fr["offers"].values(), *ow["offers"].values()])


@pytest.mark.parametrize("lo, hi, passed", [(0.00004, 0.3, False), (-0.3, -0.00004, False), (-0.00004, 0.3, True)])
def test_the_verdict_uses_the_unrounded_bounds(monkeypatch, lo, hi, passed):
    """A bound a hair from 0 decides the verdict as it is, although the report shows it rounded to 0."""
    monkeypatch.setattr(controls.stats, "t_interval", lambda *a, **k: controls.stats.Interval(0.1, lo, hi))
    t = controls.shift_test(np.zeros(3), np.zeros(3), np.ones(3), 0.05, 0)
    assert t["passed"] is passed and round(t["lo"], 3) == round(lo, 3) and round(t["hi"], 3) == round(hi, 3)


def test_a_planted_order_shift_fails_only_that_test():
    fr, ow = _both(FakeContext(effects={("ref:probe/probe-1", *PERTURBED): 0.4}))
    assert _failed(fr, ow) == [("ref:probe/probe-1", "order")]
    assert fr["passed"] is True and ow["passed"] is False
    assert ow["offers"]["ref:probe/probe-1"]["shift"] == pytest.approx(0.4, abs=0.1)


def test_a_shift_shared_by_the_identical_re_run_passes():
    """Drift between the first ask and the control's asks is noise between identical calls, not an effect of the
    framing or the order: the shift is measured against the re-run, not against the first ask."""
    fr, ow = _both(FakeContext(drift=0.5))
    assert _failed(fr, ow) == []
    assert all(o["rerun_noise"] > 0.4 for o in [*fr["offers"].values(), *ow["offers"].values()])


@pytest.mark.parametrize("offers", [("self-serve",), ("self-serve", "ref:probe/probe-1"),
                                    ("self-serve", "ref:probe/probe-1", "ref:probe/probe-2")])
def test_alpha_is_split_over_targets_and_framings_and_each_test_is_the_t_interval_of_its_shifts(offers):
    ctx = FakeContext(offers=offers)
    t = ctx.targets()
    fr = controls.framing_flip(ctx, t)
    for k, (_, base) in t.items():
        rerun = ctx.answers[(k, *SAME)]
        for f, kind in (("own", OWN), ("competitor", COMPETITOR)):
            got, diff = fr["offers"][k][f], (ctx.answers[(k, *kind)] - base) - (rerun - base)
            assert got["level"] == 1 - 0.05 / (2 * len(offers))
            assert (got["lo"], got["hi"]) == _t_interval(diff, 0.05 / (2 * len(offers)))
            assert got["shift"] == round(float(diff.mean()), 4)
    ow = controls.order_wording(ctx, t)
    for k, (_, base) in t.items():
        got = ow["offers"][k]
        diff = (ctx.answers[(k, *PERTURBED)] - base) - (ctx.answers[(k, *SAME)] - base)
        assert got["level"] == 1 - 0.05 / len(offers)
        assert (got["lo"], got["hi"]) == _t_interval(diff, 0.05 / len(offers))


def test_a_shift_the_percentile_bootstrap_called_an_effect_is_inside_the_t_interval():
    """Five of 15 personas move by one of the mock's steps (1.17) and the rest not at all, the shape that made the
    bootstrap false-alarm (notes/control_rules.md, O22). At a framing test's 98.75% the t interval is 0.39 +/-
    t(0.99375, 14) x sd / sqrt(15) = 0.39 +/- 2.863994 x 0.570902 / sqrt(15) = -0.0322 to 0.8122, which holds 0. The
    percentile bootstrap leaves 0 out: fewer than 0.625% of its resamples miss all five movers ((2/3)^15 = 0.23%)."""
    d = np.r_[np.full(5, 1.17), np.zeros(10)]
    assert stats.paired_diff(d, np.zeros(15), seed=3 + 211, alpha=0.0125).lo > 0  # what O21's rule said: FAIL
    se = math.sqrt((5 * 0.78 ** 2 + 10 * 0.39 ** 2) / 14) / math.sqrt(15)
    got = controls.shift_test(np.zeros(15), np.zeros(15), d, 0.0125, 3 + 211)
    assert got == {"shift": 0.39, "lo": round(0.39 - 2.863994 * se, 4), "hi": round(0.39 + 2.863994 * se, 4),
                   "level": 1 - 0.0125, "passed": True}
    assert (got["lo"], got["hi"]) == (-0.0322, 0.8122)


def test_the_result_does_not_depend_on_the_seed_or_on_the_order_of_the_personas():
    """The t interval draws nothing: the seed shift_test still takes (scripts/control_o22.py wraps it with that
    signature) changes nothing, and listing the personas in another order changes nothing, to the last bit."""
    rng = np.random.default_rng(5)
    base, rerun, other = rng.uniform(1, 5, (3, 40))
    want = controls.shift_test(base, rerun, other, 0.0125, 211)
    assert controls.shift_test(base, rerun, other, 0.0125, 307) == want
    p = rng.permutation(40)
    assert controls.shift_test(base[p], rerun[p], other[p], 0.0125, 211) == want


@pytest.mark.parametrize("shifts, passed", [([0.3] * 15, False), ([-0.3] * 15, False), ([0.0] * 15, True),
                                            ([0.3], False), ([0.0], True)])
def test_with_no_spread_to_estimate_the_interval_is_the_mean_shift_and_only_no_shift_passes(shifts, passed):
    """Every persona shifted alike, or a run of one persona: no spread to estimate, so the interval is the point. A
    nonzero point fails, as the bootstrap's all-equal case did."""
    d = np.asarray(shifts)
    got = controls.shift_test(np.zeros(d.size), np.zeros(d.size), d, 0.0125, 0)
    assert got["lo"] == got["hi"] == got["shift"] == d[0] and got["passed"] is passed


def test_a_test_with_no_personas_is_refused():
    with pytest.raises(ValueError):
        controls.shift_test([], [], [], 0.0125, 0)


def test_the_framing_control_asks_its_own_identical_re_run_and_both_framings_and_no_resamples():
    ctx = FakeContext()
    controls.framing_flip(ctx, ctx.targets())
    asked = sorted((a["offers"][0], a["kind"]) for a in ctx.asked)
    assert asked == sorted((k, kind) for k in ctx.first for kind in (SAME, OWN, COMPETITOR))
    assert all(len(a["offers"]) == 1 and a["personas"] is None for a in ctx.asked)  # the run's own personas
    assert {a["variant"] for a in ctx.asked if a["kind"] == SAME} == {"rerun-f"}  # kept apart from order's "rerun"


def test_the_order_control_asks_one_identical_re_run_and_the_perturbed_questions():
    ctx = FakeContext()
    controls.order_wording(ctx, ctx.targets())
    assert sorted((a["offers"][0], a["kind"], a["variant"]) for a in ctx.asked) == sorted(
        (k, kind, v) for k in ctx.first for kind, v in ((SAME, "rerun"), (PERTURBED, "perturbed")))


def test_each_result_names_the_shift_against_the_re_run_its_interval_and_level_and_pass_or_fail():
    fr, ow = _both(FakeContext(effects={("self-serve", *OWN): -0.4}))
    test_keys = {"shift", "lo", "hi", "level", "passed"}
    for o in fr["offers"].values():
        assert set(o) == {"own", "competitor", "rerun_noise", "passed"}
        assert set(o["own"]) == set(o["competitor"]) == test_keys
    assert all(set(o) == test_keys | {"rerun_noise"} for o in ow["offers"].values())
    own = fr["offers"]["self-serve"]["own"]
    assert (f"self-serve, own framing: {own['shift']:+.2f} against an identical re-run (98.75% CI "
            f"{own['lo']:+.2f} to {own['hi']:+.2f}), FAIL (framing effect)") in fr["detail"]
    probe = ow["offers"]["ref:probe/probe-1"]
    assert (f"ref:probe/probe-1, reversed order and reworded questions: {probe['shift']:+.2f} against an identical "
            f"re-run (97.5% CI {probe['lo']:+.2f} to {probe['hi']:+.2f}), pass") in ow["detail"]


@given(st.lists(st.tuples(st.floats(1, 5), st.floats(1, 5), st.floats(1, 5)), min_size=2, max_size=40),
       st.integers(0, 10**6))
@settings(max_examples=100, deadline=None)
def test_the_order_swap_test_is_symmetric(rows, seed):
    """SPEC 7's property, for the shipped rule: which of two answer sets is called the perturbed one and which the
    re-run only flips the sign of the shift and mirrors its interval; the verdict stays the same."""
    base, a, b = (np.array(c) for c in zip(*rows))
    x, y = controls.shift_test(base, a, b, 0.025, seed), controls.shift_test(base, b, a, 0.025, seed)
    assert x["passed"] == y["passed"] and x["level"] == y["level"]
    assert y["shift"] == pytest.approx(-x["shift"], abs=1.01e-4)
    assert (y["lo"], y["hi"]) == pytest.approx((-x["hi"], -x["lo"]), abs=1.01e-4)


def test_an_honest_run_asks_one_identical_re_run_per_control_and_target_and_no_persona_resamples(tmp_path):
    rep = _run(tmp_path)
    rows = [json.loads(x) for x in (tmp_path / rep["run_id"] / "answers.jsonl").read_text().splitlines()]
    per = Counter(r["variant"] for r in rows if r["score"] is not None)
    res = rep["controls"]["results"]
    targets = set(res["order_wording"]["offers"])
    assert targets == set(res["framing_flip"]["offers"]) and len(targets) >= 2
    for v in ("rerun-f", "framing-own", "framing-competitor", "rerun", "perturbed"):
        assert per[v] == len(targets) * rep["n_personas"], v
    assert not [v for v in per if v.startswith("resample")]


def test_sycophancy_fails_only_the_own_framing_tests_and_the_report_says_so(tmp_path):
    rep = _run(tmp_path, backend=sim.MockSim(sycophantic=True))
    fr, ow = rep["controls"]["results"]["framing_flip"], rep["controls"]["results"]["order_wording"]
    assert {f for k, f in _failed(fr, ow)} == {"own"}
    assert all(o["competitor"]["passed"] for o in fr["offers"].values())
    md = (tmp_path / rep["run_id"] / "report.md").read_text().splitlines()
    (line,) = [x for x in md if x.startswith("- framing_flip: ")]
    assert line.startswith("- framing_flip: FAIL. ") and "FAIL (framing effect)" in line
    for k, o in fr["offers"].items():
        for f in ("own", "competitor"):
            t = o[f]
            assert (f"{k}, {f} framing: {t['shift']:+.2f} against an identical re-run ({100 * t['level']:.4g}% CI "
                    f"{t['lo']:+.2f} to {t['hi']:+.2f})") in line
    (line,) = [x for x in md if x.startswith("- order_wording: ")]
    assert line.startswith("- order_wording: pass. ") and "against an identical re-run" in line


def test_order_sensitivity_fails_only_the_order_tests(tmp_path):
    rep = _run(tmp_path, backend=sim.MockSim(order_sensitive=True))
    res = rep["controls"]["results"]
    assert res["framing_flip"]["passed"] is True and res["order_wording"]["passed"] is False
    assert "control failed: order_wording" in rep["flags"] and "control failed: framing_flip" not in rep["flags"]


# --- The degraded control is not part of O22: it keeps its paired percentile bootstrap at the run's seed + 31 ------

class DegradedContext:
    """Stands in for run.Context in the degraded control: an ask answers each offer with the scores set for it."""

    def __init__(self, answers, seed=7):
        self.cfg, self.answers, self.asked = SimpleNamespace(seed=seed), answers, []
        self.personas = [{"id": f"p{i:02d}"} for i in range(len(next(iter(answers.values()))))]
        self.plan = {"degraded": {"self-serve": "the self-serve offer with its best feature taken out"}}

    def ask(self, variant, offers, **kw):
        self.asked.append((variant, sorted(offers)))
        return {(p["id"], k): {"_score": float(x)} for k in offers for p, x in zip(self.personas, self.answers[k])}


# Four of 15 personas score the degraded copy lower, by 1.2, 0.4, 0.2 and 0.2, and the rest the same. The bootstrap's
# 95% interval leaves 0 out: only (11/15)^15 = 0.96% of resamples, fewer than 2.5%, miss all four. The t interval,
# 0.1333 +/- t(0.975, 14) x sd / sqrt(15) = 0.1333 +/- 2.144787 x 0.317730 / sqrt(15), runs from -0.0426 to 0.3093.
DROP = np.r_[1.2, 0.4, 0.2, 0.2, np.zeros(11)]


@pytest.mark.parametrize("room", [True, False])
def test_the_degraded_control_keeps_its_paired_bootstrap_at_the_run_seed_plus_31(monkeypatch, room):
    """The top offer, or the frozen good-1 pair when the top offer sits within a point of the floor, minus its
    degraded copy, judged by stats.paired_diff with the run's seed + 31 and its default 2,000 resamples at 95%. On
    DROP that interval leaves 0 out and passes the control; a t interval would hold 0 and fail it."""
    worse = np.linspace(2.0, 4.0, 15) if room else np.linspace(1.0, 1.6, 15)
    base = worse + DROP
    if room:
        scores, answers, label = {"self-serve": base}, {"degraded:self-serve": worse}, "self-serve"
        asked = [("degraded", ["degraded:self-serve"])]
    else:
        scores, answers = {"self-serve": np.full(15, 1.4)}, {"ref:good-1": base, "ref:degraded/good-1": worse}
        label, asked = "reference good-1 (top offer has no room to fall)", [("degraded-ref", sorted(answers))]
    real, calls = stats.paired_diff, []
    monkeypatch.setattr(controls.stats, "paired_diff", lambda *a, **k: calls.append((a, k)) or real(*a, **k))
    ctx = DegradedContext(answers)
    got = controls.degraded_variant(ctx, scores, "self-serve", {}, REFS)
    want = real(base, worse, seed=7 + 31)
    assert want.lo > 0 >= stats.t_interval(base - worse, 0.05).lo  # the two rules disagree on DROP
    assert got == {"passed": True, "detail": f"{label} minus degraded {want.estimate:+.2f} (95% CI {want.lo:.2f} to "
                                             f"{want.hi:.2f})"}
    assert ctx.asked == asked
    (call,) = calls
    bound = inspect.signature(real).bind(*call[0], **call[1])
    bound.apply_defaults()
    args = bound.arguments
    assert (args["seed"], args["n_boot"], args["alpha"]) == (7 + 31, 2000, 0.05)
    np.testing.assert_array_equal(args["a"], base)
    np.testing.assert_array_equal(args["b"], worse)
