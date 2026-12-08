import json
import subprocess

import pytest

from ideasim import gateway as g


def _gw(tmp_path, budget_usd=1.0, replies=None, **kw):
    backend = g.ScriptedBackend(replies or (lambda req: g.Reply(text="ok", input_tokens=1000, output_tokens=100)))
    return g.Gateway(backend=backend, budget=g.Budget(usd=budget_usd), log_path=tmp_path / "cost.jsonl", **kw)


def test_every_role_is_pinned_to_an_exact_model_id():
    assert g.PINNED["planner"] == "claude-opus-5-5"
    assert g.PINNED["worker"] == "claude-haiku-5-5"
    assert g.PINNED["judge"] == "claude-opus-5-5"
    assert g.PINNED["judge_b"] == "claude-sonnet-5-5"
    for role, model in g.PINNED.items():
        assert model in g.PRICES, role


def test_unknown_role_is_refused(tmp_path):
    with pytest.raises(g.GatewayError):
        _gw(tmp_path).call("intern", "hi")


def test_cost_is_computed_from_pinned_prices_and_logged_per_call(tmp_path):
    gw = _gw(tmp_path)
    gw.call("worker", "hello", run_id="r1")
    gw.call("planner", "plan", run_id="r1")
    rows = [json.loads(l) for l in (tmp_path / "cost.jsonl").read_text().splitlines()]
    assert [r["role"] for r in rows] == ["worker", "planner"]
    assert rows[0]["model"] == "claude-haiku-5-5"
    assert rows[0]["usd"] == pytest.approx(1000 * 0.10 / 1e6 + 100 * 0.50 / 1e6)
    assert rows[1]["usd"] == pytest.approx(1000 * 4 / 1e6 + 100 * 20 / 1e6)
    assert gw.spent_usd == pytest.approx(rows[0]["usd"] + rows[1]["usd"])
    assert gw.by_role()["planner"]["usd"] == pytest.approx(rows[1]["usd"])


def test_budget_stops_before_the_call_that_would_exceed_it(tmp_path):
    calls = []

    def reply(req):
        calls.append(req)
        return g.Reply(text="x", input_tokens=100_000, output_tokens=0)  # opus: $0.40 each

    gw = _gw(tmp_path, budget_usd=1.0, replies=reply)
    gw.call("planner", "a")
    gw.call("planner", "b")
    with pytest.raises(g.BudgetExceeded):
        gw.call("planner", "c")  # projected spend 1.2 > 1.0 using the last call's cost as estimate
    assert len(calls) == 2
    assert gw.spent_usd <= 1.0


def test_token_budget_also_enforced(tmp_path):
    gw = g.Gateway(
        backend=g.ScriptedBackend(lambda r: g.Reply(text="x", input_tokens=60, output_tokens=0)),
        budget=g.Budget(usd=100, tokens=100), log_path=tmp_path / "c.jsonl")
    gw.call("worker", "a")
    with pytest.raises(g.BudgetExceeded):
        gw.call("worker", "b")


def test_backend_receives_the_pinned_model_not_a_caller_choice(tmp_path):
    seen = []
    gw = _gw(tmp_path, replies=lambda req: seen.append(req.model) or g.Reply("ok", 1, 1))
    gw.call("worker", "x")
    assert seen == ["claude-haiku-5-5"]


def test_override_map_can_repin_a_role_but_only_to_a_known_model(tmp_path):
    gw = _gw(tmp_path, pins={"worker": "claude-opus-5-5"})
    assert gw.model_for("worker") == "claude-opus-5-5"
    with pytest.raises(g.GatewayError):
        _gw(tmp_path, pins={"worker": "gpt-5"})


def test_secrets_never_reach_the_cost_log(tmp_path):
    secret = "sk-ant-api03-" + "A" * 40
    gw = _gw(tmp_path, replies=lambda req: g.Reply(text=f"echo {secret}", input_tokens=1, output_tokens=1))
    gw.call("worker", f"prompt with {secret}")
    log = (tmp_path / "cost.jsonl").read_text()
    assert secret not in log
    assert "prompt with" not in log  # prompts are not logged at all, only hashes


def test_redact_masks_known_secret_shapes():
    s = "key sk-ant-api03-abcdefghijklmnopqrstuvwx and ghp_" + "b" * 36
    out = g.redact(s)
    assert "sk-ant" not in out and "ghp_" not in out


def test_env_file_is_read_without_exporting_to_os_environ(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text("ANTHROPIC_API_KEY=sk-ant-api03-zzzzzzzzzzzzzzzzzzzzzzzz\n# comment\nOTHER = 1\n")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    env = g.read_env_file(p)
    assert env["ANTHROPIC_API_KEY"].startswith("sk-ant")
    assert env["OTHER"] == "1"
    import os
    assert "ANTHROPIC_API_KEY" not in os.environ


def test_recorded_backend_replays_by_role_and_prompt_hash(tmp_path):
    rec = g.RecordedBackend(tmp_path / "rec.jsonl")
    req = g.Request(role="worker", model="claude-haiku-5-5", prompt="p", system="s", max_tokens=100)
    with pytest.raises(g.MissingRecording):
        rec(req)
    rec.record(req, g.Reply("hello", 3, 4))
    rec2 = g.RecordedBackend(tmp_path / "rec.jsonl")
    assert rec2(req).text == "hello"


def test_claude_cli_backend_builds_argv_without_secrets_and_parses_json(monkeypatch):
    captured = {}

    def fake_run(argv, input, capture_output, text, timeout, env):
        captured["argv"] = argv
        captured["input"] = input
        out = {"type": "result", "is_error": False, "result": "answer",
               "usage": {"input_tokens": 11, "output_tokens": 7}, "total_cost_usd": 0.001}
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(out), stderr="")

    monkeypatch.setattr(g.subprocess, "run", fake_run)
    b = g.ClaudeCLIBackend(binary="claude")
    r = b(g.Request(role="worker", model="claude-haiku-5-5", prompt="the prompt", system="sys", max_tokens=50))
    assert r.text == "answer" and r.input_tokens == 11 and r.output_tokens == 7
    argv = captured["argv"]
    assert argv[:2] == ["claude", "-p"]
    assert argv[argv.index("--model") + 1] == "claude-haiku-5-5"
    assert "--output-format" in argv and "json" in argv
    assert "the prompt" not in argv  # prompt goes on stdin, not argv
    assert captured["input"] == "the prompt"
    assert "--tools" in argv and argv[argv.index("--tools") + 1] == ""  # personas get no tools


def test_claude_cli_backend_raises_on_error_result(monkeypatch):
    def fake_run(argv, **kw):
        return subprocess.CompletedProcess(argv, 1, stdout=json.dumps({"is_error": True, "result": "limit"}), stderr="")

    monkeypatch.setattr(g.subprocess, "run", fake_run)
    with pytest.raises(g.GatewayError):
        g.ClaudeCLIBackend()(g.Request("worker", "claude-haiku-5-5", "p", "", 10))


def test_zero_budget_refuses_the_first_call(tmp_path):
    with pytest.raises(g.BudgetExceeded):
        _gw(tmp_path, budget_usd=0.0).call("worker", "x")
