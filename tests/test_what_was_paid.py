"""What a cap is a cap on, and what a recording has cost over all the commands that added to it. Only the model is
scripted."""
import json
import re

import pytest

from ideasim import backtest as bt, cli, gateway as g
from test_backtest_readiness import RUST, _evaluate, _scorings, claude, real  # noqa: F401 (fixtures)
from test_recording_file import _another_run


def _total(path) -> tuple[int, float]:
    """The replies in a recording and their cost, worked out here from the raw file."""
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    return len(rows), sum(
        (r["input_tokens"] * g.PRICES[r["model"]].input + r["output_tokens"] * g.PRICES[r["model"]].output) / 10**6
        for r in rows)


def _said(err: str) -> list[tuple[int, float]]:
    return [(int(n), float(usd)) for n, usd in re.findall(r"holds (\d+) paid repl(?:y|ies), \$([\d.]+) in all", err)]


def _argv(rec, *more) -> tuple:
    return ("--split", "dev", "--predictors", "hybrid,base_rate", "--grounding", RUST, "--backend", f"record:{rec}",
            *more)


def test_the_cap_starts_again_with_each_command_and_every_one_says_so_and_the_total(tmp_path, capsys, claude, real):
    """Two commands under one cap paid for twice the cap, and nothing said so."""
    rec, seen = tmp_path / "r.jsonl", []
    cap = 0.01
    for _ in range(3):
        rc, _, err = _evaluate(capsys, real, *_argv(rec, "--budget-usd-total", cap))
        assert rc == 3 and "--budget-usd-total" in err and "this command alone" in err
        n, usd = _total(rec)
        assert _said(err) == [(n, pytest.approx(usd, abs=5e-5))]
        seen.append(usd)
    assert seen[0] <= cap < seen[2]
    rc, _, err = _evaluate(capsys, real, *_argv(rec))
    assert rc == 0 and _said(err) == [(_total(rec)[0], pytest.approx(_total(rec)[1], abs=5e-5))]


def test_a_reply_that_a_later_one_replaced_was_paid_for_too(tmp_path):
    req = g.Request("worker", g.PINNED["worker"], "a question")
    rec = g.RecordedBackend(tmp_path / "r.jsonl", fallback=lambda _: g.Reply("x", 100_000, 0))
    assert rec.paid() == (0, 0, 0)
    for n in (1, 2, 3):
        rec.ask(req)
        assert rec.paid() == g.RecordedBackend(rec.path).paid() == (n, n * g.PRICES[req.model].input / 10, 0)


def test_a_reply_whose_price_is_not_known_is_named_and_not_counted_as_free(tmp_path, capsys):
    rec = tmp_path / "r.jsonl"
    backend = g.RecordedBackend(rec, fallback=lambda _: g.Reply("x", 100_000, 0))
    backend.ask(g.Request("worker", g.PINNED["worker"], "a question"))
    backend.ask(g.Request("worker", "a-model-of-another-day", "a question"))
    with rec.open("a") as f:
        f.write(json.dumps({"key": "k", "text": "x", "input_tokens": 1, "output_tokens": 1}) + "\n")
    with cli.recording_held(f"record:{rec}", True):
        pass
    err = capsys.readouterr().err
    assert _said(err) == [(3, float(g.PRICES[g.PINNED["worker"]].input / 10))]
    assert "2 of them have no known price" in err


@pytest.mark.parametrize("spec", ["record", "recorded"])
def test_only_a_command_that_can_add_to_the_recording_says_what_it_cost(tmp_path, capsys, spec):
    rec = tmp_path / "r.jsonl"
    g.RecordedBackend(rec, fallback=lambda _: g.Reply("x", 10, 10)).ask(g.Request("worker", g.PINNED["worker"], "q"))
    with cli.recording_held(f"{spec}:{rec}", True):
        pass
    assert len(_said(capsys.readouterr().err)) == (spec == "record")


def test_a_command_that_breaks_says_it_once_and_one_that_is_refused_not_at_all(tmp_path, capsys):
    rec = tmp_path / "r.jsonl"
    with cli.recording_held(f"record:{rec}", True):
        pass
    assert capsys.readouterr().err == ""  # nothing paid yet, nothing to say
    g.RecordedBackend(rec, fallback=lambda _: g.Reply("x", 10, 10)).ask(g.Request("worker", g.PINNED["worker"], "q"))
    with pytest.raises(KeyboardInterrupt):
        with cli.recording_held(f"record:{rec}", True):
            raise KeyboardInterrupt
    assert len(_said(capsys.readouterr().err)) == 1
    with _another_run(rec):
        with pytest.raises(g.RecordingError), cli.recording_held(f"record:{rec}", True):
            pass
    assert _said(capsys.readouterr().err) == []
    with pytest.raises(ZeroDivisionError):  # a file that broke meanwhile hides no other error
        with cli.recording_held(f"record:{rec}", True):
            rec.write_text("not a reply\n")
            raise ZeroDivisionError


def test_the_total_is_in_no_results_file(tmp_path, capsys, claude, real):
    rec, texts = tmp_path / "r.jsonl", []
    for spec in (f"record:{rec}", f"recorded:{rec}"):
        rc, out, err = _evaluate(capsys, real, *_argv(rec), "--backend", spec)
        assert rc == 0, err
        d = cli.Path(re.search(r"metrics: (\S+)", out)[1]).parent
        texts.append([(d / n).read_bytes() for n in ("metrics.md", "metrics.json", "predictions.jsonl")])
        assert not any(b"in all, at" in t for t in texts[-1])
    assert texts[0][2] == texts[1][2]


def test_the_cap_on_one_item_names_its_flag(tmp_path, capsys, claude, real):
    rc, _, err = _evaluate(capsys, real, *_argv(tmp_path / "r.jsonl"), "--budget-usd", "0.0001")
    assert rc == 3 and re.search(r"budget \$0\.00 .*--budget-usd\b(?!-total)", err), err


@pytest.mark.parametrize("budget, spent", [(g.Budget(usd=1), 1), (g.Budget(usd=1), 0.9)])
def test_both_wordings_of_the_cap_name_the_flag(budget, spent):
    gw = g.Gateway(backend=lambda req: g.Reply("x", int(spent * 10**6 / g.PRICES[req.model].input), 0), budget=budget)
    gw.call("worker", "q")
    with pytest.raises(g.BudgetExceeded, match=r"--budget-usd\b(?!-total)"):
        gw.call("worker", "q2")


def test_the_probe_s_cap_names_its_own_flag(tmp_path, capsys, claude, real):
    items = bt.load_items(real / bt.ITEMS_NAME)
    with pytest.raises(g.BudgetExceeded, match=r"--budget-usd\b(?!-total)"):
        bt.leakage_probe(items, lambda req: g.Reply('{"knows_outcome": false}', 10**6, 10), budget_usd=0.5)


def test_the_help_says_the_total_cap_is_for_one_command(capsys):
    with pytest.raises(SystemExit):
        cli.main(["backtest", "evaluate", "--help"])
    words = " ".join(capsys.readouterr().out.split())
    assert re.search(r"--budget-usd-total BUDGET_USD_TOTAL .{0,40}this command alone", words), words
