import json
import subprocess
import sys
import unicodedata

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


def test_one_line_text_cannot_drive_the_owner_s_terminal_and_is_redacted_before_the_cut():
    # Model text printed on one line (a dream warning, a probe problem) could carry an escape sequence that clears the
    # screen, sets the clipboard (OSC 52) or reverses the text around it. Each control or bidi character shows as
    # U+FFFD.
    s = "a\r\n b\t\x1b[31mred\x1b[0m\x07 \x00\x7f\x9b \u202eevil\u2069 \x1b]52;c;aGk=\x07"
    assert g.one_line(s, 100) == ("a b \ufffd[31mred\ufffd[0m\ufffd \ufffd\ufffd\ufffd \ufffdevil\ufffd "
                                  "\ufffd]52;c;aGk=\ufffd")
    secret = "sk-ant-api03-" + "Q" * 40
    assert g.one_line("y" * 290 + secret, 300) == "y" * 290 + "[REDACTED]"  # redacted first, then cut
    assert g.one_line(7, 10) == "7" and g.one_line("plain words, unchanged", 300) == "plain words, unchanged"


KEPT = "\u00ad\u200c\u200d"  # soft hyphen, ZWNJ (Persian, Indic scripts), ZWJ (emoji sequences): harmless, needed
UNSAFE = [chr(c) for c in range(sys.maxunicode + 1)
          if unicodedata.category(chr(c)) in ("Cc", "Cf", "Cs") and chr(c) not in KEPT]


def test_one_line_shows_every_control_and_format_character_as_u_fffd_and_whitespace_as_one_space():
    # Cc holds C0, DEL and C1; Cf holds the bidi controls, zero-width characters, U+FEFF and the tag characters that
    # can hide text in a line the owner reviews.
    assert len(UNSAFE) > 200 and "\u202e" in UNSAFE and "\U000e0041" in UNSAFE and "\u200b" in UNSAFE
    for c in UNSAFE:
        assert g.one_line("a" + c + "b", 9) == ("a b" if c.isspace() else "a\ufffdb"), hex(ord(c))
    for c in "é中😀 -~\u00a0\u3000":  # printable text is kept (Unicode spaces collapse to one space)
        assert g.one_line("a" + c + "b", 9) == ("a b" if c.isspace() else "a" + c + "b")
    for c in KEPT:
        assert g.one_line("a" + c + "b", 9) == g.printable("a" + c + "b") == "a" + c + "b"
    assert g.one_line("Ugh \U0001F468\u200d\U0001F4BB, \u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645", 99) == \
        "Ugh \U0001F468\u200d\U0001F4BB, \u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645"


def test_a_lone_surrogate_from_a_json_escape_is_shown_as_u_fffd_so_printing_and_storing_it_cannot_fail():
    lone = json.loads('"a\\ud83db"')  # a model can write the escape; json gives back a lone surrogate
    assert g.one_line(lone, 9) == g.printable(lone) == "a\ufffdb"
    assert g.one_line_items([json.loads('"\\ud83d"'), "real"], 300, 5) == ["real"]
    g.one_line(lone, 9).encode("utf-8")  # raises UnicodeEncodeError if a surrogate is left


def test_a_lone_surrogate_a_model_writes_as_a_json_escape_is_u_fffd_once_decoded_and_a_valid_pair_is_kept():
    # Every reply parser decodes through plan.extract_json, and the --local taint through _json_objects: both must
    # give the same text, or the taint's fingerprints would miss what the run keeps.
    from ideasim import plan as plan_mod

    reply = '{"a": "x\\ud83d", "b": ["\\udc00y", 4, null], "\\ud800k": {"c": "\\ud83d\\ude00"}}'
    want = {"a": "x\ufffd", "b": ["\ufffdy", 4, None], "\ufffdk": {"c": "\U0001F600"}}
    assert plan_mod.extract_json(reply) == want
    assert plan_mod.extract_json("```json\n" + reply + "\n```") == want
    assert g._json_objects("say " + reply + " then {\"d\": \"\\udfff\"}") == [want, {"d": "\ufffd"}]


def test_a_lone_surrogate_in_a_prompt_or_a_reply_cannot_stop_a_call(tmp_path):
    # A cost row hashes the prompt, a file or a pipe encodes it: none of them takes a lone surrogate.
    sent = []

    def backend(req):
        sent.append(req)
        return g.Reply("an answer \ud83d with no pair", 3, 2)

    for gw in (g.Gateway(backend=backend, budget=g.Budget(usd=1), log_path=tmp_path / "plain.jsonl"),
               g.RoutedGateway(backend=backend, budget=g.Budget(usd=1), log_path=tmp_path / "routed.jsonl")):
        assert gw.call("judge", "the report \udc00 says", system="judge \ud800 rules") == \
            "an answer \ufffd with no pair"
        assert (sent[-1].prompt, sent[-1].system) == ("the report \ufffd says", "judge \ufffd rules")
    assert len((tmp_path / "plain.jsonl").read_text().splitlines()) == 1
    assert len((tmp_path / "routed.jsonl").read_text().splitlines()) == 1


def test_an_item_of_only_kept_format_characters_has_nothing_visible_and_is_skipped():
    assert g.one_line_items(["\u200d\u00ad\u200c", " \u200d ", "real"], 300, 5) == ["real"]


def test_printable_keeps_newlines_and_tabs_and_shows_every_other_control_and_format_character_as_u_fffd():
    assert g.printable("line one\r\n\tline two\rx\x1b[2J\u202ey\U000e0041\n") == \
        "line one\n\tline two\ufffdx\ufffd[2J\ufffdy\ufffd\n"  # CRLF is a newline; a lone CR is not
    for c in UNSAFE:
        assert g.printable("a" + c + "b") == ("a" + c + "b" if c in "\n\t" else "a\ufffdb"), hex(ord(c))
    assert g.printable("# Report\n\n| a | b |\n") == "# Report\n\n| a | b |\n"


@pytest.mark.parametrize("value,want", [
    (None, []), (False, []), (0, []), ("", []), ([], []), ({}, []), (" \n", []),
    ("One problem,\n stated as a string.", ["One problem, stated as a string."]),
    ({"q": "é", "n": 4}, ['{"q": "é", "n": 4}']),                             # another shape: its JSON, one line
    (True, ["true"]),
    ([None, {"note": 4}, 7, "a\nb", "", " "], ['{"note": 4}', "7", "a b"]),  # null and blank items are skipped
    (["\x1b", "\x07\x1b", "\u202e \u200b", "real"], ["real"]),              # so is an item with nothing visible
    (["x\x1b[2Jy"], ["x\ufffd[2Jy"]),
])
def test_one_line_items_reads_a_model_s_list_of_one_line_items_in_any_shape(value, want):
    assert g.one_line_items(value, 300, 5) == want


def test_one_line_items_caps_count_and_length_with_the_prefix_inside_the_cut_and_redacts_first():
    secret = "sk-ant-api03-" + "Q" * 40
    got = g.one_line_items(["", "y" * 280 + secret, "two", "three", "four"], 300, 3, prefix="P: ")
    assert got == [("P: " + "y" * 280 + "[REDACTED]")[:300], "P: two", "P: three"]
    assert all(len(x) <= 300 for x in got)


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
    started = []

    def fake_run(argv, **kw):
        started.append(argv)
        return subprocess.CompletedProcess(argv, 1, stdout=json.dumps({"is_error": True, "result": "limit"}), stderr="")

    monkeypatch.setattr(g.subprocess, "run", fake_run)
    # A system prompt is given: an empty one is refused before the CLI starts, which would not test this path.
    with pytest.raises(g.GatewayError, match="claude CLI error"):
        g.ClaudeCLIBackend()(g.Request("worker", "claude-haiku-5-5", "p", "sys", 10))
    assert len(started) == 1


def test_zero_budget_refuses_the_first_call(tmp_path):
    with pytest.raises(g.BudgetExceeded):
        _gw(tmp_path, budget_usd=0.0).call("worker", "x")


# --- billing classes: uncached input, cache reads, cache writes (5-minute or 1-hour TTL), output --------------------

# USD per million tokens, per class: (uncached input, output, cache read, cache write 5 min, cache write 1 h). The list
# rates from the claude-api skill bundled with CLI 2.1.339: shared/models.md gives input, output and the cache-read rate
# per model (Fable 5.2 its cache writes too); shared/prompt-caching.md "Economics" gives reads at ~0.1x base input where
# models.md names none (Haiku 5.5) and writes at 1.25x (5 min) or 2x (1 h) base input.
LIST_RATES = {"claude-opus-5-5": (4, 20, 0.20, 5, 8), "claude-sonnet-5-5": (2, 10, 0.10, 2.5, 4),
              "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125, 0.20), "claude-fable-5-2": (8, 40, 0.20, 10, 16)}


def test_each_billing_class_is_priced_at_its_list_rate_for_every_pinned_model():
    n = 100_000  # Haiku 5.5's base rates hold up to 100K prompt tokens; a tenth of a million keeps every model there
    assert set(g.PINNED.values()) <= set(LIST_RATES)
    for model, (inp, out, read, w5, w1) in LIST_RATES.items():
        # cost(model, all input tokens, output tokens, cache_read=..., cache_write=..., cache_write_1h=...)
        assert g.Gateway.cost(model, n, 0) == pytest.approx(inp / 10), model
        assert g.Gateway.cost(model, 0, n) == pytest.approx(out / 10), model
        assert g.Gateway.cost(model, n, 0, cache_read=n) == pytest.approx(read / 10), model
        assert g.Gateway.cost(model, n, 0, cache_write=n) == pytest.approx(w5 / 10), model
        assert g.Gateway.cost(model, n, 0, cache_write=n, cache_write_1h=n) == pytest.approx(w1 / 10), model
        mixed = g.Gateway.cost(model, n, n, cache_read=n // 2, cache_write=n // 4, cache_write_1h=n // 10)
        assert mixed == pytest.approx((n // 4 * inp + n * out + n // 2 * read + (n // 4 - n // 10) * w5
                                       + n // 10 * w1) / 1e6), model
    assert g.Gateway.cost("local", n, n, cache_read=n // 2) == 0.0


def test_haiku_prompts_over_100k_tokens_are_priced_at_its_long_prompt_rates():
    # models.md: Haiku 5.5 is $0.10 / $0.50 per million when the prompt is 100K tokens or fewer, $0.50 / $2.50 above;
    # cache reads and writes keep their multiples of the input rate. The prompt counts every input class.
    h = "claude-haiku-5-5"
    assert g.Gateway.cost(h, 100_000, 1_000) == pytest.approx((100_000 * 0.10 + 1_000 * 0.50) / 1e6)
    assert g.Gateway.cost(h, 100_001, 1_000) == pytest.approx((100_001 * 0.50 + 1_000 * 2.50) / 1e6)
    assert g.Gateway.cost(h, 200_000, 0, cache_read=150_000, cache_write=40_000, cache_write_1h=40_000) == \
        pytest.approx((10_000 * 0.50 + 150_000 * 0.05 + 40_000 * 1.00) / 1e6)
    assert g.Gateway.cost("claude-opus-5-5", 200_000, 0) == pytest.approx(200_000 * 4 / 1e6)  # no tier on Opus


def test_a_reply_is_priced_by_its_own_billing_classes():
    r = g.Reply("ok", 35_120, 800, cache_read_tokens=30_000, cache_write_tokens=5_000, cache_write_1h_tokens=1_000)
    assert g.Gateway.reply_cost("claude-opus-5-5", r) == pytest.approx(
        (120 * 4 + 30_000 * 0.20 + 4_000 * 5 + 1_000 * 8 + 800 * 20) / 1e6)
    assert g.Gateway.reply_cost("claude-opus-5-5", g.Reply("ok", 1000, 100)) == g.Gateway.cost("claude-opus-5-5", 1000, 100)


def test_lone_surrogates_are_replaced_at_any_depth_and_a_reply_deeper_than_the_cap_is_not_json():
    # The walk has no depth limit. Every reply parser reads a reply nested deeper than MAX_JSON_DEPTH as not JSON:
    # json's own limit moves with the call stack on Python 3.11, so two parsers of one reply could disagree near it.
    from ideasim import plan as plan_mod

    x = g.no_lone_surrogates(json.loads("[" * 5000 + '"\\ud83d"' + "]" * 5000))
    for _ in range(5000):
        x = x[0]
    assert x == "\ufffd"
    for depth in (3000, 100000):
        reply = '{"q_intent": 4, "extra": ' + "[" * depth + '"\\udc00"' + "]" * depth + "}"
        with pytest.raises(plan_mod.PlanError):
            plan_mod.extract_json(reply)
        assert g._json_objects(reply) == []


def test_a_surrogate_pair_held_as_two_code_points_is_joined_and_only_a_lone_one_becomes_u_fffd():
    pair = chr(0xD83D) + chr(0xDE00)  # how a decoder that passes surrogates through gives an emoji sent as CESU-8
    assert g.no_lone_surrogates("a" + pair + "b") == "a\U0001F600b"
    assert g.no_lone_surrogates(chr(0xDE00) + chr(0xD83D)) == "��"  # the wrong order is no pair
    assert g.no_lone_surrogates(chr(0xD83D) + pair) == "�\U0001F600"
    assert g.no_lone_surrogates({"k" + pair: [pair]}) == {"k\U0001F600": ["\U0001F600"]}
    plain = "plain \U0001F600 text"
    assert g.no_lone_surrogates(plain) is plain


def test_a_lone_surrogate_in_a_system_prompt_cannot_stop_a_call_with_several_routes():
    sent = []

    def backend(req):
        sent.append(req)
        return g.Reply("ok", 1, 1)

    routes = {"judge": [g.Route(backend, "claude-haiku-5-5"), g.Route(backend, "claude-sonnet-5-5")]}
    gw = g.RoutedGateway(backend=backend, budget=g.Budget(usd=1), routes=routes)
    assert gw.call("judge", "p", system="judge rules " + chr(0xD800)) == "ok"
    assert sent[-1].system == "judge rules �"
    assert sent[-1].model == gw.route_for("judge", "judge rules �").model  # routed by the text it sent


def test_a_reply_nested_deeper_than_json_reads_is_scanned_once_not_once_per_brace():
    # Retrying from every "{" inside it cost about 10,000 levels per retry: seconds per --local worker reply.
    import time

    deep = '{"a":' * 40000
    t = time.perf_counter()
    assert g._json_objects(deep) == []
    taint = g.PersonaTaint()
    taint.add_answer(deep)
    assert time.perf_counter() - t < 3.0  # about 21 s when it retried
    assert taint.scrub("cloud " + deep)[1] == 1  # the whole reply is still fingerprinted


def test_a_reply_json_cannot_read_for_any_reason_is_not_json_to_every_parser():
    # A number over 4,300 digits makes json raise a plain ValueError (Python's integer-conversion limit).
    from ideasim import backtest as bt
    from ideasim import plan as plan_mod

    reply = '{"q_intent": "yes", "big": 1' + "0" * 5000 + "}"
    with pytest.raises(plan_mod.PlanError):
        plan_mod.extract_json(reply)
    assert bt.parse_probe('{"knows": false, "outcome": "unknown", "evidence": "", "n": 1' + "0" * 5000 + "}") is None



def test_every_reply_parser_reads_up_to_max_json_depth_and_none_reads_deeper():
    from ideasim import plan as plan_mod

    n = g.MAX_JSON_DEPTH
    assert n + 300 < sys.getrecursionlimit()  # far from json's own limit, wherever the call stack stands

    def reply(levels):  # the object is one level; its value adds the rest
        return '{"q_intent": "yes", "pad": ' + "[" * (levels - 1) + "]" * (levels - 1) + "}"

    closers = 'say {"a": "' + "]" * 3 + '"} then '  # brackets inside an earlier string close nothing
    for text in (reply(n), "```json\n" + reply(n) + "\n```", closers + "```json\n" + reply(n) + "\n```"):
        assert plan_mod.extract_json(text)["q_intent"] == "yes"
    assert g._json_objects(reply(n))[0]["q_intent"] == "yes"
    assert g._json_objects(closers + reply(n))[1]["q_intent"] == "yes"
    assert g._json_objects('{"a": 1} ' + "[" * (n + 1) + "]" * (n + 1)) == [{"a": 1}]  # depth is the value's own
    for text in (reply(n + 1), "```json\n" + reply(n + 1) + "\n```"):
        with pytest.raises(plan_mod.PlanError):
            plan_mod.extract_json(text)
        assert g._json_objects(text) == []
    deep_in_a_string = '{"q_intent": "' + "[" * 500 + '"}'  # brackets inside a string are not nesting
    assert plan_mod.extract_json(deep_in_a_string)["q_intent"] == "[" * 500


def test_the_taint_fingerprints_the_object_a_parser_keeps_whatever_comes_before_it():
    # The scan is only a backstop: whatever precedes the fenced object, add_answer fingerprints what a parser keeps.
    from ideasim import plan as plan_mod

    for prefix in ('{"x": ' + "[" * 3000, '{"a": "', 'noise {"b": 1} ', ""):
        reply = prefix + '\n```json\n{"q_intent": "Nah.", "q_objection": "Dear!"}\n```'
        kept = plan_mod.extract_json(reply)
        taint = g.PersonaTaint()
        taint.add_answer(reply)
        for v in kept.values():
            assert taint.scrub(json.dumps({"text": v}))[1] == 1, (prefix[:8], v)
