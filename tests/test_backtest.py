"""Backtest harness (SPEC 5, M4, PLAN T4.1): frozen set, split, sealed ledger, leakage probe, predictors, metrics,
gate, and simulation-based calibration of the statistics. Model calls go through the gateway to MockSim or a
ScriptedBackend; files, SQLite-free ledgers and swarm runs are real.

Simulation-based calibration (SBC) bands: with W worlds, the Monte Carlo standard error of a coverage near 0.95 is
sqrt(0.95 * 0.05 / W); W = 400 gives 0.011, and the band [0.915, 0.985] is about +/-3.2 SE. For a rejection rate
near 0.10, W = 1000 gives SE 0.0095 and the band [0.07, 0.13] is about +/-3.2 SE. Seeds are fixed per test below.
"""
import json
import math
import re
import shutil
from pathlib import Path

import numpy as np
import pytest
from hypothesis import example, given, settings, strategies as st

from ideasim import backtest as bt, egress, gateway as g, sim, stats

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "fixtures" / "backtest" / "synthetic-v1"
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
RUST = POP.with_name("rust_developer_population.csv")
COVER = (0.915, 0.985)
FPR = (0.07, 0.13)


# ---------------------------------------------------------------- helpers

def _item(**kw) -> dict:
    d = {
        "id": "x-001", "title": "Thing", "brief": "A thing.\n\n## Arm: main\nA simple thing. Free trial.",
        "category": "c1", "outcome_definition": "Reached its goal", "outcome_date": "2026-03-01", "outcome": 1,
        "outcome_value": 120.5, "sources": [{"url": "https://www.kickstarter.com/projects/x", "note": "page"}],
        "licence": "facts only; no text copied", "provenance": "owner, 2026-12-08", "synthetic": False,
    }
    d.update(kw)
    return d


def _items(n_pos: int, n_neg: int, synthetic: bool = False, cats=("a", "b")) -> list:
    out = []
    for i in range(n_pos + n_neg):
        url = f"https://example.invalid/synthetic/s-{i:03d}" if synthetic else f"https://www.kickstarter.com/p/{i}"
        out.append(bt.parse_item(_item(id=f"s-{i:03d}", title=f"T{i}", outcome=int(i < n_pos),
                                       category=cats[i % len(cats)], synthetic=synthetic,
                                       sources=[{"url": url, "note": ""}])))
    return out


def _write_set(d: Path, items) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    (d / "items.jsonl").write_text(bt.dump_items(items))
    return d


def _copy_fixture(tmp: Path) -> Path:
    dst = tmp / "set"
    shutil.copytree(FIXTURE, dst)
    return dst


class Spy:
    """MockSim for every role it knows, scripted replies for the leakage probe (MockSim has no probe role) and
    optionally for the single-call baseline. Records every request."""

    def __init__(self, knows: dict | None = None, baseline=None):
        self.inner = sim.MockSim()
        self.knows = knows or {}
        self.baseline = baseline
        self.calls: list[g.Request] = []

    def __call__(self, req: g.Request) -> g.Reply:
        self.calls.append(req)
        if req.role == bt.PROBE_ROLE:
            title = re.search(r"<title>(.*?)</title>", req.prompt, re.S).group(1)
            ans = self.knows.get((title, req.model), self.knows.get(title))
            if ans is None:
                ans = {"knows": False, "outcome": "unknown", "evidence": ""}
            return g.Reply(ans if isinstance(ans, str) else json.dumps(ans), 60, 20)
        if req.role == "baseline" and self.baseline is not None:
            return g.Reply(json.dumps({"probability": self.baseline(req)}), 60, 10)
        return self.inner(req)


def _cfg(set_dir: Path, out: Path, **kw) -> bt.BacktestConfig:
    base = dict(set_dir=set_dir, out_dir=out, split="validation", grounding_path=POP, seed=3, per_segment=2,
                controls=False, n_boot=500, selfcheck_worlds=0, now="2026-12-08T12:00:00+00:00",
                scorer="hashing")  # the lexical scorer: fast, and no model load in mock runs
    base.update(kw)
    return bt.BacktestConfig(**base)


# ---------------------------------------------------------------- schema, freeze, split

def test_fixture_set_is_frozen_synthetic_and_regenerates_byte_for_byte():
    fs = bt.load_frozen(FIXTURE)
    assert fs.synthetic and all(i.synthetic for i in fs.items)
    assert all(i.title.startswith("[SYNTHETIC]") for i in fs.items)
    params = json.loads((FIXTURE / "GENERATOR.json").read_text())
    regen = bt.dump_items(bt.make_synthetic_set(**params))
    assert regen == (FIXTURE / "items.jsonl").read_text()
    assert bt.split_ids(fs.items, fs.split["seed"], tuple(fs.split["fractions"])) == {
        k: fs.split[k] for k in bt.SPLITS}
    ys = [i.outcome for i in fs.items]
    assert 0.3 <= np.mean(ys) <= 0.7  # both classes well represented


@pytest.mark.parametrize("change,needle", [
    ({"outcome": 2}, "outcome"),
    ({"outcome": True}, "outcome"),
    ({"outcome_date": "2026-13-01"}, "outcome_date"),
    ({"sources": []}, "sources"),
    ({"sources": [{"url": "ftp://x.org/a", "note": ""}]}, "url"),
    ({"sources": [{"url": "https://example.invalid/a", "note": ""}]}, "reserved"),  # real item, placeholder source
    ({"synthetic": True}, "reserved"),  # synthetic item with a real-looking source
    ({"id": "bad id/../x"}, "id"),
    ({"outcome_value": float("nan")}, "outcome_value"),
    ({"outcome_value": "12"}, "outcome_value"),
    ({"brief": "x\n## Arm: a\none\n## Arm: a\ntwo"}, "brief"),
    ({"licence": ""}, "licence"),
    ({"outcom": 1}, "unknown field"),
])
def test_item_schema_rejects_bad_items(change, needle):
    with pytest.raises(bt.SchemaError, match=needle):
        bt.parse_item(_item(**change))


def test_item_schema_requires_every_field():
    for k in ("id", "title", "brief", "category", "outcome_definition", "outcome_date", "outcome", "sources",
              "licence", "provenance", "synthetic"):
        d = _item()
        del d[k]
        with pytest.raises(bt.SchemaError, match=k):
            bt.parse_item(d)
    d = _item()
    del d["outcome_value"]  # the continuous outcome is optional
    assert bt.parse_item(d).outcome_value is None


def test_freeze_refuses_duplicates_mixed_sets_and_refreezing(tmp_path):
    items = _items(4, 4)
    with pytest.raises(bt.SchemaError, match="duplicate"):
        bt.freeze(_write_set(tmp_path / "dup", items + items[:1]), seed=1)
    mixed = _items(4, 4) + [bt.parse_item(_item(id="syn-1", synthetic=True, sources=[
        {"url": "https://example.invalid/s", "note": ""}]))]
    with pytest.raises(bt.SchemaError, match="mix"):
        bt.freeze(_write_set(tmp_path / "mixed", mixed), seed=1)
    d = _write_set(tmp_path / "ok", items)
    bt.freeze(d, seed=1)
    with pytest.raises(bt.FrozenSetError, match="already frozen"):
        bt.freeze(d, seed=2)


@pytest.mark.parametrize("tamper", ["items_byte", "split_edit", "split_missing", "manifest_missing",
                                    "split_hand_edit_rehashed"])
def test_any_change_to_a_frozen_set_refuses_to_run(tmp_path, tamper):
    d = _write_set(tmp_path / "s", _items(6, 6))
    bt.freeze(d, seed=5)
    bt.load_frozen(d)  # clean set loads
    if tamper == "items_byte":
        p = d / "items.jsonl"
        p.write_text(p.read_text().replace("T1", "T7", 1))
    elif tamper == "split_edit":
        p = d / "split.json"
        p.write_text(p.read_text().replace('"seed": 5', '"seed": 6'))
    elif tamper == "split_missing":
        (d / "split.json").unlink()
    elif tamper == "manifest_missing":
        (d / "MANIFEST.sha256").unlink()
    else:  # move one test item into dev and re-hash the manifest by hand: the recomputed split catches it
        sp = json.loads((d / "split.json").read_text())
        sp["dev"].append(sp["test"].pop())
        (d / "split.json").write_text(json.dumps(sp, indent=2, sort_keys=True) + "\n")
        bt._write_manifest(d)
    with pytest.raises(bt.FrozenSetError):
        bt.load_frozen(d)


def test_a_hand_edited_split_is_refused_even_with_its_manifest_and_genesis_line_rewritten_to_match(tmp_path):
    """The split recompute is the only check left when split.json is edited, the manifest re-hashed and the ledger's
    genesis line rewritten to the new fingerprint: possible while the ledger holds no scoring, because the hash chain
    has no secret. (The round-one mutant that removes the recompute survived every other test once the genesis check
    arrived, because that check also catches the re-hashed manifest alone.)"""
    d = _write_set(tmp_path / "s", _items(6, 6))
    bt.freeze(d, seed=5)
    sp = json.loads((d / "split.json").read_text())
    sp["dev"].append(sp["test"].pop())  # move one sealed item into dev
    (d / "split.json").write_text(json.dumps(sp, indent=2, sort_keys=True) + "\n")
    fingerprint = bt._write_manifest(d)
    (d / bt.LEDGER_NAME).unlink()
    bt.Ledger(d / bt.LEDGER_NAME).start(fingerprint, sp["seed"], sp["test"])  # a genesis line that matches the edit
    assert bt.Ledger(d / bt.LEDGER_NAME).genesis()["fingerprint"] == fingerprint
    with pytest.raises(bt.FrozenSetError, match="recomputed"):
        bt.load_frozen(d)


@given(st.integers(3, 40), st.integers(3, 40), st.integers(0, 10**9))
@settings(max_examples=60, deadline=None)
def test_property_split_is_a_stratified_partition(n_pos, n_neg, seed):
    items = _items(n_pos, n_neg)
    fr = bt.DEFAULT_FRACTIONS
    sp = bt.split_ids(items, seed, fr)
    ids = [i.id for i in items]
    allocated = sp["dev"] + sp["validation"] + sp["test"]
    assert sorted(allocated) == sorted(ids)  # complete and disjoint
    y = {i.id: i.outcome for i in items}
    for cls, n_c in ((1, n_pos), (0, n_neg)):
        for name, f in zip(bt.SPLITS, fr):
            k = sum(y[i] == cls for i in sp[name])
            assert k >= 1  # every split sees both classes
            if min(fr) * n_c >= 1:
                assert abs(k - f * n_c) < 1


def test_split_is_deterministic_order_free_and_seed_dependent():
    items = _items(15, 15)
    a = bt.split_ids(items, 11)
    assert bt.split_ids(list(reversed(items)), 11) == a
    assert bt.split_ids(items, 12) != a
    with pytest.raises(bt.SchemaError, match="at least 3"):
        bt.split_ids(_items(2, 10), 1)


# ---------------------------------------------------------------- sealed ledger

def test_sealed_split_scores_once_then_refuses_unless_forced_with_a_reason(tmp_path):
    led = bt.Ledger(tmp_path / "ledger.jsonl")
    e = led.open_sealed("fp1", ["a", "b"], now="t1")
    assert e["attempt"] == 1 and not e["forced"]
    led.close_sealed(1, "sha-metrics", now="t2")
    with pytest.raises(bt.SealedTestUsed, match="already"):
        led.open_sealed("fp1", ["a", "b"], now="t3")
    with pytest.raises(bt.SealedTestUsed, match="reason"):
        led.open_sealed("fp1", ["a", "b"], now="t3", force_reason="  ")
    f = led.open_sealed("fp1", ["a", "b"], now="t4", force_reason="first attempt crashed on a budget stop")
    assert f["forced"] and f["attempt"] == 2
    kinds = [(x["kind"], x.get("reason")) for x in led.entries()]
    assert kinds[-1] == ("opened", "first attempt crashed on a budget stop")


def test_refreezing_with_a_new_fingerprint_does_not_reopen_sealed_items(tmp_path):
    led = bt.Ledger(tmp_path / "ledger.jsonl")
    led.open_sealed("fp1", ["a", "b"], now="t1")
    with pytest.raises(bt.SealedTestUsed):
        led.open_sealed("fp2", ["b", "c"], now="t2")
    led.open_sealed("fp3", ["c", "d"], now="t3")  # disjoint items are a different sealed set


def test_ledger_tampering_is_detected(tmp_path):
    p = tmp_path / "ledger.jsonl"
    led = bt.Ledger(p)
    led.open_sealed("fp1", ["a"], now="t1")
    led.close_sealed(1, "m", now="t2")
    lines = p.read_text().splitlines()
    p.write_text(lines[1] + "\n")  # drop the first entry
    with pytest.raises(bt.LedgerError):
        bt.Ledger(p).entries()


# ---------------------------------------------------------------- leakage probe

def test_leakage_probe_drops_items_a_pinned_model_names_correctly_and_records_why(tmp_path):
    items = _items(3, 3)
    by = {i.title: i for i in items}
    spy = Spy(knows={
        "T0": {"knows": True, "outcome": "yes", "evidence": "I remember it funded"},  # correct -> drop
        "T1": {"knows": True, "outcome": "no", "evidence": "I think it failed"},       # wrong -> keep
        "T3": "not json at all",                                                       # unparseable -> keep
        ("T4", "claude-haiku-5-5"): {"knows": True, "outcome": "no", "evidence": "x"},  # only haiku knows -> drop
    })
    rows = bt.leakage_probe(items, spy, models=("claude-opus-5-5", "claude-haiku-5-5"), log_dir=tmp_path)
    got = {r["id"]: r for r in rows}
    assert got[by["T0"].id]["dropped"] and "claude-opus-5-5" in got[by["T0"].id]["reason"]
    assert got[by["T4"].id]["dropped"] and "claude-haiku-5-5" in got[by["T4"].id]["reason"]
    assert not got[by["T1"].id]["dropped"] and "wrong" in got[by["T1"].id]["reason"]
    assert not got[by["T3"].id]["dropped"] and "unparseable" in got[by["T3"].id]["reason"]
    assert not got[by["T2"].id]["dropped"]
    probes = [c for c in spy.calls if c.role == bt.PROBE_ROLE]
    assert {c.model for c in probes} == {"claude-opus-5-5", "claude-haiku-5-5"}
    assert len(probes) == 2 * len(items)
    for it in items:  # the probe never sees the label or the continuous outcome
        flipped = bt.parse_item({**it.to_dict(), "outcome": 1 - it.outcome, "outcome_value": 3.25})
        assert bt.probe_prompt(flipped) == bt.probe_prompt(it)
        assert sum(c.prompt == bt.probe_prompt(it) for c in probes) == 2
    log = (tmp_path / "leakage_probe.cost.jsonl").read_text()
    assert "leak_probe" in log and "I remember" not in log  # cost log has counts, not text


# The probe runs unattended over every item before a set is frozen, the last point at which a broken item can be
# fixed or dropped. The probe model reads each item's title, brief and outcome question, so it can see an ambiguous
# question or a title and brief about different ventures; "problems" is its way to say so (harness-audit F7, item 7).

PLAIN = {"knows": False, "outcome": "unknown", "evidence": "I do not remember this venture"}
SECRET = "sk-ant-api03-" + "Q" * 40  # matches gateway.SECRET_RE


def _reply(**extra) -> str:
    return json.dumps({**PLAIN, **extra})


def test_the_probe_prompt_ends_with_one_sentence_that_invites_a_problems_list():
    it = _items(1, 0)[0]
    flat = " ".join(bt.probe_prompt(it).split())
    sentence = ('If the item itself looks broken (the outcome question is ambiguous, or the title and brief describe '
                'different ventures), add "problems": ["one sentence"].')
    assert flat.endswith('"evidence": "one sentence on what you remember"} ' + sentence)
    assert bt.PROBE_TEMPLATE.count("problems") == 1


@pytest.mark.parametrize("extra", [{}, {"problems": []}, {"problems": None}, {"problems": ""}, {"problems": " \n\t"},
                                   {"problems": ["", "  ", "\n"]}, {"problems": {}}, {"problems": False}])
def test_a_probe_reply_without_problems_parses_to_exactly_the_old_shape(extra):
    assert bt.parse_probe(_reply(**extra)) == PLAIN


def test_a_probe_model_can_report_a_broken_item_and_the_answer_keeps_it():
    probs = ["The outcome question does not say which funding goal counts.",
             "The title names a desk lamp but the brief describes a bike lock."]
    assert bt.parse_probe(_reply(problems=probs)) == {**PLAIN, "problems": probs}


@pytest.mark.parametrize("given,want", [
    ("The question is ambiguous.", ["The question is ambiguous."]),           # a bare string is one problem
    ({"question": "ambiguous"}, ['{"question": "ambiguous"}']),               # another shape: its JSON, one line
    (["first\nsecond", "", 7], ["first second", "7"]),                        # blanks dropped, non-strings kept
    (["", " ", "\n", "the fourth entry is real"], ["the fourth entry is real"]),  # blanks never use up the cap of 3
    (["the brief\x1b[2J is\u202e broken"], ["the brief\ufffd[2J is\ufffd broken"]),  # no terminal control survives
    ([None, {"note": 4}], ['{"note": 4}']),                    # a null item is skipped; a non-string one is its JSON
    (["\x1b", "\x07\x1b", "\u202e", "the real one"], ["the real one"]),  # nothing visible: not a problem, not capped
])
def test_a_probe_problem_in_another_shape_is_kept_not_dropped(given, want):
    assert bt.parse_probe(_reply(problems=given))["problems"] == want


def test_probe_problems_are_redacted_one_line_each_and_capped_at_three_of_300_characters():
    probs = [f"Brief and title\r\ndisagree; the key {SECRET} was pasted in\tthe brief.",
             "y" * 290 + SECRET,  # the secret starts at character 290: it has to be redacted before the cut
             "z" * 1000, "a fourth problem", "a fifth problem"]
    got = bt.parse_probe(_reply(problems=probs))["problems"]
    assert got == ["Brief and title disagree; the key [REDACTED] was pasted in the brief.",
                   "y" * 290 + "[REDACTED]", "z" * 300]
    assert "sk-ant" not in json.dumps(got)


def test_problems_never_change_knows_outcome_or_the_leak_decision(tmp_path):
    items = _items(2, 2)  # T0 and T1 reached the outcome, T2 and T3 did not
    plain = {"T0": {"knows": True, "outcome": "yes", "evidence": "I remember it funded"},  # correct -> drop
             "T1": {"knows": True, "outcome": "no", "evidence": "I think it failed"},      # wrong -> keep
             "T2": {"knows": True, "outcome": "unknown", "evidence": ""},                  # no outcome -> keep
             "T3": PLAIN}
    noted = {t: {**a, "problems": ["The title and brief describe different ventures."]} for t, a in plain.items()}
    models = ("claude-opus-5-5", "claude-haiku-5-5")
    before = bt.leakage_probe(items, Spy(knows=plain), models=models, log_dir=tmp_path / "a")
    after = bt.leakage_probe(items, Spy(knows=noted), models=models, log_dir=tmp_path / "b")
    assert [r["dropped"] for r in before] == [True, False, False, False]
    for b, a in zip(before, after):
        assert {k: v for k, v in a.items() if k != "answers"} == {k: v for k, v in b.items() if k != "answers"}
        for m in models:
            assert a["answers"][m] == {**b["answers"][m], "problems": noted[items[0].title]["problems"]}
    assert bt.probe_problems(before) == []
    assert bt.probe_problems(after)[:2] == [
        f"{items[0].id} (claude-haiku-5-5): The title and brief describe different ventures.",
        f"{items[0].id} (claude-opus-5-5): The title and brief describe different ventures."]
    assert len(bt.probe_problems(after)) == 8
    s_before, s_after = bt._probe_summary(before), bt._probe_summary(after)
    assert s_before.pop("items_with_problems") == [] and s_after.pop("items_with_problems") == [i.id for i in items]
    assert s_after == s_before  # claims, accuracy, drops and unparseable counts are the same


def test_probe_problems_lists_every_problem_of_every_answer_by_item_then_model():
    rows = [{"id": "s-001", "answers": {"m-b": {**PLAIN, "problems": ["first", "second"]}, "m-a": None}},
            {"id": "s-002", "answers": {"m-b": PLAIN, "m-a": {**PLAIN, "problems": ["third"]}}}]
    assert bt.probe_problems(rows) == ["s-001 (m-b): first", "s-001 (m-b): second", "s-002 (m-a): third"]
    rows[0]["answers"]["m-a"] = {**PLAIN, "problems": ["zeroth"]}  # two models on one item, given out of order
    assert bt.probe_problems(rows)[:3] == ["s-001 (m-a): zeroth", "s-001 (m-b): first", "s-001 (m-b): second"]


def test_probe_evidence_is_one_line_that_cannot_drive_the_owner_s_terminal():
    # A hit's evidence is printed in the `backtest probe` summary (as the drop reason) and kept in leakage.jsonl.
    got = bt.parse_probe(_reply(knows=True, outcome="yes", evidence="it funded\x1b]52;c;aGk=\x07\nFAKE: line\u202e"))
    assert got["evidence"] == "it funded\ufffd]52;c;aGk=\ufffd FAKE: line\ufffd"
    assert bt.parse_probe(_reply(evidence=None))["evidence"] == ""  # the drop reason then says "no evidence given"
    assert bt.parse_probe(_reply(evidence={"source": "news", "year": 2019}))["evidence"] == \
        '{"source": "news", "year": 2019}'  # another shape: its JSON, as problems are kept


class ReportingMock(sim.MockSim):
    """The plain `--backend mock` MockSim, except that every probe model reports a problem with the item titled T2."""

    def _leak_probe(self, req):
        ans = json.loads(super()._leak_probe(req))
        if "<title>T2</title>" in req.prompt:
            ans["problems"] = ["The title names one venture\nand the brief another."]
        return json.dumps(ans)


def test_a_problem_a_probe_model_reports_reaches_the_file_the_probe_command_writes(tmp_path, capsys, monkeypatch):
    from ideasim import cli
    items = _items(3, 3)
    sd = _write_set(tmp_path / "candidates", items)
    monkeypatch.setattr(sim, "MockSim", ReportingMock)  # what `--backend mock` builds
    rc = cli.main(["backtest", "probe", str(sd), "--backend", "mock", "--out", str(tmp_path / "out")])
    out = capsys.readouterr().out
    assert rc == 0
    details = Path(next(x for x in out.splitlines() if x.startswith("details:")).split("details:", 1)[1].strip())
    rows = {r["id"]: r for r in map(json.loads, details.read_text().splitlines())}
    broken = next(i.id for i in items if i.title == "T2")
    want = ["The title names one venture and the brief another."]
    assert {m: a.get("problems") for m, a in rows[broken]["answers"].items()} == {
        m: want for m in bt.default_probe_models()}
    assert not any("problems" in a for r in rows.values() if r["id"] != broken for a in r["answers"].values())
    assert not any(r["dropped"] for r in rows.values())
    assert bt.probe_problems(list(rows.values())) == [f"{broken} ({m}): {want[0]}" for m in bt.default_probe_models()]


def test_the_probe_command_prints_each_problem_a_probe_model_reports(tmp_path, capsys, monkeypatch):
    from ideasim import cli
    items = _items(3, 3)
    sd = _write_set(tmp_path / "candidates", items)
    rc = cli.main(["backtest", "probe", str(sd), "--backend", "mock", "--out", str(tmp_path / "plain")])
    assert rc == 0 and "problem" not in capsys.readouterr().out  # the plain mock reports none
    monkeypatch.setattr(sim, "MockSim", ReportingMock)  # what `--backend mock` builds
    rc = cli.main(["backtest", "probe", str(sd), "--backend", "mock", "--out", str(tmp_path / "out")])
    out = capsys.readouterr().out
    assert rc == 0
    broken = next(i.id for i in items if i.title == "T2")
    models = bt.default_probe_models()
    lines = [f"  {broken} ({m}): The title names one venture and the brief another." for m in models]
    assert f"probe models reported {len(models)} problems with the items:\n" + "\n".join(lines) + "\n" in out
    assert out.index("problems with the items") < out.index("details:")


class OneReportMock(sim.MockSim):
    """Only the first probe model reports a problem with T2. Every model names T0's real outcome, with escape
    sequences in its evidence."""

    def _leak_probe(self, req):
        if "<title>T0</title>" in req.prompt:
            return json.dumps({"knows": True, "outcome": "yes", "evidence": "it funded\x1b[2J\x1b]52;c;aGk=\x07\nFAKE"})
        ans = json.loads(super()._leak_probe(req))
        if "<title>T2</title>" in req.prompt and req.model == bt.default_probe_models()[0]:
            ans["problems"] = ["The question names no deadline."]
        return json.dumps(ans)


def test_the_probe_command_prints_one_problem_in_the_singular_and_no_control_character(tmp_path, capsys, monkeypatch):
    from ideasim import cli
    items = _items(3, 3)
    sd = _write_set(tmp_path / "candidates", items)
    monkeypatch.setattr(sim, "MockSim", OneReportMock)
    rc = cli.main(["backtest", "probe", str(sd), "--backend", "mock", "--out", str(tmp_path / "out")])
    out = capsys.readouterr().out
    assert rc == 0
    broken = next(i.id for i in items if i.title == "T2")
    assert (f"probe models reported 1 problem with the items:\n  {broken} ({bt.default_probe_models()[0]}): "
            "The question names no deadline.\n") in out
    assert "it funded\ufffd[2J\ufffd]52;c;aGk=\ufffd FAKE" in out  # T0 is dropped, and its reason is printed
    assert not any(c in out for c in "\x1b\x07\r") and not any(x.startswith("FAKE") for x in out.splitlines())


# ---------------------------------------------------------------- predictors

def test_base_rate_is_learned_on_dev_only_and_smoothed():
    dev = _items(3, 3, cats=("a", "a", "b"))
    br = bt.BaseRate.fit(dev)
    ya = [i.outcome for i in dev if i.category == "a"]
    g_rate = (sum(i.outcome for i in dev) + 1) / (len(dev) + 2)
    assert br.predict_category("a") == pytest.approx((sum(ya) + 2 * g_rate) / (len(ya) + 2))
    assert br.predict_category("never-seen") == pytest.approx(g_rate)
    assert 0 < br.predict_category("b") < 1


def test_random_predictor_is_seeded_per_item_and_order_free():
    ids = [f"i{k}" for k in range(50)]
    a = bt.random_probs(ids, seed=4)
    assert a == bt.random_probs(list(reversed(ids)), seed=4)
    assert a != bt.random_probs(ids, seed=5)
    assert all(0 <= v < 1 for v in a.values()) and len(set(a.values())) == 50


def test_platt_recovers_a_known_logistic_map():
    rng = np.random.default_rng(9)
    s = rng.normal(3.0, 0.8, 20000)
    y = (rng.random(s.size) < 1 / (1 + np.exp(-(1.5 * s - 4.0)))).astype(int)
    pl = bt.platt_fit(s, y)
    slope, icept = pl.slope_intercept()
    assert slope == pytest.approx(1.5, abs=0.1) and icept == pytest.approx(-4.0, abs=0.3)
    p = pl.apply(np.array([1.0, 3.0, 5.0]))
    assert np.all(np.diff(p) > 0) and np.all((p > 0) & (p < 1))


def test_platt_stays_finite_under_perfect_separation_and_constant_scores():
    pl = bt.platt_fit([1.0, 1.1, 1.2, 4.0, 4.1, 4.2], [0, 0, 0, 1, 1, 1])
    p = pl.apply(np.array([1.0, 4.2]))
    assert np.all(np.isfinite(p)) and 0 < p[0] < 0.5 < p[1] < 1
    flat = bt.platt_fit([2.0] * 6, [0, 1, 0, 1, 1, 0]).apply(np.array([2.0, 9.0]))
    assert np.allclose(flat, 0.5, atol=0.01)


def test_all_opus_pins_every_role_to_the_planner_model_through_the_gateway_override():
    pins = bt.all_opus_pins()
    gw = g.Gateway(backend=sim.MockSim(), pins=pins)
    assert {gw.model_for(r) for r in g.PINNED} == {g.PINNED["planner"]}
    assert g.Gateway(backend=sim.MockSim()).model_for("worker") != g.PINNED["planner"]  # PINNED untouched


@pytest.mark.parametrize("text,want", [('{"probability": 0.3}', 0.3), ("```json\n{\"probability\": 0.7}\n```", 0.7),
                                       ('{"probability": 70}', None), ('{"probability": 1}', 1.0),
                                       ('{"probability": "high"}', None), ("nope", None),
                                       ('{"probability": NaN}', None)])
def test_single_call_reply_parsing(text, want):
    assert bt.parse_probability(text) == want


# ---------------------------------------------------------------- statistics: unit

def test_point_metrics_match_ideasim_stats_and_handle_ties():
    rng = np.random.default_rng(1)
    s = np.round(rng.normal(size=30), 1)  # ties on purpose
    y = rng.integers(0, 2, 30)
    v = rng.normal(size=30)
    assert bt.auroc_ci(s, y, seed=0, n_boot=200).value == pytest.approx(stats.auroc(s, y))
    assert bt.spearman_ci(s, v, seed=0, n_boot=200).value == pytest.approx(stats.spearman(s, v))
    p = 1 / (1 + np.exp(-s))
    assert bt.brier_ci(p, y, seed=0, n_boot=200).value == pytest.approx(stats.brier(p, y))


@given(st.lists(st.integers(0, 5), min_size=4, max_size=30), st.integers(0, 1000))
@settings(max_examples=80, deadline=None)
def test_property_vectorised_ranks_match_stats_spearman(xs, seed):
    rng = np.random.default_rng(seed)
    x = np.array(xs, float)
    y = rng.integers(0, 4, x.size).astype(float)
    assert bt._spearman_rows(x[None, :], y[None, :])[0] == pytest.approx(stats.spearman(x, y), abs=1e-12)


def test_oracle_gets_auroc_one_and_the_boundary_is_flagged():
    y = np.array([1] * 8 + [0] * 8)
    iv = bt.auroc_ci(y.astype(float), y, seed=0)
    assert (iv.value, iv.lo, iv.hi) == (1.0, 1.0, 1.0) and iv.boundary
    assert bt.auroc_ci(1.0 - y, y, seed=0).value == 0.0
    m = bt.score_predictors({"hybrid": y.astype(float), "single_call": np.full(16, 0.5)}, y, None, seed=1,
                            n_boot=500)
    assert m["predictors"]["hybrid"]["auroc"]["value"] == 1.0
    assert m["predictors"]["hybrid"]["brier"]["value"] == 0.0
    assert m["predictors"]["single_call"]["auroc"]["value"] == 0.5
    assert m["comparisons"]["single_call"]["auroc"]["p"] < 0.1 and m["comparisons"]["single_call"]["beats"]


def test_identical_predictors_never_beat_each_other():
    rng = np.random.default_rng(2)
    y = np.array([1] * 10 + [0] * 10)
    p = rng.random(20)
    d = bt.paired_auroc(p, p.copy(), y, seed=0)
    assert d.estimate == 0.0 and d.p == 1.0


@pytest.mark.parametrize("outcome", ["binary", "continuous"])
def test_paired_spearman_resamples_both_predictors_with_one_index(outcome):
    # Paired: each bootstrap resample takes the same items for a and b. Two predictors with the same ranking then
    # have the same correlation in every resample, so the interval of the difference is exactly [0, 0]. Separate
    # resamples for a and b would give an interval about 0.8 wide here.
    rng = np.random.default_rng(11)
    n = 24
    v = (np.arange(n) < n // 2).astype(float) if outcome == "binary" else rng.normal(size=n)
    a = rng.normal(size=n) + v
    d = bt.paired_spearman(a, 3 * np.exp(a) + 1, v, seed=4)  # other numbers, same ranking
    assert (d.estimate, d.lo, d.hi, d.p) == (0.0, 0.0, 0.0, 1.0)
    b = a.copy()
    o = np.argsort(a)
    b[o[5]], b[o[6]] = b[o[6]], b[o[5]]  # two neighbours swap ranks: a small difference in every resample
    d = bt.paired_spearman(a, b, v, seed=4)
    assert d.lo <= d.estimate <= d.hi and d.hi - d.lo < 0.25, d


def test_wilson_interval_known_values():
    lo, hi = bt.wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)
    assert bt.wilson(0, 0) == (0.0, 1.0)


def test_accept_rule_uses_paired_bootstrap_p_below_point_one():
    rng = np.random.default_rng(5)
    y = np.array([1] * 20 + [0] * 20)
    best = rng.normal(size=40) + 0.3 * y
    better = best + 1.5 * y + rng.normal(0, 0.3, 40)
    ok, d = bt.accept(better, best, y, seed=0)
    assert ok and d.p < 0.1
    ok2, d2 = bt.accept(best, best, y, seed=0)
    assert not ok2 and d2.p >= 0.1


# ---------------------------------------------------------------- statistics: simulation-based calibration

def test_sbc_truths_are_analytic():
    assert bt.true_auroc(0.0) == 0.5
    assert bt.true_auroc(math.sqrt(2) * 1.959963984540054) == pytest.approx(0.975, abs=1e-9)
    assert bt.true_spearman(0.0) == 0.0 and bt.true_spearman(1.0) == pytest.approx(1.0)
    # Brier truth by quadrature agrees with brute-force Monte Carlo
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 400_000)
    s = rng.normal(size=y.size) + 1.0 * y
    p = 1 / (1 + np.exp(-(1.0 * s - 0.5)))
    assert bt.true_brier(1.0, 1.0, -0.5) == pytest.approx(float(((p - y) ** 2).mean()), abs=2e-3)


@pytest.mark.parametrize("n_pos,n_neg,delta,seed", [(10, 10, 0.0, 101), (10, 10, 1.0, 102), (20, 20, 1.0, 103),
                                                    (20, 20, 2.0, 104), (8, 16, 1.0, 105)])
def test_sbc_auroc_95_ci_covers_the_truth_about_95_percent(n_pos, n_neg, delta, seed):
    c = bt.auroc_coverage(n_pos, n_neg, delta, worlds=400, seed=seed, n_boot=1000)
    assert COVER[0] <= c <= COVER[1], c


@pytest.mark.parametrize("n,rho,seed", [(15, 0.0, 201), (20, 0.5, 202), (40, 0.8, 203)])
def test_sbc_spearman_95_ci_covers_the_truth_about_95_percent(n, rho, seed):
    c = bt.spearman_coverage(n, rho, worlds=400, seed=seed, n_boot=1000)
    assert COVER[0] <= c <= COVER[1], c


@pytest.mark.parametrize("n,delta,seed", [(20, 1.0, 301), (20, 2.0, 302), (40, 3.0, 303)])
def test_sbc_brier_95_ci_covers_the_truth_about_95_percent(n, delta, seed):
    c = bt.brier_coverage(n, delta, worlds=400, seed=seed, n_boot=1000)
    assert COVER[0] <= c <= COVER[1], c


def test_sbc_random_predictions_give_auroc_cis_that_contain_one_half():
    c = bt.random_auroc_coverage(12, 12, worlds=400, seed=401, n_boot=1000)
    assert COVER[0] <= c <= COVER[1], c


@pytest.mark.parametrize("n_pos,n_neg,seed", [(10, 10, 501), (20, 20, 502)])
def test_sbc_paired_test_false_positive_rate_is_about_ten_percent(n_pos, n_neg, seed):
    r = bt.paired_rejection_rate(n_pos, n_neg, effect=0.0, worlds=1000, seed=seed, n_boot=1000)
    assert FPR[0] <= r <= FPR[1], r


def test_sbc_paired_test_has_power_against_a_real_difference():
    r = bt.paired_rejection_rate(20, 20, effect=1.5, worlds=300, seed=601, n_boot=1000)
    assert r >= 0.8, r  # true AUROC 0.69 vs 0.89


def test_sbc_checker_can_fail_on_a_miscalibrated_interval():
    c = bt.auroc_coverage(20, 20, 1.0, worlds=300, seed=701, n_boot=1000, alpha=0.5)  # 50% intervals
    assert c < COVER[0], c


def test_selfcheck_reports_coverage_fpr_and_power_at_a_given_size():
    sc = bt.selfcheck(10, 10, worlds=100, seed=7, n_boot=500)
    assert set(sc) >= {"n_pos", "n_neg", "worlds", "seed", "auroc_coverage", "paired_fpr", "power"}
    assert 0 <= sc["paired_fpr"] <= 1 and 0 <= sc["power"]["rate"] <= 1
    assert sc["power"]["auroc_from"] < sc["power"]["auroc_to"]


# ---------------------------------------------------------------- gate

def _comp(p_single, p_base):
    def c(p):
        return {"auroc": {"diff": 0.1, "ci": [-0.1, 0.3], "p": p}, "beats": p < 0.1}
    return {"single_call": c(p_single), "base_rate": c(p_base)}


def test_gate_opens_only_when_every_condition_holds():
    ok = dict(split="test", synthetic=False, rescored=False, comparisons=_comp(0.02, 0.05),
              failures={"hybrid": 0, "single_call": 0, "base_rate": 0})
    gt = bt.gate(**ok)
    assert gt["open"] and "OPEN" in gt["words"]
    for change, word in [({"split": "validation"}, "sealed test"), ({"synthetic": True}, "synthetic"),
                         ({"rescored": True}, "re-scored"), ({"comparisons": _comp(0.2, 0.05)}, "single call"),
                         ({"comparisons": _comp(0.02, 0.5)}, "base rate"),
                         ({"failures": {"hybrid": 1, "single_call": 0, "base_rate": 0}}, "failed")]:
        gt = bt.gate(**{**ok, **change})
        assert not gt["open"] and "CLOSED" in gt["words"] and word in gt["words"], (change, gt["words"])


# ---------------------------------------------------------------- end to end on the synthetic fixture

@pytest.fixture(scope="module")
def val_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("val")
    sd = _copy_fixture(tmp)
    fs = bt.load_frozen(sd)
    known = fs.by_id[fs.split["validation"][0]]
    spy = Spy(knows={known.title: {"knows": True, "outcome": "yes" if known.outcome else "no",
                                   "evidence": "remembered"}})
    with egress.guard(allow_hosts={"api.anthropic.com"}, allow_exec={"claude"}) as log:
        m = bt.evaluate(_cfg(sd, tmp / "out", controls=True, selfcheck_worlds=60), spy)
    return {"m": m, "spy": spy, "out": tmp / "out", "fs": fs, "known": known, "egress": log}


def test_e2e_writes_metrics_for_all_five_predictors_with_cis(val_run):
    m, out = val_run["m"], val_run["out"]
    assert json.loads((out / "metrics.json").read_text()) == m
    assert set(m["predictors"]) == set(bt.PREDICTORS)
    for name, blk in m["predictors"].items():
        for metric in ("auroc", "brier", "spearman"):
            v = blk[metric]
            assert v["ci"][0] <= v["value"] <= v["ci"][1], (name, metric, v)
    assert set(m["comparisons"]) == set(bt.PREDICTORS) - {"hybrid"}
    md = (out / "metrics.md").read_text()
    for name in bt.PREDICTORS:
        assert f"| {name} |" in md
    assert m["spearman_target"] == "outcome_value"
    assert val_run["egress"].blocked == []


def test_e2e_swarms_use_the_right_models_and_cost_is_by_role(val_run):
    m, spy = val_run["m"], val_run["spy"]
    cost = m["cost"]
    assert set(cost["all_opus"]["by_role"]) >= {"planner", "worker", "writer"}
    assert {r["model"] for r in cost["all_opus"]["by_role"].values()} == {g.PINNED["planner"]}
    assert cost["hybrid"]["by_role"]["worker"]["model"] == g.PINNED["worker"]
    assert cost["hybrid"]["usd_per_run"] * 3 < cost["all_opus"]["usd_per_run"]
    assert cost["single_call"]["by_role"]["baseline"]["calls_per_run"] == 1
    assert cost["hybrid"]["tokens_per_run"] > 0 and cost["hybrid"]["runs"] > 0
    assert m["cost_target"]["ratio"] == pytest.approx(cost["hybrid"]["usd_per_run"] / cost["all_opus"]["usd_per_run"],
                                                      rel=1e-3)
    models_by_role = {}
    for c in spy.calls:
        models_by_role.setdefault(c.role, set()).add(c.model)
    assert models_by_role["baseline"] == {g.PINNED["baseline"]}
    assert models_by_role["worker"] == {g.PINNED["worker"], g.PINNED["planner"]}  # hybrid haiku, all-Opus opus


def test_e2e_leakage_drop_is_recorded_and_the_item_is_not_scored(val_run):
    m, out, known = val_run["m"], val_run["out"], val_run["known"]
    rows = [json.loads(l) for l in (out / "leakage.jsonl").read_text().splitlines()]
    hit = [r for r in rows if r["id"] == known.id]
    assert hit and hit[0]["dropped"] and "named the outcome correctly" in hit[0]["reason"]
    preds = [json.loads(l) for l in (out / "predictions.jsonl").read_text().splitlines()]
    assert known.id not in {p["id"] for p in preds}
    assert m["items"]["dropped_leakage"] == [known.id]
    assert known.id in (out / "metrics.md").read_text()


def test_e2e_metrics_show_the_cache_classes_by_role_and_which_items_a_probe_model_reported(val_run):
    m, out = val_run["m"], val_run["out"]
    assert m["leakage"]["items_with_problems"] == []  # the Spy's probe answers carry no problems
    md = (out / "metrics.md").read_text()
    assert "| Calls/run | Tokens/run | of which cache read | of which cache write | $/run |" in md
    assert "reported a problem" not in md
    hybrid = json.loads(json.dumps(m["cost"]["hybrid"]))
    hybrid["by_role"]["worker"].update(cache_read_tokens_per_run=60, cache_write_tokens_per_run=20)
    ids = sorted(m["items"]["dropped_leakage"] + [val_run["fs"].split["dev"][0]])
    md = bt.render_md({**m, "cost": {**m["cost"], "hybrid": hybrid},
                       "leakage": {**m["leakage"], "items_with_problems": ids}})
    row = next(x for x in md.splitlines() if x.startswith("| hybrid | worker |"))
    assert row.split(" | ")[5:7] == ["60", "20"], row
    assert f"A probe model reported a problem with {', '.join(ids)}" in md


def test_e2e_calibration_and_base_rate_are_fitted_on_dev_only(val_run):
    m, out, fs = val_run["m"], val_run["out"], val_run["fs"]
    preds = [json.loads(l) for l in (out / "predictions.jsonl").read_text().splitlines()]
    for name in ("hybrid", "all_opus"):
        dev = [p for p in preds if p["predictor"] == name and p["split"] == "dev" and p["ok"]]
        assert dev and all(p["id"] in fs.split["dev"] for p in dev)
        pl = bt.platt_fit([p["score"] for p in dev], [p["outcome"] for p in dev])
        assert m["calibration"][name]["a"] == pytest.approx(pl.a, abs=1e-6)
        assert m["calibration"][name]["b"] == pytest.approx(pl.b, abs=1e-6)
    dev_items = [fs.by_id[i] for i in fs.split["dev"]]
    br = bt.BaseRate.fit(dev_items)
    for p in preds:
        if p["predictor"] == "base_rate":
            assert p["probability"] == pytest.approx(br.predict(fs.by_id[p["id"]]), abs=1e-6)


def test_e2e_control_pass_rate_and_gate_words(val_run):
    m, out = val_run["m"], val_run["out"]
    cp = m["control_pass_rate"]["hybrid"]
    assert cp["n"] > 0 and cp["ci"][0] <= cp["rate"] <= cp["ci"][1]
    assert m["m6_gate"] is False
    words = m["gate"]["words"]
    assert "CLOSED" in words and "synthetic" in words and "sealed test" in words
    md = (out / "metrics.md").read_text()
    assert "M6 gate: CLOSED" in md and "SYNTHETIC" in md
    assert m["selfcheck"]["n_pos"] + m["selfcheck"]["n_neg"] == m["items"]["scored"]


def test_e2e_oracle_and_anti_oracle_baselines_prove_labels_line_up(tmp_path):
    sd = _copy_fixture(tmp_path)
    fs = bt.load_frozen(sd)
    by_brief = {i.brief.strip(): i.outcome for i in fs.items}

    def oracle(req):
        return float(by_brief[re.search(r"<brief>\n(.*?)\n</brief>", req.prompt, re.S).group(1).strip()])

    m = bt.evaluate(_cfg(sd, tmp_path / "o", predictors=("single_call", "base_rate", "random")), Spy(baseline=oracle))
    assert m["predictors"]["single_call"]["auroc"]["value"] == 1.0
    assert m["predictors"]["single_call"]["brier"]["value"] == 0.0
    m2 = bt.evaluate(_cfg(sd, tmp_path / "a", predictors=("single_call", "random")),
                     Spy(baseline=lambda r: 1.0 - oracle(r)))
    assert m2["predictors"]["single_call"]["auroc"]["value"] == 0.0


def test_e2e_is_deterministic(tmp_path):
    sd = _copy_fixture(tmp_path)
    a = bt.evaluate(_cfg(sd, tmp_path / "a"), Spy())
    b = bt.evaluate(_cfg(sd, tmp_path / "b"), Spy())
    assert a == b
    for f in ("metrics.json", "metrics.md", "predictions.jsonl", "leakage.jsonl"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes()


def test_e2e_sealed_test_is_scored_once_and_a_forced_rescore_is_logged_and_cannot_open_the_gate(tmp_path):
    sd = _copy_fixture(tmp_path)
    first = bt.evaluate(_cfg(sd, tmp_path / "t1", split="test"), Spy())
    assert first["sealed"]["attempt"] == 1 and not first["sealed"]["forced"]
    led = bt.Ledger(sd / bt.LEDGER_NAME).entries()
    assert [e["kind"] for e in led] == ["opened", "scored"]
    spy = Spy()
    with pytest.raises(bt.SealedTestUsed):
        bt.evaluate(_cfg(sd, tmp_path / "t2", split="test"), spy)
    assert spy.calls == []  # refused before any model call, probe included
    forced = bt.evaluate(_cfg(sd, tmp_path / "t3", split="test", force_reason="testing the forced path"), Spy())
    assert forced["sealed"]["forced"] and forced["sealed"]["reason"] == "testing the forced path"
    assert forced["m6_gate"] is False and "re-scored" in forced["gate"]["words"]
    assert "RE-SCORED" in (tmp_path / "t3" / "metrics.md").read_text()


def test_e2e_tampered_set_refuses_before_any_model_call(tmp_path):
    sd = _copy_fixture(tmp_path)
    p = sd / "items.jsonl"
    p.write_text(p.read_text().replace('"outcome": 1', '"outcome": 0', 1))
    spy = Spy()
    with pytest.raises(bt.FrozenSetError):
        bt.evaluate(_cfg(sd, tmp_path / "o"), spy)
    assert spy.calls == []


def test_e2e_too_small_a_split_refuses_before_the_sealed_ledger_opens(tmp_path):
    d = _write_set(tmp_path / "s", _items(3, 3, synthetic=True))
    bt.freeze(d, seed=1)  # 1 item per class per split: 2 items in the test split
    with pytest.raises(bt.BacktestError, match="too few"):
        bt.evaluate(_cfg(d, tmp_path / "o", split="test"), Spy())
    assert bt.Ledger(d / bt.LEDGER_NAME).entries() == []  # the one sealed scoring is not burned


def test_e2e_total_budget_stops_the_backtest(tmp_path):
    sd = _copy_fixture(tmp_path)
    with pytest.raises(g.BudgetExceeded):
        bt.evaluate(_cfg(sd, tmp_path / "o", budget_usd_total=0.01), Spy())


# ================================================================ review fixes (B1-B3)
# A gate that opens falsely, or that burns its once-only sealed test on a crash, is worse than no gate. The tests below
# pin the fixes for the two review files: sealed-test bookkeeping across failures, the gate's false-open bound in tied
# null worlds, the run's own self-check, the shared budget cap, and the remaining schema and coverage findings.

WILSON95 = 1.959963984540054


def _upper95(k: int, n: int) -> float:
    return bt.wilson(k, n, WILSON95)[1]


# ---------------------------------------------------------------- schema

@pytest.mark.parametrize("date", ["2026-W01-1", "20260101", "2026-001", "2026-1-01", "٢٠٢٦-01-01"])
def test_outcome_date_must_be_a_plain_yyyy_mm_dd(date):
    with pytest.raises(bt.SchemaError, match="outcome_date"):
        bt.parse_item(_item(outcome_date=date))


# ---------------------------------------------------------------- ledger: aborts, unfinished attempts, genesis

def test_ledger_an_aborted_attempt_is_not_a_scoring_but_a_finished_one_is(tmp_path):
    led = bt.Ledger(tmp_path / "ledger.jsonl")
    e = led.open_sealed("fp1", ["a", "b"], now="t1")
    led.abort_sealed(e["attempt"], "BudgetExceeded", now="t2")
    led.check(["a", "b"])  # no refusal: nothing was scored
    f = led.open_sealed("fp1", ["a", "b"], now="t3")
    assert f["attempt"] == 2 and not f["forced"]
    led.close_sealed(2, "sha", now="t4")
    with pytest.raises(bt.SealedTestUsed, match="already"):
        led.check(["a", "b"])
    with pytest.raises(bt.LedgerError, match="already closed"):
        led.abort_sealed(2, "late", now="t5")  # a finished scoring can never be turned into an abort
    with pytest.raises(bt.LedgerError, match="never opened"):
        led.close_sealed(9, "sha", now="t5")
    assert [x["kind"] for x in led.entries()] == ["opened", "aborted", "opened", "scored"]


def test_ledger_an_attempt_that_never_finished_counts_as_a_scoring(tmp_path):
    led = bt.Ledger(tmp_path / "ledger.jsonl")
    led.open_sealed("fp1", ["a"], now="t1")  # killed while scoring: output may exist
    with pytest.raises(bt.SealedTestUsed, match="never finished"):
        led.check(["a"])


def test_freeze_starts_the_ledger_and_a_set_without_it_refuses_to_run(tmp_path):
    d = _write_set(tmp_path / "s", _items(6, 6))
    fp = bt.freeze(d, seed=5)
    led = bt.Ledger(d / bt.LEDGER_NAME)
    gen = led.genesis()
    assert gen["fingerprint"] == fp and gen["test_ids"] == json.loads((d / "split.json").read_text())["test"]
    assert led.entries() == [] and bt.load_frozen(d).fingerprint == fp
    good = (d / bt.LEDGER_NAME).read_text()

    (d / bt.LEDGER_NAME).unlink()  # deleting the ledger, with its scorings, is detected
    with pytest.raises(bt.FrozenSetError, match="missing"):
        bt.load_frozen(d)
    (d / bt.LEDGER_NAME).write_text("")  # so is replacing it with a fresh one
    with pytest.raises(bt.FrozenSetError, match="genesis"):
        bt.load_frozen(d)
    other = _write_set(tmp_path / "o", _items(6, 6))
    bt.freeze(other, seed=6)
    shutil.copy(other / bt.LEDGER_NAME, d / bt.LEDGER_NAME)  # or with another set's ledger
    with pytest.raises(bt.FrozenSetError, match="genesis"):
        bt.load_frozen(d)
    (d / bt.LEDGER_NAME).write_text(good)
    led.open_sealed(fp, ["zz"], now="t")
    lines = (d / bt.LEDGER_NAME).read_text().splitlines()
    (d / bt.LEDGER_NAME).write_text(lines[1] + "\n")  # dropping the genesis line breaks the chain
    with pytest.raises(bt.LedgerError):
        bt.load_frozen(d)
    (d / bt.MANIFEST_NAME).unlink()
    with pytest.raises(bt.FrozenSetError, match="ledger"):
        bt.freeze(d, seed=7)  # never re-freeze over an existing ledger, even with the manifest removed


def test_ledger_tail_truncation_is_not_detected_and_the_head_hash_is_the_record(tmp_path):
    """Documents a limit the reviews raised: cutting lines off the end passes every local check. What remains is the
    head hash each report records, so a backup or an earlier report shows the cut."""
    d = _write_set(tmp_path / "s", _items(6, 6))
    fp = bt.freeze(d, seed=5)
    led = bt.Ledger(d / bt.LEDGER_NAME)
    genesis_only = (d / bt.LEDGER_NAME).read_text()
    e = led.open_sealed(fp, ["s-000"], now="t1")
    led.close_sealed(e["attempt"], "sha", now="t2")
    head_after_scoring = led.head()
    assert bt.Ledger.line_sha(e) != head_after_scoring  # the head moves with every line
    with pytest.raises(bt.SealedTestUsed):
        led.check(["s-000"])
    (d / bt.LEDGER_NAME).write_text(genesis_only)  # truncate back to the genesis line
    bt.load_frozen(d)
    led.check(["s-000"])  # not detected: the limit, stated in the module docstring and the note
    assert led.head() != head_after_scoring  # but the recorded head no longer matches


def test_ledger_status_and_scoring_of_read_a_sets_ledger_without_its_line_kinds(tmp_path):
    """The public reading of the ledger (the CLI's `split` and `gate --set` use it): which attempts count as scorings,
    which finished and with which metrics file, which aborted, and the head."""
    d = _write_set(tmp_path / "s", _items(6, 6))
    fp = bt.freeze(d, seed=5)
    ids = bt.load_frozen(d).split["test"]
    led = bt.Ledger(d / bt.LEDGER_NAME)
    assert led.status() == {"scorings": [], "aborted": [], "head": led.head()} and led.head()
    e = led.open_sealed(fp, ids, now="t1")
    led.abort_sealed(e["attempt"], "BudgetExceeded", now="t2")  # failed before any output: not a scoring
    assert led.status() == {"scorings": [], "aborted": [1], "head": led.head()}
    led.open_sealed(fp, ids, now="t3")  # killed while scoring: it counts, unfinished, with no metrics file
    assert led.status()["scorings"] == [{"attempt": 2, "time": "t3", "forced": False, "reason": None,
                                         "finished": False, "metrics_sha256": None}]
    with pytest.raises(bt.SealedTestUsed, match="never finished"):
        led.check(ids)
    assert led.scoring_of("anything") is None
    f = led.open_sealed(fp, ids, now="t4", force_reason="  re-score after a kill while writing  ")
    led.close_sealed(f["attempt"], "sha-3", now="t5")
    st = led.status()
    assert st == {"scorings": [{"attempt": 2, "time": "t3", "forced": False, "reason": None, "finished": False,
                                "metrics_sha256": None},
                               {"attempt": 3, "time": "t4", "forced": True,
                                "reason": "re-score after a kill while writing", "finished": True,
                                "metrics_sha256": "sha-3"}],
                  "aborted": [1], "head": led.head()}
    assert led.scoring_of("sha-3") == st["scorings"][1]
    assert led.scoring_of("sha-2") is None and led.scoring_of(None) is None
    led.open_sealed(fp, ["not-a-sealed-id"], now="t6")  # another sealed set's attempt does not count for this one
    assert led.status()["scorings"] == st["scorings"] and led.status()["head"] == led.head() != st["head"]
    assert [s["attempt"] for s in led.status(["not-a-sealed-id"])["scorings"]] == [4]


_LEDGER_OPS = st.lists(st.tuples(st.sampled_from(["open", "force", "close", "abort"]),
                                 st.sampled_from([("a",), ("b",), ("a", "b"), ("c",)])), max_size=12)


@settings(max_examples=150, deadline=None)
@given(ops=_LEDGER_OPS, ask=st.sampled_from([("a",), ("b",), ("c",), ("a", "c")]))
# aborts that land out of attempt order (a mutation run found it: status listed them as [2, 1])
@example(ops=[("open", ("a",)), ("force", ("a",)), ("abort", ("a",)), ("abort", ("a",))], ask=("a",))
def test_property_ledger_status_counts_exactly_what_the_refusal_counts(tmp_path_factory, ops, ask):
    """Against a model of the ledger: an attempt counts when it touched the asked ids and was not aborted; it finished
    when it was scored. status() lists exactly those, check() refuses exactly when there is one, and scoring_of()
    finds each finished one by its metrics hash."""
    led = bt.Ledger(tmp_path_factory.mktemp("led") / "ledger.jsonl")
    model: dict[int, dict] = {}  # attempt -> ids, state, forced
    for k, (op, ids) in enumerate(ops):
        if op in ("open", "force"):
            try:
                e = led.open_sealed("fp", ids, now=f"t{k}",
                                    force_reason="a forced re-score, logged" if op == "force" else None)
            except bt.SealedTestUsed:
                continue
            model[e["attempt"]] = {"ids": set(ids), "state": "open", "forced": e["forced"], "time": f"t{k}"}
        else:
            open_ = [a for a, v in model.items() if v["state"] == "open"]
            if not open_:
                continue
            a = open_[-1]
            if op == "close":
                led.close_sealed(a, f"sha-{a}", now=f"t{k}")
                model[a]["state"] = "scored"
            else:
                led.abort_sealed(a, "Err", now=f"t{k}")
                model[a]["state"] = "aborted"
    want = [{"attempt": a, "time": v["time"], "forced": v["forced"],
             "reason": "a forced re-score, logged" if v["forced"] else None, "finished": v["state"] == "scored",
             "metrics_sha256": f"sha-{a}" if v["state"] == "scored" else None}
            for a, v in sorted(model.items()) if v["ids"] & set(ask) and v["state"] != "aborted"]
    got = led.status(ask)
    assert got["scorings"] == want
    assert got["aborted"] == [a for a, v in sorted(model.items()) if v["ids"] & set(ask) and v["state"] == "aborted"]
    assert got["head"] == led.head()
    refused = False
    try:
        led.check(ask)
    except bt.SealedTestUsed:
        refused = True
    assert refused == bool(want)
    for a, v in model.items():
        assert (led.scoring_of(f"sha-{a}", ask) or {}).get("attempt") == (
            a if v["state"] == "scored" and v["ids"] & set(ask) else None)


def test_a_ledger_path_other_than_the_sets_own_is_refused_before_any_model_call(tmp_path):
    sd = _copy_fixture(tmp_path)
    spy = Spy()
    with pytest.raises(bt.BacktestError, match="ledger"):
        bt.evaluate(_cfg(sd, tmp_path / "o", split="test", ledger_path=tmp_path / "fresh.jsonl"), spy)
    assert spy.calls == []
    bt.evaluate(_cfg(sd, tmp_path / "ok", split="dev", ledger_path=sd / bt.LEDGER_NAME,
                     predictors=("base_rate", "random")), Spy())  # the set's own path is fine


# ---------------------------------------------------------------- a small real set the hybrid separates

GOOD = "simple to set up, free trial, saves hours every week, cheaper than the usual option, set and forget"
BAD = "expensive, requires a 12-month contract, complicated setup, subscription required, you enter everything by hand"


def _real_items(n_per_class: int = 10) -> list:
    """Not synthetic: real-looking sources and no [SYNTHETIC] marker, so the gate can open. MockSim's workers read the
    offer's cue words, so the hybrid separates the classes; the scripted single call answers 0.5 and every item has
    one category, so both gate baselines carry no signal."""
    out = []
    for i in range(2 * n_per_class):
        y = int(i < n_per_class)
        brief = (f"---\ntitle: Venture {i}\ncategory: home\n---\nA home product.\n\n## Arm: main\n"
                 f"A tool: {GOOD if y else BAD}.\n")
        out.append(bt.parse_item(_item(id=f"r-{i:03d}", title=f"Venture {i}", brief=brief, category="home", outcome=y,
                                       outcome_value=None,
                                       sources=[{"url": f"https://www.kickstarter.com/projects/r{i}",
                                                 "note": "page"}])))
    return out


@pytest.fixture(scope="module")
def real_frozen(tmp_path_factory):
    d = _write_set(tmp_path_factory.mktemp("real") / "real-v1", _real_items())
    bt.freeze(d, seed=1, fractions=(0.4, 0.2, 0.4))  # test split: 4 positives, 4 negatives
    return d


def _real_copy(src: Path, tmp: Path) -> Path:
    dst = tmp / "real-v1"
    shutil.copytree(src, dst)
    return dst


def _real_cfg(sd: Path, out: Path, **kw) -> bt.BacktestConfig:
    """A real set is scored by a real model on a panel that says who it stands for; Spy stands in for the model."""
    base = dict(split="test", grounding_path=RUST, backend_name="claude-cli",
                predictors=("hybrid", "single_call", "base_rate"), selfcheck_worlds=20, selfcheck_fpr_worlds=1000)
    base.update(kw)
    return _cfg(sd, out, **base)


def _flat_spy(bad_id: str | None = None) -> Spy:
    def baseline(req):
        return 70 if bad_id and f"title: Venture {int(bad_id[2:])}\n" in req.prompt else 0.5
    return Spy(baseline=baseline)


def _kinds(sd: Path) -> list:
    return [e["kind"] for e in bt.Ledger(sd / bt.LEDGER_NAME).entries()]


def test_e2e_a_budget_stop_on_the_sealed_test_burns_nothing_and_the_gate_still_opens(real_frozen, tmp_path):
    sd = _real_copy(real_frozen, tmp_path)
    with pytest.raises(g.BudgetExceeded):
        bt.evaluate(_real_cfg(sd, tmp_path / "stopped", budget_usd_total=0.05), _flat_spy())
    assert _kinds(sd) == []  # predictions only: the sealed labels were never compared, so nothing is burned
    first = bt.evaluate(_real_cfg(sd, tmp_path / "t1"), _flat_spy())
    assert first["sealed"]["attempt"] == 1 and not first["sealed"]["forced"]
    assert first["m6_gate"] is True and "OPEN" in first["gate"]["words"], first["gate"]["words"]
    assert all(c["passed"] for c in first["gate"]["checks"])
    assert _kinds(sd) == ["opened", "scored"]
    spy = _flat_spy()
    with pytest.raises(bt.SealedTestUsed):  # a completed scoring still refuses a second plain run
        bt.evaluate(_real_cfg(sd, tmp_path / "t2"), spy)
    assert spy.calls == []
    forced = bt.evaluate(_real_cfg(sd, tmp_path / "t3", force_reason="checking the forced path closes the gate"),
                         _flat_spy())
    assert forced["m6_gate"] is False and "re-scored" in forced["gate"]["words"]
    assert [c["name"] for c in forced["gate"]["checks"] if not c["passed"]] == ["first_scoring"]


def test_e2e_a_failed_selfcheck_on_the_sealed_test_stops_before_the_ledger_opens(real_frozen, tmp_path, monkeypatch):
    sd = _real_copy(real_frozen, tmp_path)
    real = bt.paired_auroc

    def always_rejects(*a, **kw):  # a broken paired test: every comparison "wins"
        d = real(*a, **kw)
        return stats.Diff(d.estimate, d.lo, d.hi, 0.0)

    monkeypatch.setattr(bt, "paired_auroc", always_rejects)
    with pytest.raises(bt.BacktestError, match="self-check failed.*sealed test was not opened"):
        bt.evaluate(_real_cfg(sd, tmp_path / "broken"), _flat_spy())
    assert _kinds(sd) == [] and not (tmp_path / "broken" / "metrics.json").exists()
    monkeypatch.setattr(bt, "paired_auroc", real)
    first = bt.evaluate(_real_cfg(sd, tmp_path / "t1"), _flat_spy())
    assert first["sealed"]["attempt"] == 1 and first["m6_gate"] is True, first["gate"]["words"]


@pytest.mark.parametrize("exc", [RuntimeError, KeyboardInterrupt])
def test_e2e_an_error_after_the_ledger_opens_is_an_abort_not_a_scoring(real_frozen, tmp_path, monkeypatch, exc):
    sd = _real_copy(real_frozen, tmp_path)
    real = bt.score_predictors
    calls = {"n": 0}

    def flaky(*a, **kw):  # the self-check scores too (per_predictor=False), before the ledger opens; fail the run's own
        calls["n"] += kw.get("per_predictor", True)
        if calls["n"] == 1 and kw.get("per_predictor", True):
            raise exc("injected failure while comparing predictions with the sealed labels")
        return real(*a, **kw)

    monkeypatch.setattr(bt, "score_predictors", flaky)
    with pytest.raises(exc):
        bt.evaluate(_real_cfg(sd, tmp_path / "crash"), _flat_spy())
    assert _kinds(sd) == ["opened", "aborted"]
    assert not (tmp_path / "crash" / "metrics.json").exists()
    again = bt.evaluate(_real_cfg(sd, tmp_path / "t1"), _flat_spy())
    assert again["sealed"]["attempt"] == 2 and not again["sealed"]["forced"]
    assert again["sealed"]["aborted_before"] == [1]
    assert again["m6_gate"] is True, again["gate"]["words"]
    assert _kinds(sd) == ["opened", "aborted", "opened", "scored"]
    assert "aborted before any output" in (tmp_path / "t1" / "metrics.md").read_text()
    with pytest.raises(bt.SealedTestUsed):
        bt.evaluate(_real_cfg(sd, tmp_path / "t2"), _flat_spy())
    forced = bt.evaluate(_real_cfg(sd, tmp_path / "t3", force_reason="re-scoring after the injected failure"),
                         _flat_spy())
    assert forced["m6_gate"] is False and "re-scored" in forced["gate"]["words"]


def test_e2e_a_failure_once_outputs_exist_still_counts_as_the_scoring(real_frozen, tmp_path, monkeypatch):
    sd = _real_copy(real_frozen, tmp_path)

    def no_close(self, *a, **kw):
        raise OSError("disk full while closing the ledger")

    monkeypatch.setattr(bt.Ledger, "close_sealed", no_close)
    with pytest.raises(OSError):
        bt.evaluate(_real_cfg(sd, tmp_path / "t1"), _flat_spy())
    assert (tmp_path / "t1" / "metrics.json").exists() and _kinds(sd) == ["opened"]
    monkeypatch.undo()
    spy = _flat_spy()
    with pytest.raises(bt.SealedTestUsed, match="never finished"):
        bt.evaluate(_real_cfg(sd, tmp_path / "t2"), spy)
    assert spy.calls == []


def test_e2e_an_imputed_failure_closes_the_gate(real_frozen, tmp_path):
    sd = _real_copy(real_frozen, tmp_path)
    fs = bt.load_frozen(sd)
    bad = fs.split["dev"][0]
    m = bt.evaluate(_real_cfg(sd, tmp_path / "o", split="dev"), _flat_spy(bad_id=bad))  # 70 is refused, not read as 70%
    assert m["cost"]["single_call"]["failures"] == 1
    assert m["predictors"]["single_call"]["failures"] == 1
    failing = [c["name"] for c in m["gate"]["checks"] if not c["passed"]]
    assert failing == ["sealed_test", "no_failures"], m["gate"]["words"]
    assert m["m6_gate"] is False and "failed" in m["gate"]["words"]
    preds = [json.loads(x) for x in (tmp_path / "o" / "predictions.jsonl").read_text().splitlines()]
    row = next(p for p in preds if p["predictor"] == "single_call" and p["id"] == bad)
    assert row["ok"] is False and "probability" in row["error"]


def test_e2e_a_failed_hybrid_run_is_imputed_and_closes_the_gate(real_frozen, tmp_path, monkeypatch):
    sd = _real_copy(real_frozen, tmp_path)
    bad = bt.load_frozen(sd).split["dev"][1]
    real = bt.run_mod.run

    def run(rc, gw):  # the swarm fails on one scored item, as a gateway error would make it
        if Path(rc.idea_path).name == f"{bad}.md":
            raise g.GatewayError("injected: the swarm could not finish this item")
        return real(rc, gw)

    monkeypatch.setattr(bt.run_mod, "run", run)
    m = bt.evaluate(_real_cfg(sd, tmp_path / "o", split="dev"), _flat_spy())
    assert m["predictors"]["hybrid"]["failures"] == 1
    failing = [c["name"] for c in m["gate"]["checks"] if not c["passed"]]
    assert failing == ["sealed_test", "no_failures"], m["gate"]["words"]
    assert m["m6_gate"] is False and "hybrid 1" in m["gate"]["words"]


def test_e2e_probe_asks_every_brief_reading_model_about_dev_and_the_scored_split(val_run):
    m, spy, out, fs = val_run["m"], val_run["spy"], val_run["out"], val_run["fs"]
    want = sorted({g.PINNED[r] for r in bt.BRIEF_ROLES})
    assert m["leakage"]["models"] == want and len(want) == 3
    probes = [c for c in spy.calls if c.role == bt.PROBE_ROLE]
    assert sorted({c.model for c in probes}) == want
    rows = [json.loads(x) for x in (out / "leakage.jsonl").read_text().splitlines()]
    assert sorted(r["id"] for r in rows) == sorted(fs.split["dev"] + fs.split["validation"])
    assert len(probes) == len(want) * len(rows)


# ---------------------------------------------------------------- the total budget is one cap across gateways

def test_e2e_the_total_budget_caps_spend_across_every_gateway(tmp_path):
    sd = _copy_fixture(tmp_path)
    paid: list[float] = []

    class Pricey(Spy):
        def __call__(self, req):
            if req.role == bt.PROBE_ROLE:  # an expensive probe: 20,000 input tokens per reply
                paid.append(g.Gateway.cost(req.model, 20000, 10))
                return g.Reply(json.dumps({"knows": False, "outcome": "unknown", "evidence": ""}), 20000, 10)
            return super().__call__(req)

    with pytest.raises(g.BudgetExceeded):
        bt.evaluate(_cfg(sd, tmp_path / "o", budget_usd_total=1.0), Pricey())
    one_call = max(g.Gateway.cost(mdl, 20000, 10) for mdl in bt.default_probe_models())
    assert sum(paid) <= 1.0 + one_call, sum(paid)  # before the fix: $1.47 against a $1.00 cap
    assert sum(paid) > 0.5  # and it did spend up to the cap rather than stopping early


def test_the_shared_cap_prices_cache_reads_at_their_own_rate():
    calls = []

    def reads(req):  # each call reads 1M tokens from the cache: $0.20 on Opus 5.5, not the $4.00 of plain input
        calls.append(req.role)
        return g.Reply("x", 1_000_000, 0, cache_read_tokens=1_000_000)

    spend = bt._Spend(1.0)
    gws = [spend.gateway(g.ScriptedBackend(reads), 10.0, None) for _ in range(2)]  # two runs open at once
    for i in range(5):
        gws[i % 2].call("planner", "p", system="s")
    with pytest.raises(g.BudgetExceeded, match="backtest budget"):
        gws[1].call("planner", "p", system="s")  # this run spent $0.40 of its own $1.00; the backtest's $1.00 is spent
    assert len(calls) == 5 and spend.spent() == pytest.approx(1.0)


def test_the_shared_cap_prices_1h_cache_writes_at_their_own_rate():
    def writes(req):  # 100K tokens written with the 1-hour TTL: $0.80 on Opus 5.5, not the $0.40 of plain input
        return g.Reply("x", 100_000, 0, cache_write_tokens=100_000, cache_write_1h_tokens=100_000)

    spend = bt._Spend(1.0)
    gws = [spend.gateway(g.ScriptedBackend(writes), 10.0, None) for _ in range(2)]  # each run's own cap is $1.00
    gws[0].call("planner", "p", system="s")
    with pytest.raises(g.BudgetExceeded, match="backtest budget"):
        gws[1].call("planner", "p", system="s")  # $0.80 spent and the next call would cost $0.80 more: past $1.00
    assert spend.spent() == pytest.approx(0.8)


def test_the_per_role_cost_summary_shows_cache_reads_and_writes_and_reads_old_rows_as_zero():
    old = ({"worker": {"calls": 2, "input_tokens": 100, "output_tokens": 10, "usd": 0.5}},  # logged before caching
           {"worker": "claude-haiku-5-5"})
    spend = bt._Spend(10.0)
    gw = spend.gateway(g.ScriptedBackend(lambda req: g.Reply("x", 300, 30, cache_read_tokens=120,
                                                               cache_write_tokens=40, cache_write_1h_tokens=10)),
                       5.0, None)
    gw.call("worker", "p", system="s")
    new = (gw.by_role(), {"worker": gw.model_for("worker")})  # what _usage records for a run today
    assert new[0]["worker"]["cache_read_tokens"] == 120
    by_old = bt._cost([old])["by_role"]["worker"]
    assert (by_old["cache_read_tokens_per_run"], by_old["cache_write_tokens_per_run"]) == (0, 0)
    both = bt._cost([old, new])
    w = both["by_role"]["worker"]
    assert (w["cache_read_tokens_per_run"], w["cache_write_tokens_per_run"]) == (60, 20)
    assert w["tokens_per_run"] == (110 + 330) / 2 and both["tokens_total"] == 440  # input already counts the cache
    for runs in ([new, old], [new, new, old, old]):  # summed over runs, in any order, then divided by the runs
        w = bt._cost(runs)["by_role"]["worker"]
        assert (w["cache_read_tokens_per_run"], w["cache_write_tokens_per_run"]) == (60, 20)


# ---------------------------------------------------------------- statistics: the paired test and its interval

def test_t_distribution_matches_tables():
    for q, df, want in [(0.975, 1, 12.7062), (0.975, 4, 2.7764), (0.975, 10, 2.2281), (0.95, 30, 1.6973),
                        (0.9, 4, 1.5332), (0.995, 2, 9.9248)]:
        assert bt.t_ppf(q, df) == pytest.approx(want, abs=1e-4)
        assert 1 - bt.t_sf(bt.t_ppf(q, df), df) == pytest.approx(q, abs=1e-10)
    assert bt.t_sf(0.0, 5) == pytest.approx(0.5) and bt.t_ppf(0.025, 7) == pytest.approx(-bt.t_ppf(0.975, 7))


def test_paired_test_matches_the_delong_formula_and_handles_degenerate_splits():
    rng = np.random.default_rng(3)
    y = np.array([1] * 7 + [0] * 5)
    a, b = rng.normal(size=12) + y, np.round(rng.random(12), 1)
    d = bt.paired_auroc(a, b, y)
    C = lambda s: (s[y == 1][:, None] > s[y == 0][None, :]) + 0.5 * (s[y == 1][:, None] == s[y == 0][None, :])  # noqa
    D = C(a) - C(b)
    vp, vn = D.mean(1).var(ddof=1) / 7, D.mean(0).var(ddof=1) / 5
    df = min(7, 5) - 1  # the conservative end of Welch-Satterthwaite: Welch's df is never below it
    assert d.estimate == pytest.approx(stats.auroc(a, y) - stats.auroc(b, y))
    assert d.p == pytest.approx(bt.t_sf(D.mean() / math.sqrt(vp + vn), df))
    assert d.lo == pytest.approx(D.mean() - bt.t_ppf(0.975, df) * math.sqrt(vp + vn))
    one = np.array([1, 0, 0, 0])
    assert bt.paired_auroc(np.array([0.9, 0.1, 0.2, 0.3]), np.full(4, 0.5), one).p == 1.0  # one positive: untestable


@pytest.mark.parametrize("n_pos,n_neg,effect,seed", [(7, 5, 1.5, 43), (10, 10, 1.5, 41), (20, 20, 1.5, 42)])
def test_sbc_paired_difference_95_ci_covers_the_truth_about_95_percent(n_pos, n_neg, effect, seed):
    c = bt.diff_coverage(n_pos, n_neg, effect, worlds=1500, seed=seed)  # percentile interval: 0.911 at 7/5
    assert COVER[0] <= c <= COVER[1], c


# ---------------------------------------------------------------- the gate's false-open bound in tied null worlds

PC1, PC0, LVL = np.array([0.5, 0.3, 0.2]), np.array([0.2, 0.3, 0.5]), np.array([2.0, 1.0, 0.0])
AUC3 = float(sum(PC1[i] * PC0[j] * (1.0 if LVL[i] > LVL[j] else 0.5 if i == j else 0.0)
                 for i in range(3) for j in range(3)))


def _reviewer_world_gate(n_pos: int, n_neg: int, worlds: int, seed: int) -> tuple[int, int]:
    """The spec review's null world: a 3-level category base rate with P(cat | y=1) = (.5, .3, .2) and
    P(cat | y=0) = (.2, .3, .5), against a continuous hybrid N(delta * y, 1) at the same population AUROC. The single
    call is an anti-oracle, so its check always passes and the gate's open rate is the least favourable case. Returns
    (worlds where the gate opened, worlds where its base-rate check passed), through score_predictors and gate()."""
    delta = math.sqrt(2) * stats_normal_inv(AUC3)
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(n_pos, int), np.zeros(n_neg, int)]
    opened = base_ok = 0
    for _ in range(worlds):
        cat = np.r_[rng.choice(3, n_pos, p=PC1), rng.choice(3, n_neg, p=PC0)]
        preds = {"hybrid": rng.normal(size=y.size) + delta * y, "base_rate": LVL[cat], "single_call": 1.0 - y}
        m = bt.score_predictors(preds, y, None, int(rng.integers(2 ** 62)), 500, metrics=("auroc",),
                                per_predictor=False)
        gt = bt.gate("test", False, False, m["comparisons"], {})
        opened += gt["open"]
        base_ok += next(c["passed"] for c in gt["checks"] if c["name"] == "beats_base_rate")
    return opened, base_ok


def stats_normal_inv(p: float) -> float:
    from statistics import NormalDist
    return NormalDist().inv_cdf(p)


@pytest.mark.parametrize("n_pos,n_neg,seed", [(7, 5, 811), (10, 10, 812), (20, 20, 813)])
def test_sbc_gate_false_open_rate_is_within_its_bound_in_the_spec_reviewers_tie_world(n_pos, n_neg, seed):
    W = 4000
    opened, base_ok = _reviewer_world_gate(n_pos, n_neg, W, seed)
    assert opened <= base_ok
    assert _upper95(base_ok, W) <= bt.GATE_BOUND, (base_ok / W, _upper95(base_ok, W))


TIE_CASES = [  # hard cases found while choosing the test and GATE_P (notes/slices/backtest.md), plus common shapes
    (bt.TieWorld("binary_auroc0.8", (0.5, 0.5), latent_auroc=0.8), 4, 12, 821),
    (bt.TieWorld("binary_auroc0.7", (0.5, 0.5), latent_auroc=0.7), 12, 4, 822),
    (bt.TieWorld("binary_skewed", (0.7, 0.3), latent_auroc=0.7), 7, 5, 823),
    (bt.TieWorld("four_levels", (0.25,) * 4, latent_auroc=0.7), 7, 5, 824),
    (bt.TieWorld("constant_baseline", (1.0,)), 7, 5, 825),
    (bt.TieWorld("both_tied", (0.5, 0.5), (0.2, 0.3, 0.3, 0.2)), 6, 6, 826),
    (bt.TieWorld("correlated_continuous", None, rho=0.5), 5, 5, 827),
    (bt.TieWorld("grid_like", tuple([0.02, 0.06, 0.12, 0.18, 0.2, 0.18, 0.12, 0.08, 0.04]), latent_auroc=0.75), 7, 5,
     828),
]


@pytest.mark.parametrize("world,n_pos,n_neg,seed", TIE_CASES, ids=[c[0].name for c in TIE_CASES])
def test_sbc_gate_false_open_rate_is_within_its_bound_with_other_tie_structures(world, n_pos, n_neg, seed):
    W = 4000
    k = bt.tie_world_rate(world, n_pos, n_neg, W, seed)
    assert _upper95(k, W) <= bt.GATE_BOUND, (k / W, _upper95(k, W))


def test_sbc_tie_worlds_are_null_worlds():
    """The simulated baseline and hybrid really have equal population AUROC (ties count one half)."""
    rng = np.random.default_rng(0)
    for w in (TIE_CASES[0][0], TIE_CASES[3][0], TIE_CASES[5][0]):
        d_b, cuts_b, d_h, cuts_h = bt._tie_params(w, 20000, 20000)
        y = np.r_[np.ones(20000, int), np.zeros(20000, int)]
        b = np.searchsorted(cuts_b, d_b * y + rng.normal(size=y.size)).astype(float)
        zh = d_h * y + rng.normal(size=y.size)
        h = zh if cuts_h is None else np.searchsorted(cuts_h, zh).astype(float)
        assert stats.auroc(h, y) == pytest.approx(stats.auroc(b, y), abs=0.01), w.name
        assert len(np.unique(b)) == len(w.base_freqs)


# ---------------------------------------------------------------- the run's self-check: ties, small splits, failure

def test_selfcheck_covers_ties_and_small_splits():
    rng = np.random.default_rng(4)
    observed = {"hybrid": rng.normal(size=12), "base_rate": np.repeat([0.31, 0.52, 0.66], 4),
                "single_call": np.round(rng.random(12), 1)}
    sc = bt.selfcheck(7, 5, worlds=40, seed=1, n_boot=300, observed=observed, fpr_worlds=2000)
    fo = sc["gate"]["false_open"]
    assert set(fo) == {"continuous", "two_levels", "three_levels", "observed_base_rate", "observed_single_call"}
    assert fo["observed_base_rate"]["baseline_levels"] == 3
    assert fo["observed_single_call"]["baseline_levels"] == len(np.unique(observed["single_call"]))
    assert fo["observed_base_rate"]["hybrid_levels"] == "continuous"
    assert sc["gate"]["p_level"] == bt.GATE_P and sc["gate"]["bound"] == bt.GATE_BOUND
    assert sc["gate_ok"] and not any(v["above_bound"] for v in fo.values())
    assert all(v["rate"] <= bt.GATE_BOUND for v in fo.values()), fo


def _percentile_paired_auroc(a, b, labels, seed=0, n_boot=2000, alpha=0.05):
    """The paired bootstrap the gate used before this fix (percentile p = share of resampled differences <= 0)."""
    a, y = bt._labels(a, labels)
    b, _ = bt._labels(b, labels)
    D = bt._cmat(a, y) - bt._cmat(b, y)
    est = stats.auroc(a, y) - stats.auroc(b, y)
    if not D.any():
        return stats.Diff(est, est, est, 1.0 if est <= 0 else 0.0)
    rng = np.random.default_rng(seed)
    d = bt._auc_boot(D, bt._counts(rng, 400, D.shape[0]), bt._counts(rng, 400, D.shape[1]))
    lo, hi = np.quantile(d, [alpha / 2, 1 - alpha / 2])
    return stats.Diff(float(est), float(lo), float(hi), float(np.mean(d <= 0)))


def test_selfcheck_fails_on_the_old_gate_rule_at_the_fixtures_size(monkeypatch):
    """The spec review's case: the percentile paired bootstrap at p < 0.1, at 7/5, against a tie-heavy base rate.
    Its own self-check used to say ok; now the tie worlds catch it and the gate would stay closed."""
    monkeypatch.setattr(bt, "paired_auroc", _percentile_paired_auroc)
    monkeypatch.setattr(bt, "GATE_P", 0.1)
    observed = {"hybrid": np.linspace(0, 1, 12), "base_rate": np.repeat([0.2, 0.5, 0.8], 4)}
    sc = bt.selfcheck(7, 5, worlds=20, seed=0, n_boot=400, observed=observed, fpr_worlds=3000)
    assert not sc["gate_ok"] and not sc["ok"], sc["gate"]["false_open"]
    gt = bt.gate("test", False, False, _comp(0.0, 0.0), {}, sc)
    assert not gt["open"] and "self-check" in gt["words"]


def test_selfcheck_fails_on_a_grossly_miscalibrated_test_at_its_default_size(monkeypatch):
    real = bt.paired_auroc

    def halved(*a, **kw):
        d = real(*a, **kw)
        return stats.Diff(d.estimate, d.lo, d.hi, d.p / 2)

    monkeypatch.setattr(bt, "paired_auroc", halved)
    sc = bt.selfcheck(10, 10, worlds=20, seed=0, n_boot=300)
    assert not sc["ok"] and sc["paired_fpr_above"], sc
    gt = bt.gate("test", False, False, _comp(0.0, 0.0), {}, sc)
    assert not gt["open"] and "false-positive rate in the exchangeable world" in gt["words"]


def test_gate_needs_a_clean_selfcheck_when_one_is_given():
    ok = dict(split="test", synthetic=False, rescored=False, comparisons=_comp(0.02, 0.05),
              failures={"hybrid": 0, "single_call": 0, "base_rate": 0})
    good = bt.selfcheck(6, 6, worlds=20, seed=2, n_boot=300, fpr_worlds=500)
    assert good["gate_ok"] and bt.gate(**ok, selfcheck=good)["open"]
    gt = bt.gate(**ok, selfcheck={"status": "not run"})
    assert not gt["open"] and "self-check was not run" in gt["words"]
    flagged = json.loads(json.dumps(good))
    flagged["gate"]["false_open"]["two_levels"]["above_bound"] = True
    gt = bt.gate(**ok, selfcheck=flagged)
    assert not gt["open"] and "two_levels" in gt["words"]
    near = bt.gate(**{**ok, "comparisons": _comp(0.02, 0.08)})  # 0.08 passes the validation rule, not the gate
    assert not near["open"] and f"needs p < {bt.GATE_P}" in near["words"]


def test_every_sampled_call_of_a_backtest_carries_its_seed_so_a_shared_recording_keeps_seeds_apart(tmp_path):
    sd = _copy_fixture(tmp_path)
    spy = Spy()
    bt.evaluate(_cfg(sd, tmp_path / "o", seed=5, predictors=("hybrid", "single_call", "base_rate", "random")), spy)
    assert {"baseline", "planner", "worker", "writer"} <= {r.role for r in spy.calls}
    assert {r.role for r in spy.calls if r.seed != 5} <= {bt.PROBE_ROLE}  # the probe asks about the item, not a sample

