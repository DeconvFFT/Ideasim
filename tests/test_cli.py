import contextlib
import http.server
import ipaddress
import json
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

from ideasim import backtest as bt, cli, dream, egress, gateway as g, sim, web
from ideasim.memory import Evidence, MemoryStore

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


def test_cli_report_prints_no_control_character_from_an_older_report_file(tmp_path, capsys):
    (tmp_path / "report.md").write_text("# Idea Sim report: x\n\nBuyers\x1b[2J like\x1b]52;c;aGk=\x07 it.\u202e\n")
    assert cli.main(["report", str(tmp_path)]) == 0
    assert capsys.readouterr().out == "# Idea Sim report: x\n\nBuyers\ufffd[2J like\ufffd]52;c;aGk=\ufffd it.\ufffd\n"


def test_cli_refuses_unknown_backend(tmp_path):
    with pytest.raises(SystemExit):
        cli.main(["run", str(IDEA), "--backend", "zep-cloud", "--out", str(tmp_path)])


def test_cli_budget_stop_returns_nonzero(tmp_path, capsys):
    rc = cli.main(["run", str(IDEA), "--backend", "mock", "--out", str(tmp_path), "--budget-usd", "0.0001",
                   "--no-controls"])
    assert rc == 3
    assert "budget" in capsys.readouterr().err.lower()


# --- the commands added with M4 (backtest), M5 (dream review), --local and serve ------------------------------------
#
# Real files, SQLite, loopback servers and the real egress guard throughout; only the models are mocks (MockSim, and
# a loopback server whose answers come from MockSim's worker). The `guard` fixture watches the guard cli.main enters,
# so each test can show its command ran under the product policy and opened no non-loopback socket.

BT_FIXTURE = ROOT / "fixtures" / "backtest" / "synthetic-v1"
NOW = "2026-12-08T00:00:00Z"
LOCAL_PIN = "qwen3-8b-instruct"
FOREIGN_URL = "http://203.0.113.7:8000/v1"  # TEST-NET-3, never routable: refused before any socket opens
GOOD = "simple to set up, free trial, saves hours every week, cheaper than the usual option, set and forget"
BAD = "expensive, requires a 12-month contract, complicated setup, subscription required, you enter everything by hand"
REAL_MOCKSIM = sim.MockSim  # the local test server keeps the unrecorded MockSim even while `models` patches sim


def _loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(str(host).strip("[]")).is_loopback
    except ValueError:
        return host == "localhost"


@pytest.fixture
def guard(monkeypatch):
    """The real egress guard, watched: the policy and log of every guard cli.main enters."""
    seen: list[dict] = []
    real = egress.guard

    @contextlib.contextmanager
    def watched(allow_hosts=None, allow_exec=None):
        with real(allow_hosts=allow_hosts, allow_exec=allow_exec) as log:
            seen.append({"hosts": set(allow_hosts), "exec": set(allow_exec), "log": log})
            yield log

    monkeypatch.setattr(egress, "guard", watched)
    return seen


def in_cli_guard(seen: list[dict]) -> bool:
    """True when the guard in force (read from the real guard's own stack) is the one cli.main entered."""
    return bool(seen) and bool(egress._stack) and egress._stack[-1][1] is seen[-1]["log"]


def assert_guarded(seen: list[dict], runs: int = 1) -> None:
    """Each cli.main ran under the product policy (the model endpoint and `claude` only). No socket or name lookup
    was blocked, and every one it made was loopback: the only network a new command may use is --local's server.
    (The guard may block subprocess launches: the neural scorer's torch import asks ldconfig and gcc for libraries.)"""
    assert len(seen) == runs
    for e in seen:
        assert e["hosts"] == set(egress.DEFAULT_MODEL_HOSTS) and e["exec"] == {"claude"}
        assert all(event == "subprocess.Popen" for event, _ in e["log"].blocked), e["log"].blocked
        for event, host in e["log"].allowed:
            assert event.startswith("socket.") and _loopback(host), (event, host)


def spy(monkeypatch, seen: list[dict], owner, name: str) -> list[bool]:
    """Wrap owner.name; each call records whether it ran inside the egress guard cli.main entered."""
    inside: list[bool] = []
    real = getattr(owner, name)

    def wrapper(*a, **k):
        inside.append(in_cli_guard(seen))
        return real(*a, **k)

    monkeypatch.setattr(owner, name, wrapper)
    return inside


class Models:
    """What `--backend mock` sent, request by request, and whether each came from inside the CLI's guard."""

    def __init__(self):
        self.calls: list[tuple[g.Request, bool]] = []
        self.knows: dict[str, str] = {}  # probe: title -> the outcome a model claims to remember
        self.flat_baseline = False       # the single call answers 0.5 for every brief

    def requests(self, role: str | None = None) -> list[g.Request]:
        return [r for r, _ in self.calls if role is None or r.role == role]


@pytest.fixture
def models(monkeypatch, guard):
    """`--backend mock` as typed, with MockSim recording each request. It also answers the leakage probe the way
    notes/slices/backtest.md (wiring 1) asks sim.py to: no model claims to know an outcome unless a test says so."""
    box = Models()

    class Recording(REAL_MOCKSIM):
        def __call__(self, req):
            box.calls.append((req, in_cli_guard(guard)))
            if req.role == bt.PROBE_ROLE:
                title = re.search(r"<title>(.*?)</title>", req.prompt, re.S).group(1)
                ans = ({"knows": True, "outcome": box.knows[title], "evidence": "remembered"} if title in box.knows
                       else {"knows": False, "outcome": "unknown", "evidence": ""})
                return g.Reply(json.dumps(ans), 60, 20)
            if req.role == "baseline" and box.flat_baseline:
                return g.Reply(json.dumps({"probability": 0.5}), 60, 10)
            return super().__call__(req)

    monkeypatch.setattr(sim, "MockSim", Recording)
    return box


def _cli(capsys, *argv) -> tuple[int, str, str]:
    rc = cli.main([str(a) for a in argv])
    out = capsys.readouterr()
    return rc, out.out, out.err


def _printed_path(out: str, label: str) -> Path:
    return Path(next(line for line in out.splitlines() if line.startswith(label)).split(label, 1)[1].strip())


# --- backtest (M4) ---------------------------------------------------------------------------------------------------

def _bt_copy(where: Path) -> Path:
    dst = where / "synthetic-v1"
    shutil.copytree(BT_FIXTURE, dst)
    return dst


def _real_set(d: Path, per_class: int = 10) -> Path:
    """An unfrozen real-looking set (real domains, not synthetic, so its sealed test may open the gate). MockSim's
    workers read the offer's cue words, so the hybrid separates the classes; one category keeps the base rate flat."""
    items = []
    for i in range(2 * per_class):
        y = int(i < per_class)
        items.append(bt.parse_item({
            "id": f"r-{i:03d}", "title": f"Venture {i}", "category": "home", "outcome": y, "outcome_value": None,
            "brief": f"---\ntitle: Venture {i}\ncategory: home\n---\nA home product.\n\n## Arm: main\n"
                     f"A tool: {GOOD if y else BAD}.\n",
            "outcome_definition": "Reached its crowdfunding goal", "outcome_date": "2026-03-01",
            "sources": [{"url": f"https://www.kickstarter.com/projects/r{i}", "note": "page"}],
            "licence": "facts only; no text copied", "provenance": "tests/test_cli.py", "synthetic": False}))
    d.mkdir(parents=True)
    (d / "items.jsonl").write_text(bt.dump_items(items))
    return d


def _probe_titles(models: Models) -> set[str]:
    return {re.search(r"<title>(.*?)</title>", r.prompt, re.S).group(1) for r in models.requests(bt.PROBE_ROLE)}


def test_backtest_freeze_and_split_show_the_frozen_set_and_refuse_a_refreeze(tmp_path, capsys, guard, monkeypatch):
    sd = _real_set(tmp_path / "real-v1")
    load = bt.load_frozen
    froze = spy(monkeypatch, guard, bt, "freeze")
    loaded = spy(monkeypatch, guard, bt, "load_frozen")
    rc, out, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "1", "--fractions", "0.4,0.2,0.4")
    assert rc == 0, err
    fs = load(sd)
    assert {"split.json", "MANIFEST.sha256", "SEALED_LEDGER.jsonl"} <= {p.name for p in sd.iterdir()}
    assert fs.fingerprint[:16] in out and "real" in out
    assert "test: 8 items (4 with the outcome, 4 without)" in out and "SEALED_LEDGER.jsonl" in out
    rc, out, err = _cli(capsys, "backtest", "split", sd)
    assert rc == 0, err
    assert "frozen and unchanged" in out and "dev: 8 items" in out and "validation: 4 items" in out
    assert "sealed test: not scored yet" in out
    rc, again, _ = _cli(capsys, "backtest", "verify", sd)  # the name notes/slices/backtest.md suggests
    assert rc == 0 and again == out
    rc, _, err = _cli(capsys, "backtest", "freeze", sd, "--seed", "2")
    assert rc == 5 and "already frozen" in err and "Traceback" not in err
    with pytest.raises(SystemExit):
        cli.main(["backtest", "freeze", str(sd), "--seed", "1", "--fractions", "a,b,c"])
    assert froze == [True, True] and loaded and all(loaded)
    assert_guarded(guard, runs=4)


def test_backtest_split_refuses_a_changed_set_and_a_set_without_its_ledger(tmp_path, capsys, guard):
    sd = _bt_copy(tmp_path / "a")
    items = sd / "items.jsonl"
    items.write_text(items.read_text().replace("bike lock", "bike lack", 1))
    rc, out, err = _cli(capsys, "backtest", "split", sd)
    assert rc == 5 and "changed since it was frozen" in err and out == ""
    sd = _bt_copy(tmp_path / "b")
    (sd / "SEALED_LEDGER.jsonl").unlink()
    rc, _, err = _cli(capsys, "backtest", "verify", sd)
    assert rc == 5 and "SEALED_LEDGER.jsonl is missing" in err
    assert_guarded(guard, runs=2)


def test_backtest_split_counts_the_scorings_the_ledger_refuses_through_its_public_reading(tmp_path, capsys, guard):
    """`split` counts what a plain re-score is refused for: an aborted attempt is not a scoring, and one killed while
    scoring is. The CLI reads the ledger only through Ledger.status and Ledger.scoring_of, never its line kinds, so a
    later ledger format change touches backtest.py alone."""
    import inspect
    src = inspect.getsource(cli)
    assert not re.search(r"""["']kind["']|\.entries\(\)|\._prior\(|\.aborted\(""", src)
    sd = _real_set(tmp_path / "real-v1")
    fp = bt.freeze(sd, seed=1, fractions=(0.4, 0.2, 0.4))
    led, test = bt.Ledger(sd / bt.LEDGER_NAME), bt.load_frozen(sd).split["test"]
    e = led.open_sealed(fp, test, now="2026-12-15T01:00:00+00:00")
    led.abort_sealed(e["attempt"], "BudgetExceeded", now="2026-12-15T01:00:05+00:00")
    rc, out, err = _cli(capsys, "backtest", "split", sd)
    assert rc == 0 and "sealed test: not scored yet" in out, err
    led.open_sealed(fp, test, now="2026-12-15T02:00:00+00:00")  # killed while scoring: its output may exist
    rc, out, err = _cli(capsys, "backtest", "split", sd)
    assert rc == 0 and "sealed test: scored 1 time, last on 2026-12-15T02:00:00+00:00\n" in out, err
    assert_guarded(guard, runs=2)


def test_backtest_probe_checks_every_candidate_before_freezing_and_never_the_sealed_test_after(tmp_path, capsys,
                                                                                              guard, models):
    sd = _real_set(tmp_path / "real-v1")
    models.knows["Venture 3"] = "yes"  # a model remembers one candidate's real outcome (Venture 3 did reach it)
    rc, out, err = _cli(capsys, "backtest", "probe", sd, "--backend", "mock", "--out", tmp_path / "out")
    assert rc == 0, err
    assert _probe_titles(models) == {f"Venture {i}" for i in range(20)}  # not frozen: every candidate
    probes = models.requests(bt.PROBE_ROLE)
    assert {r.model for r in probes} == set(bt.default_probe_models())  # every brief-reading model, each pinned
    assert len(probes) == 20 * len(bt.default_probe_models()) and len(models.calls) == len(probes)
    assert all(inside for _, inside in models.calls)
    rows = [json.loads(x) for x in _printed_path(out, "details:").read_text().splitlines()]
    assert [r["id"] for r in rows if r["dropped"]] == ["r-003"] and "r-003" in out
    bt.freeze(sd, seed=1, fractions=(0.4, 0.2, 0.4))
    fs = bt.load_frozen(sd)
    models.calls.clear()
    rc, out2, err = _cli(capsys, "backtest", "probe", sd, "--backend", "mock", "--out", tmp_path / "out")
    assert rc == 0, err
    asked = _probe_titles(models)
    assert asked == {fs.by_id[i].title for s in ("dev", "validation") for i in fs.split[s]}
    assert not asked & {fs.by_id[i].title for i in fs.split["test"]}
    assert "sealed test" in out2 and _printed_path(out2, "details:") != _printed_path(out, "details:")
    assert_guarded(guard, runs=2)


def test_backtest_probe_on_the_plain_mock_backend(tmp_path, capsys):
    sd = _real_set(tmp_path / "real-v1")
    rc, _, err = _cli(capsys, "backtest", "probe", sd, "--backend", "mock", "--out", tmp_path / "out")
    assert rc == 0, err


EVAL = ("--backend", "mock", "--per-segment", "2", "--no-controls", "--scorer", "hashing", "--seed", "3",
        "--selfcheck-worlds", "20")


def test_backtest_evaluate_scores_a_validation_split_with_pinned_models_and_keeps_every_result(tmp_path, capsys,
                                                                                               guard, models):
    sd = _bt_copy(tmp_path)
    argv = ("backtest", "evaluate", sd, *EVAL, "--selfcheck-fpr-worlds", "200", "--out", tmp_path / "out")
    rc, out, err = _cli(capsys, *argv)
    assert rc == 0, err
    assert out.startswith("M6 gate: CLOSED") and "synthetic" in out
    first = _printed_path(out, "metrics:").with_name("metrics.json")
    m = json.loads(first.read_text())
    assert m["split"] == "validation" and set(m["predictors"]) == set(bt.PREDICTORS)
    allowed = ({(r, mdl) for r, mdl in g.PINNED.items()} | set(bt.all_opus_pins().items())
               | {(bt.PROBE_ROLE, mdl) for mdl in bt.default_probe_models()})
    used = {(r.role, r.model) for r, _ in models.calls}
    assert used <= allowed, used - allowed
    assert {"planner", "worker", "writer", "baseline", bt.PROBE_ROLE} <= {role for role, _ in used}
    assert all(inside for _, inside in models.calls)
    rc, out, err = _cli(capsys, "backtest", "gate", first)
    assert rc == 1 and out.startswith("M6 gate: CLOSED") and "ledger" not in out  # validation: no sealed record
    rc, out, err = _cli(capsys, *argv, "--predictors", "hybrid,single_call,base_rate")
    assert rc == 0, err
    second = _printed_path(out, "metrics:").with_name("metrics.json")
    assert second.parent != first.parent and json.loads(first.read_text()) == m  # never written over
    assert set(json.loads(second.read_text())["predictors"]) == {"hybrid", "single_call", "base_rate"}
    rc, _, err = _cli(capsys, *argv, "--predictors", "hybrid,crystal_ball")
    assert rc == 5 and "crystal_ball" in err
    assert_guarded(guard, runs=4)


def test_two_evaluate_commands_started_at_the_same_moment_keep_their_outputs_apart(tmp_path, capsys, guard,
                                                                                  monkeypatch):
    """The collision forced: a barrier at the start of bt.evaluate holds each command until both have taken their
    output folder, so neither has written a file when the other picks a name. Each must end up in a folder of its
    own, with its own run's results."""
    sd = _bt_copy(tmp_path)
    for k, v in egress.OFFLINE_ENV.items():  # the two guards save and restore these at once; keep this process's own
        monkeypatch.setenv(k, v)
    together = threading.Barrier(2, timeout=60)
    real = bt.evaluate

    def at_once(cfg, backend):
        together.wait()
        return real(cfg, backend)

    monkeypatch.setattr(bt, "evaluate", at_once)
    rcs: dict[int, int] = {}

    def command(seed: int) -> None:
        rcs[seed] = cli.main([str(a) for a in ("backtest", "evaluate", sd, *EVAL, "--seed", seed, "--predictors",
                                               "base_rate,random", "--selfcheck-worlds", 0, "--out", tmp_path / "out")])

    threads = [threading.Thread(target=command, args=(s,)) for s in (3, 4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(120)
    capsys.readouterr()
    assert rcs == {3: 0, 4: 0}
    dirs = sorted(p.parent for p in (tmp_path / "out" / "backtest").rglob("metrics.json"))
    assert [d.name for d in dirs] == ["synthetic-v1-validation", "synthetic-v1-validation-2"]
    seeds = {}
    for d in dirs:
        m = json.loads((d / "metrics.json").read_text())
        rows = [json.loads(x) for x in (d / "predictions.jsonl").read_text().splitlines()]
        want = bt.random_probs([r["id"] for r in rows if r["predictor"] == "random"], m["seed"])
        assert {r["id"]: r["probability"] for r in rows if r["predictor"] == "random"} == {
            k: bt.r6(v) for k, v in want.items()}  # this folder's predictions are its own run's
        seeds[d.name] = m["seed"]
    assert sorted(seeds.values()) == [3, 4]
    assert_guarded(guard, runs=2)


def test_backtest_sealed_test_scores_once_and_the_gate_command_checks_it_against_the_ledger(tmp_path, capsys, guard,
                                                                                           models, monkeypatch):
    monkeypatch.setattr(g, "ClaudeCLIBackend", sim.MockSim)  # the sealed test is for a real model; this stands in
    sd = _real_set(tmp_path / "real-v1")
    bt.freeze(sd, seed=1, fractions=(0.4, 0.2, 0.4))  # sealed test: 4 with the outcome, 4 without
    models.flat_baseline = True  # the single call carries no signal, so the hybrid can beat both baselines
    argv = ("backtest", "evaluate", sd, *EVAL, "--selfcheck-fpr-worlds", "1000", "--split", "test",
            "--predictors", "hybrid,single_call,base_rate", "--out", tmp_path / "out", "--backend", "claude-cli",
            "--spend-ok", "--grounding", IDEA.parents[1] / "grounding" / "rust_developer_population.csv")
    rc, out, err = _cli(capsys, *argv)
    assert rc == 0, err
    assert out.startswith("M6 gate: OPEN")
    metrics = _printed_path(out, "metrics:").with_name("metrics.json")
    rc, out, err = _cli(capsys, "backtest", "gate", metrics, "--set", sd)
    assert rc == 0 and out.startswith("M6 gate: OPEN") and "recorded this file as scoring attempt 1" in out
    rc, out, _ = _cli(capsys, "backtest", "gate", metrics.parent)  # a folder works; without --set it says so
    assert rc == 0 and "not checked against the sealed ledger" in out

    n = len(models.calls)
    rc, _, err = _cli(capsys, *argv)
    assert rc == 5 and "already scored" in err and len(models.calls) == n  # refused before any model call
    rc, _, err = _cli(capsys, *argv, "--force-reason", "too short")
    assert rc == 5 and "at least 10 characters" in err
    rc, out, err = _cli(capsys, *argv, "--force-reason", "re-run after fixing the grounding file")
    assert rc == 0 and out.startswith("M6 gate: CLOSED") and "re-scored" in out
    forced = _printed_path(out, "metrics:").with_name("metrics.json")
    rc, out, _ = _cli(capsys, "backtest", "gate", forced, "--set", sd)
    assert rc == 1 and "scoring attempt 2" in out
    assert json.loads(metrics.read_text())["gate"]["open"]  # the first scoring's result is still there
    rc, out, _ = _cli(capsys, "backtest", "split", sd)
    assert "sealed test: scored 2 times" in out

    edited = json.loads(metrics.read_text())
    edited["gate"]["words"] = "M6 gate: OPEN. Trust me."
    (tmp_path / "edited.json").write_text(json.dumps(edited))
    rc, _, err = _cli(capsys, "backtest", "gate", tmp_path / "edited.json")
    assert rc == 5 and "its own numbers" in err
    (tmp_path / "copy.json").write_text(json.dumps(json.loads(metrics.read_text())))  # same numbers, other bytes
    rc, _, err = _cli(capsys, "backtest", "gate", tmp_path / "copy.json", "--set", sd)
    assert rc == 5 and "no scoring of this" in err
    rc, _, err = _cli(capsys, "backtest", "gate", metrics, "--set", _bt_copy(tmp_path))
    assert rc == 5 and "another set" in err
    assert all(inside for _, inside in models.calls)
    assert_guarded(guard, runs=11)


def test_backtest_evaluate_stops_at_the_total_budget(tmp_path, capsys, guard, models):
    sd = _bt_copy(tmp_path)
    rc, out, err = _cli(capsys, "backtest", "evaluate", sd, *EVAL, "--out", tmp_path / "out",
                        "--budget-usd-total", "0.001")
    assert rc == 3 and "budget" in err.lower() and out == ""
    assert not list((tmp_path / "out").rglob("metrics.json"))
    assert_guarded(guard)


def test_backtest_selfcheck_shows_the_gates_power_at_a_size_without_any_model(tmp_path, capsys, guard, models,
                                                                              monkeypatch):
    ran = spy(monkeypatch, guard, bt, "selfcheck")
    rc, out, err = _cli(capsys, "backtest", "selfcheck", "--n-pos", "6", "--n-neg", "6", "--worlds", "20",
                        "--fpr-worlds", "200")
    assert rc == 0, err
    body, tail = out.rsplit("}\n", 1)
    sc = json.loads(body + "}")
    assert (sc["n_pos"], sc["n_neg"], sc["worlds"], sc["fpr_worlds"]) == (6, 6, 20, 200) and sc["ok"]
    assert "self-check: ok" in tail and f"{sc['power']['rate']:.2f}" in tail and "power" in tail
    assert ran == [True] and models.calls == []
    assert_guarded(guard)


# --- dream review (M5) -----------------------------------------------------------------------------------------------

def _answer(s: MemoryStore, run: str, persona: str, segment: str, text: str, score: float) -> int:
    return s.append_event(run, {"type": "answer", "variant": "base", "offer": "Solo", "persona": persona,
                                "segment": segment, "question": "q_intent", "text": text, "score": score})


def _store_with_a_pattern(root: Path) -> None:
    """Two runs in which Consumers score below the run average: the dream pass mines that and files it for review."""
    s = MemoryStore(root)
    for run in ("run-a", "run-b"):
        _answer(s, run, "p1", "Consumers", "No. The price is too high for a side project.", 1.6)
        _answer(s, run, "p2", "Consumers", "Probably not, it is too expensive.", 2.0)
        _answer(s, run, "p3", "Engineers", "Yes, I'd pay for this right away; it saves me hours.", 4.4)
        _answer(s, run, "p4", "Engineers", "Probably yes, it looks useful.", 3.9)
    s.add_note("pricing", "Consumers object to the price.", [Evidence("run-a", 0, "price is too high")], "run")
    s.db.close()


def _waiting(mem: Path) -> list[dict]:
    s = MemoryStore(mem)
    try:
        return dream.proposals(s, "waiting")
    finally:
        s.db.close()


def test_dream_proposals_approve_the_owners_review_loop_from_the_command_line(tmp_path, capsys, guard, models,
                                                                             monkeypatch):
    mem, out = tmp_path / "memory", tmp_path / "out"
    _store_with_a_pattern(mem)
    base = ("--memory", mem, "--now", NOW)
    rc, text, err = _cli(capsys, "dream", "--backend", "mock", *base, "--out", out)
    assert rc == 0 and text.startswith("dream dream-") and "waiting 1 (pattern 1)" in text, err
    assert models.calls and all(r.model == g.PINNED[r.role] for r in models.requests())
    assert {r.role for r in models.requests()} <= {"dream", "dream_judge"}
    rc, text, _ = _cli(capsys, "dream", "--backend", "mock", *base, "--out", out)
    assert rc == 0 and "skipped" in text
    rc, text, _ = _cli(capsys, "dream", "--backend", "mock", *base, "--out", out, "--force")
    assert rc == 0 and text.startswith("dream dream-") and "forced" in text

    n = len(models.calls)
    listed = spy(monkeypatch, guard, dream, "proposals")
    approved = spy(monkeypatch, guard, dream, "approve")
    rc, text, _ = _cli(capsys, "proposals", "--memory", mem)
    pid = text.splitlines()[0].split()[0]
    assert rc == 0 and pid.startswith("pattern-objecting-consumers-") and "[waiting] pattern" in text
    assert text.endswith("1 waiting proposals\n")
    rc, text, _ = _cli(capsys, "proposals", "--memory", mem, "--status", "all")
    assert rc == 0 and pid in text and text.endswith("all proposals\n")
    rc, text, _ = _cli(capsys, "approve", pid, "--memory", mem, "--now", NOW)
    assert (rc, text) == (0, f"{pid}: applied\n")
    assert "Segment 'Consumers' scored below the run average in 2 of 2 runs" in (mem / "MEMORY.md").read_text()
    rc, _, err = _cli(capsys, "approve", pid, "--memory", mem, "--now", NOW)
    assert rc == 2 and err.startswith("refused:") and "applied" in err
    rc, _, err = _cli(capsys, "reject", pid, "--memory", mem, "--reason", "changed my mind")
    assert rc == 2 and err.startswith("refused:")
    assert len(models.calls) == n  # the owner's decisions call no model
    assert listed == [True, True] and approved == [True, True]
    assert_guarded(guard, runs=8)


def test_reject_and_a_stale_approval_from_the_command_line(tmp_path, capsys, guard, models, monkeypatch):
    mem, out = tmp_path / "memory", tmp_path / "out"
    _store_with_a_pattern(mem)
    assert _cli(capsys, "dream", "--backend", "mock", "--memory", mem, "--now", NOW, "--out", out)[0] == 0
    [first] = _waiting(mem)
    s = MemoryStore(mem)  # a third run where Consumers score above average: the pattern no longer reads as filed
    _answer(s, "run-c", "p1", "Consumers", "Yes, an easy yes.", 4.8)
    _answer(s, "run-c", "p3", "Engineers", "Not for me.", 1.2)
    s.db.close()
    rc, text, _ = _cli(capsys, "approve", first["id"], "--memory", mem, "--now", NOW)
    assert (rc, text) == (1, f"{first['id']}: stale\n")
    assert "scored below the run average" not in (mem / "MEMORY.md").read_text()  # nothing was applied

    assert _cli(capsys, "dream", "--backend", "mock", "--memory", mem, "--now", NOW, "--out", out, "--force")[0] == 0
    [second] = _waiting(mem)
    assert "2 of 3 runs" in second["payload"]["body"]
    rejected = spy(monkeypatch, guard, dream, "reject")
    rc, _, err = _cli(capsys, "reject", second["id"], "--memory", mem, "--reason", "   ")
    assert rc == 2 and "says why" in err
    rc, text, _ = _cli(capsys, "reject", second["id"], "--memory", mem, "--reason", "need a fourth run first")
    assert (rc, text) == (0, f"{second['id']}: rejected\n")
    rc, text, _ = _cli(capsys, "proposals", "--memory", mem, "--status", "rejected")
    assert rc == 0 and second["id"] in text and "owner: need a fourth run first" in text
    rc, _, err = _cli(capsys, "approve", second["id"], "--memory", mem, "--now", NOW)
    assert rc == 2 and "rejected" in err
    rc, _, err = _cli(capsys, "approve", "edit-n1-0000000000", "--memory", mem, "--now", NOW)
    assert rc == 2 and "no proposal" in err
    with pytest.raises(SystemExit):
        cli.main(["reject", second["id"], "--memory", str(mem)])  # --reason is required
    assert rejected == [True, True]
    assert_guarded(guard, runs=8)


# --- serve ----------------------------------------------------------------------------------------------------------

def _get(port: int, token: str) -> int:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {token}\r\n\r\n".encode())
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    return int(data.split(b" ", 2)[1])


def test_serve_runs_the_ui_inside_the_guard_until_stopped(tmp_path, capsys, guard, monkeypatch):
    made = []
    real = web.make_server

    def watched_make_server(*a, **k):
        srv = real(*a, **k)
        made.append((srv, in_cli_guard(guard)))
        return srv

    monkeypatch.setattr(web, "make_server", watched_make_server)
    result = {}
    t = threading.Thread(target=lambda: result.setdefault("rc", cli.main(["serve", "--out", str(tmp_path / "runs"),
                                                                           "--port", "0"])), daemon=True)
    t.start()
    deadline = time.monotonic() + 10
    while not made and time.monotonic() < deadline:
        time.sleep(0.02)
    srv, inside = made[0]
    token = srv.token_path.read_text().strip()
    assert _get(srv.port, token) == 200 and _get(srv.port, "wrong") == 401
    srv.shutdown()
    t.join(5)
    assert not t.is_alive() and result["rc"] == 0 and inside
    assert not srv.token_path.exists()
    out = capsys.readouterr()
    assert srv.url in out.out and token not in out.out + out.err
    assert_guarded(guard)


def test_serve_reports_a_busy_port_or_a_bad_port_in_one_line(tmp_path, capsys, guard):
    busy = socket.socket()
    busy.bind(("127.0.0.1", 0))
    busy.listen(1)
    try:
        rc, out, err = _cli(capsys, "serve", "--out", tmp_path / "runs", "--port", busy.getsockname()[1])
    finally:
        busy.close()
    assert rc == 2 and err.startswith("error:") and len(err.strip().splitlines()) == 1 and "Traceback" not in err
    assert not (tmp_path / "runs" / ".ui_token").exists()
    rc, _, err = _cli(capsys, "serve", "--out", tmp_path / "runs", "--port", "70000")
    assert rc == 2 and err.startswith("error:") and "70000" in err
    assert_guarded(guard, runs=2)


# --- run --local -----------------------------------------------------------------------------------------------------

class LocalModelServer:
    """A real OpenAI-compatible server on 127.0.0.1, as vLLM or Ollama would be; MockSim's worker writes answers."""

    def __init__(self, model: str = LOCAL_PIN):
        self.model, self.chats = model, []
        brain, outer = REAL_MOCKSIM(), self

        class Handler(http.server.BaseHTTPRequestHandler):
            disable_nagle_algorithm = True

            def log_message(self, *a):
                pass

            def _json(self, obj):
                data = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):  # GET /v1/models
                self._json({"object": "list", "data": [{"id": outer.model, "object": "model"}]})

            def do_POST(self):  # POST /v1/chat/completions
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                msgs = body["messages"]
                r = brain(g.Request(role="worker", model=body["model"],
                                    prompt=next(m["content"] for m in msgs if m["role"] == "user"),
                                    system=next((m["content"] for m in msgs if m["role"] == "system"), "")))
                outer.chats.append(body["model"])
                self._json({"model": body["model"], "object": "chat.completion",
                            "choices": [{"index": 0, "message": {"role": "assistant", "content": r.text},
                                         "finish_reason": "stop"}],
                            "usage": {"prompt_tokens": r.input_tokens, "completion_tokens": r.output_tokens}})

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            request_queue_size = 128  # a run sends several worker calls at once

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/v1"
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def test_run_local_sends_every_worker_call_to_the_loopback_server_and_the_rest_pinned(tmp_path, capsys, guard,
                                                                                    models):
    srv = LocalModelServer()
    try:
        rc, out, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path, "--per-segment", "2",
                            "--no-controls", "--local", f"{LOCAL_PIN}@{srv.url}")
    finally:
        srv.stop()
    assert rc in (0, 4), err
    rep = json.loads(_printed_path(out, "report:").with_name("report.json").read_text())
    worker = rep["cost"]["by_role"]["worker"]
    assert rep["backend"] == "mock+local" and rep["models"]["worker"] == LOCAL_PIN
    assert srv.chats == [LOCAL_PIN] * worker["calls"] and worker["local_calls"] == worker["calls"] > 0
    assert worker["usd"] == 0
    cloud = models.requests()
    assert cloud and "worker" not in {r.role for r in cloud}  # no persona call left for the cloud backend
    assert all(r.model == g.PINNED[r.role] for r in cloud) and all(inside for _, inside in models.calls)
    assert_guarded(guard)
    assert any(event == "socket.connect" for event, _ in guard[0]["log"].allowed)  # it did reach the local server


def test_run_local_stops_cleanly_on_a_down_or_non_loopback_server_and_refuses_memory(tmp_path, capsys, guard,
                                                                                     models):
    srv = LocalModelServer()
    down = srv.url
    srv.stop()
    rc, out, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path / "a", "--local",
                        f"{LOCAL_PIN}@{down}")
    assert rc == 5 and err.startswith("stopped:") and "unreachable" in err and out == ""
    rc, _, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path / "b", "--local",
                      f"{LOCAL_PIN}@{FOREIGN_URL}")
    assert rc == 5 and "non-loopback" in err
    assert guard[1]["log"].allowed == [] and guard[1]["log"].blocked == []  # refused before any socket or lookup
    srv = LocalModelServer()
    try:
        rc, _, err = _cli(capsys, "run", IDEA, "--backend", "mock", "--out", tmp_path / "c", "--memory",
                          tmp_path / "memory", "--local", f"{LOCAL_PIN}@{srv.url}")
    finally:
        srv.stop()
    assert rc == 2 and err.startswith("refused:") and "--memory" in err and srv.chats == []
    assert not (tmp_path / "memory").exists()
    assert models.calls == [] and not list(tmp_path.rglob("report.json"))
    assert_guarded(guard, runs=3)


# A planner reply cut off at its output cap on the claude CLI route (notes/slices/gateway-cli-cap.md): the CLI either
# gives up with an error naming the cap, or continues and returns only a tail. Either way the run cannot go on, and it
# stops as a model outcome (exit 5) that names the cap, not as an unexpected error (exit 6).
_CLI_GAVE_UP = json.dumps({"type": "result", "subtype": "success", "is_error": True, "stop_reason": "stop_sequence",
                           "num_turns": 4, "usage": {"input_tokens": 3, "output_tokens": 256},
                           "result": "API Error: Claude's response exceeded the 32000 output token maximum. To "
                                     "configure this behavior, set the CLAUDE_CODE_MAX_OUTPUT_TOKENS environment "
                                     "variable."})
_CLI_TAIL = json.dumps({"type": "result", "subtype": "success", "is_error": False, "stop_reason": "end_turn",
                        "num_turns": 3, "usage": {"input_tokens": 3, "output_tokens": 2}, "result": '"n": 3}]}'})


@pytest.mark.parametrize("reply", [_CLI_GAVE_UP, _CLI_TAIL], ids=["gave-up", "continued"])
def test_a_planner_reply_cut_off_at_its_output_cap_stops_the_run_and_names_the_cap(tmp_path, monkeypatch, capsys,
                                                                                   reply):
    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=reply, stderr="")
    monkeypatch.setattr(g.subprocess, "run", fake)
    rc = cli.main(["run", str(IDEA), "--backend", "claude-cli", "--spend-ok", "--out", str(tmp_path), "--budget-usd",
                   "1"])
    out = capsys.readouterr()
    text = out.out + out.err
    assert rc == 5 and len(calls) == 1, text
    assert "planner" in text and "cut off at its output cap" in text and "Traceback" not in text
