"""--local: persona workers on an OpenAI-compatible server on this machine (SPEC 4.1 item 4, SPEC 4.4).

Everything runs for real: a stdlib HTTP server on 127.0.0.1 speaks the OpenAI chat-completions protocol, the egress
guard watches every socket, and full runs go through it. Only the model "brains" are mocks (MockSim), as the
playbook allows. The non-local backend is MockSim behind a recorder, so a test can read exactly what would have left
the machine, and the leak oracle below is computed from the local server's own log, not from the gateway's state.
"""
import hashlib
import http.server
import json
import re
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from ideasim import egress, gateway as g, plan as plan_mod, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
PIN = "qwen3-8b-instruct"
PIN_B = "llama-3.1-8b-instruct"
FOREIGN = "203.0.113.7"  # TEST-NET-3: never routable


class FakeOpenAI:
    """A real OpenAI-compatible server on 127.0.0.1. Its answers come from MockSim's worker (the only mock)."""

    def __init__(self, models=(PIN,), brain=None):
        self.models = list(models)
        self.brain = brain or sim.MockSim()
        self.log: list[dict] = []
        self.mode: dict = {}
        self.release = threading.Event()
        self._lock = threading.Lock()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            disable_nagle_algorithm = True  # one small write per reply; no delayed-ACK stalls

            def log_message(self, *a):
                pass

            def _send(self, code, obj=None, raw=None, headers=()):
                data = raw if raw is not None else json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                outer._record("GET", self.path, dict(self.headers), None)
                if "redirect" in outer.mode:
                    return self._send(outer.mode.get("redirect_code", 307), {},
                                      headers=[("Location", outer.mode["redirect"])])
                if self.path == "/v1/models":
                    return self._send(200, {"object": "list",
                                            "data": [{"id": m, "object": "model"} for m in outer.models]})
                self._send(404, {"error": {"message": "not found"}})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                entry = outer._record("POST", self.path, dict(self.headers), body)
                self._send(*outer._answer(self.path, body, entry))

        class Server(http.server.ThreadingHTTPServer):
            request_queue_size = 128  # socketserver's default of 5 drops SYNs under 8 concurrent workers

            def handle_error(self, request, client_address):
                if not isinstance(sys.exc_info()[1], ConnectionError):  # a client that timed out and hung up is fine
                    super().handle_error(request, client_address)

        self.httpd = Server(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/v1"
        threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    def _record(self, method, path, headers, body):
        entry = {"method": method, "path": path, "headers": headers, "body": body}
        with self._lock:
            self.log.append(entry)
        return entry

    def _answer(self, path, body, entry):
        m = self.mode
        if "sleep" in m:
            self.release.wait(m["sleep"])
        if "status" in m:
            return m["status"], {"error": {"message": m.get("message", "boom")}}, None, ()
        if "redirect" in m:
            return m.get("redirect_code", 307), {}, None, [("Location", m["redirect"])]
        if m.get("garbage"):
            return 200, None, b"<html>not json</html>", ()
        if path != "/v1/chat/completions":
            return 404, {"error": {"message": "no such route"}}, None, ()
        msgs = body["messages"]
        system = next((x["content"] for x in msgs if x["role"] == "system"), "")
        prompt = next(x["content"] for x in msgs if x["role"] == "user")
        r = self.brain(g.Request(role="worker", model=body["model"], prompt=prompt, system=system,
                                 max_tokens=body.get("max_tokens", 0)))
        text = m.get("prefix", "") + r.text + m.get("pad", "")
        out = {"id": "cmpl-test", "object": "chat.completion", "model": m.get("served_as", body["model"]),
               "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
               "usage": {"prompt_tokens": r.input_tokens, "completion_tokens": r.output_tokens,
                         "total_tokens": r.input_tokens + r.output_tokens}}
        if m.get("no_usage"):
            del out["usage"]
        entry["reply"], entry["usage"] = text, out.get("usage")
        return 200, out, None, ()

    def chats(self) -> list[dict]:
        return [e for e in self.log if e["path"] == "/v1/chat/completions"]

    def stop(self):
        self.release.set()
        self.httpd.shutdown()
        self.httpd.server_close()


class Cloud:
    """The non-local backend: MockSim behind a recorder, so tests see exactly what would have left the machine."""

    def __init__(self, inner=None):
        self.inner = inner or sim.MockSim()
        self.requests: list[g.Request] = []
        self._lock = threading.Lock()

    def __call__(self, req):
        with self._lock:
            self.requests.append(req)
        return self.inner(req)


@pytest.fixture
def server():
    s = FakeOpenAI()
    yield s
    s.stop()


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _req(prompt="Would you buy it?", system="PROFILE_JSON: {\"id\": \"p1\"}", model=PIN, max_tokens=64):
    return g.Request(role="worker", model=model, prompt=prompt, system=system, max_tokens=max_tokens)


def _loopback(host: str) -> bool:
    return host == "localhost" or g.is_loopback_ip(host)


# ---------------------------------------------------------------------------------------------- base URL policy

@pytest.mark.parametrize("url,base", [
    ("http://127.0.0.1:8000", "http://127.0.0.1:8000/v1"),
    ("http://127.0.0.1:8000/", "http://127.0.0.1:8000/v1"),
    ("http://localhost:11434/v1", "http://localhost:11434/v1"),
    ("http://LOCALHOST:11434/v1/", "http://localhost:11434/v1"),
    ("http://[::1]:8000/v1/", "http://[::1]:8000/v1"),
    ("http://127.9.9.9:9000/v1", "http://127.9.9.9:9000/v1"),
])
def test_loopback_base_urls_are_accepted_and_normalised(url, base):
    assert g.loopback_base_url(url)[0] == base


@pytest.mark.parametrize("url", [
    "http://10.0.0.5:8000/v1", "http://192.168.1.20:11434", "http://0.0.0.0:8000/v1", "http://example.com/v1",
    "https://api.openai.com/v1", "https://127.0.0.1:8000/v1", "http://127.0.0.1.nip.io:8000/v1",
    "http://localhost.evil.example:8000/v1", "http://localhost.:8000/v1", "http://2130706433:8000/v1",
    "http://0177.0.0.1:8000/v1", "http://127.1:8000/v1", "http://[::ffff:10.0.0.1]:8000/v1",
    "http://[fe80::1]:8000/v1", "http://user:pw@127.0.0.1:8000/v1", "http://127.0.0.1:8000/v1?x=1",
    "http://127.0.0.1:8000/v1#frag", "http://127.0.0.1:99999/v1", "http://127.0.0.1:8000/other",
    "ftp://127.0.0.1/v1", "file:///etc/passwd", "127.0.0.1:8000", "", "http://127.0.0.1\n.evil.example:8000/v1",
    "http://:8000/v1",
])
def test_non_loopback_base_urls_are_refused_without_touching_the_network(url):
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        with pytest.raises(g.NotLoopback):
            g.LocalBackend(url, PIN)
    assert log.allowed == [] and log.blocked == []


def test_not_loopback_is_a_gateway_error():
    assert issubclass(g.NotLoopback, g.GatewayError)


@pytest.mark.parametrize("host,ok", [
    ("127.0.0.1", True), ("127.200.1.1", True), ("::1", True), ("::ffff:127.0.0.1", True), ("10.0.0.1", False),
    ("0.0.0.0", False), ("::", False), ("8.8.8.8", False), ("localhost", False), ("example.com", False), ("", False),
])
def test_peer_address_predicate_accepts_only_loopback_ip_literals(host, ok):
    assert g.is_loopback_ip(host) is ok


# ---------------------------------------------------------------------------------------------- model pins

@pytest.mark.parametrize("model", ["", "local", "claude-haiku-5-5", "claude-opus-5-5", "Claude-local-copy",
                                   "qwen 7b", "qwen\n", "x" * 300, None])
def test_the_local_model_id_must_be_explicit_and_cannot_pose_as_a_cloud_pin(model):
    with pytest.raises(g.GatewayError):
        g.LocalBackend("http://127.0.0.1:8000/v1", model)


@pytest.mark.parametrize("model", ["qwen3:8b", "Qwen/Qwen2.5-7B-Instruct", "llama-3.1-8b-instruct-q4_K_M",
                                   "mistral-small3.2:24b"])
def test_real_world_local_model_ids_are_accepted(model):
    assert g.LocalBackend("http://127.0.0.1:8000/v1", model).model == model


def test_parse_local_reads_model_at_url():
    b = g.parse_local("qwen3:8b@http://127.0.0.1:11434/v1", timeout=5)
    assert (b.model, b.base_url, b.timeout) == ("qwen3:8b", "http://127.0.0.1:11434/v1", 5)
    for bad in ("qwen3:8b", "@http://127.0.0.1:1/v1", "qwen3:8b@", "qwen3:8b@http://10.0.0.1:1/v1"):
        with pytest.raises(g.GatewayError):
            g.parse_local(bad)


# ---------------------------------------------------------------------------------------------- the HTTP backend

def test_round_trip_sends_the_pinned_model_and_records_tokens_from_usage(server):
    b = g.LocalBackend(server.url, PIN)
    req = _req(system="PROFILE_JSON: {\"id\": \"p1\", \"traits\": {}}\n",
               prompt="Here is an offer.\n<offer>\nA cheap, simple app.\n</offer>\n\nQuestions:\n1. [q_intent] Buy?")
    r = b(req)
    (e,) = server.chats()
    assert e["method"] == "POST"
    assert e["body"]["model"] == PIN
    assert e["body"]["messages"] == [{"role": "system", "content": req.system}, {"role": "user", "content": req.prompt}]
    assert e["body"]["max_tokens"] == req.max_tokens and e["body"]["stream"] is False
    assert r.text == e["reply"]
    assert (r.input_tokens, r.output_tokens) == (e["usage"]["prompt_tokens"], e["usage"]["completion_tokens"])
    assert r.input_tokens > 0 and r.output_tokens > 0


def test_no_system_message_is_sent_when_there_is_no_system_prompt(server):
    server.brain = lambda req: g.Reply("fine", 3, 1)
    g.LocalBackend(server.url, PIN)(_req(system=""))
    assert [m["role"] for m in server.chats()[0]["body"]["messages"]] == ["user"]


def test_a_request_pinned_to_another_model_is_refused_before_any_network(server):
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        with pytest.raises(g.GatewayError, match="pin"):
            g.LocalBackend(server.url, PIN)(_req(model=PIN_B))
    assert server.log == [] and log.allowed == []


def test_a_reply_from_another_model_is_refused_unless_strictness_is_off(server):
    server.mode["served_as"] = "gpt-3.5-turbo"
    with pytest.raises(g.GatewayError, match="gpt-3.5-turbo"):
        g.LocalBackend(server.url, PIN)(_req())
    assert g.LocalBackend(server.url, PIN, strict_model=False)(_req()).text


def test_a_reply_without_usage_is_an_error_not_a_silent_zero(server):
    server.mode["no_usage"] = True
    with pytest.raises(g.GatewayError, match="usage"):
        g.LocalBackend(server.url, PIN)(_req())


def test_a_leading_think_block_is_stripped(server):
    server.brain = lambda req: g.Reply('{"q_intent": "Yes."}', 5, 5)
    server.mode["prefix"] = "<think>\nmaybe {\"q_intent\": \"No.\"} hmm\n</think>\n\n"
    assert g.LocalBackend(server.url, PIN)(_req()).text == '{"q_intent": "Yes."}'


def test_a_down_server_fails_fast_and_cleanly():
    port = _free_port()
    b = g.LocalBackend(f"http://127.0.0.1:{port}/v1", PIN)
    t = time.monotonic()
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        with pytest.raises(g.GatewayError, match="unreachable") as ei:
            b(_req(prompt="secret persona words about my savings"))
    assert time.monotonic() - t < 2
    assert "secret persona words" not in str(ei.value)
    assert log.blocked == [] and all(_loopback(h) for _, h in log.allowed)


def test_a_hung_server_times_out(server):
    server.mode["sleep"] = 10
    t = time.monotonic()
    with pytest.raises(g.GatewayError):
        g.LocalBackend(server.url, PIN, timeout=0.3)(_req())
    assert time.monotonic() - t < 3


def test_http_errors_fail_cleanly_and_secrets_in_the_error_are_masked(server):
    key = "sk-local-" + "k" * 24
    server.mode.update(status=401, message=f"bad key {key} and sk-ant-api03-{'A' * 30}")
    with pytest.raises(g.GatewayError, match="401") as ei:
        g.LocalBackend(server.url, PIN, api_key=key)(_req())
    assert key not in str(ei.value) and "sk-ant-api03" not in str(ei.value)


def test_non_json_replies_fail_cleanly(server):
    server.mode["garbage"] = True
    with pytest.raises(g.GatewayError, match="JSON"):
        g.LocalBackend(server.url, PIN)(_req())


def test_an_oversized_reply_is_refused(server):
    server.mode["pad"] = " " * 20_000
    with pytest.raises(g.GatewayError, match="bytes"):
        g.LocalBackend(server.url, PIN, max_response_bytes=4_000)(_req())


def test_redirects_are_never_followed(server):
    server.mode["redirect"] = f"http://{FOREIGN}/v1/chat/completions"
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        with pytest.raises(g.GatewayError, match="307"):
            g.LocalBackend(server.url, PIN)(_req())
    assert len(server.log) == 1
    assert log.blocked == [] and all(_loopback(h) for _, h in log.allowed)


@pytest.mark.parametrize("code", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("call", ["chat", "preflight"])
def test_no_redirect_is_followed_by_a_chat_call_or_the_preflight(server, code, call):
    """urllib's own redirect handler would follow 301, 302 and 303 for a POST (as a GET carrying the key) and every
    code for a GET, so each code is tried on both paths. The Location is a second loopback server, so a follow
    would be seen there rather than lost."""
    target = FakeOpenAI()
    try:
        server.mode.update(redirect=target.url + ("/chat/completions" if call == "chat" else "/models"),
                           redirect_code=code)
        b = g.LocalBackend(server.url, PIN, api_key="sk-local-" + "r" * 24)
        with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
            with pytest.raises(g.GatewayError, match=f"HTTP {code}"):
                b(_req()) if call == "chat" else b.preflight()
        assert target.log == []
        assert [e["method"] for e in server.log] == ["POST" if call == "chat" else "GET"]
        assert log.blocked == [] and all(_loopback(h) for _, h in log.allowed)
    finally:
        target.stop()


def _resolve_localhost_to(monkeypatch, addresses):
    """A resolver (DNS, /etc/hosts) that maps "localhost" to `addresses`; any other name resolves as usual."""
    real = socket.getaddrinfo

    def fake(host, port, *a, **k):
        if host == "localhost":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in addresses]
        return real(host, port, *a, **k)
    monkeypatch.setattr(socket, "getaddrinfo", fake)


@pytest.mark.parametrize("call", ["chat", "preflight"])
def test_a_name_that_resolves_off_this_machine_gets_no_connection_at_all(server, monkeypatch, call):
    """The URL policy accepts "localhost", so the resolver decides where it goes. If it says elsewhere, no socket may
    even try to connect there (no TCP handshake, no byte): the egress guard records every connect attempt."""
    _resolve_localhost_to(monkeypatch, [FOREIGN, "10.0.0.5"])
    b = g.LocalBackend(f"http://localhost:{server.port}/v1", PIN, timeout=2)
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        with pytest.raises(g.NotLoopback, match=FOREIGN):
            b(_req(prompt="secret persona words")) if call == "chat" else b.preflight()
    assert [h for ev, h in log.allowed + log.blocked if ev == "socket.connect"] == []
    assert server.log == []


def test_only_the_loopback_addresses_a_name_resolves_to_are_connected(server, monkeypatch):
    _resolve_localhost_to(monkeypatch, [FOREIGN, "127.0.0.1"])
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        assert g.LocalBackend(f"http://localhost:{server.port}/v1", PIN)(_req()).text
    assert [h for ev, h in log.allowed + log.blocked if ev == "socket.connect"] == ["127.0.0.1"]
    assert log.blocked == [] and len(server.chats()) == 1


def test_each_connection_still_raises_the_standard_http_client_audit_event(server, monkeypatch):
    """The loopback connect replaces http.client's own, so it must raise the audit event http.client raises (PEP
    578): a hook that watches HTTP connections still sees each one, with its host and port."""
    seen, real = [], sys.audit

    def spy(event, *args):
        if event == "http.client.connect":
            seen.append(args[1:])
        return real(event, *args)
    monkeypatch.setattr(sys, "audit", spy)
    b = g.LocalBackend(server.url, PIN)
    b(_req())
    b.preflight()
    assert seen == [("127.0.0.1", server.port)] * 2


def test_environment_proxies_are_ignored(server, monkeypatch):
    for k in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(k, raising=False)
    for k in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
        monkeypatch.setenv(k, f"http://{FOREIGN}:3128")
    # positive control: default urllib would send this request through the proxy
    assert urllib.request.getproxies()["http"] == f"http://{FOREIGN}:3128"
    assert not urllib.request.proxy_bypass("127.0.0.1")
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        assert g.LocalBackend(server.url, PIN)(_req()).text
    assert len(server.chats()) == 1
    assert log.blocked == [] and all(_loopback(h) for _, h in log.allowed)


def test_the_api_key_is_sent_as_a_bearer_header_and_never_shown(server):
    key = "sk-local-" + "z" * 24
    b = g.LocalBackend(server.url, PIN, api_key=key)
    b(_req())
    assert server.chats()[0]["headers"]["Authorization"] == f"Bearer {key}"
    assert key not in repr(b) and key not in str(b)


def test_preflight_checks_the_server_is_up_and_serves_the_pinned_model(server):
    g.LocalBackend(server.url, PIN).preflight()
    with pytest.raises(g.GatewayError, match="does not serve"):
        g.LocalBackend(server.url, PIN_B).preflight()
    with pytest.raises(g.GatewayError, match="unreachable"):
        g.LocalBackend(f"http://127.0.0.1:{_free_port()}/v1", PIN).preflight()
    assert server.chats() == []  # preflight never sends a prompt


# ---------------------------------------------------------------------------------------------- persona taint

def test_taint_scrubs_answers_raw_json_escaped_and_sentence_by_sentence():
    t = g.PersonaTaint()
    t.add_answer(json.dumps({"q_intent": "Yes, I’d pay for it right away. It saves me hours every week.",
                             "q_objection": "Too pricey for me – I’d wait for a sale."}))
    for text in ['quote: "Too pricey for me – I’d wait for a sale." end',
                 json.dumps({"text": "Too pricey for me – I’d wait for a sale."}),
                 "first sentence only: It saves me hours every week.",
                 json.dumps({"text": "It saves me hours every week."}, ensure_ascii=False)]:
        out, n = t.scrub(text)
        assert n >= 1 and g.PersonaTaint.MARK in out
        assert "pricey" not in out and "saves me hours" not in out


def test_taint_leaves_unrelated_and_short_text_alone():
    t = g.PersonaTaint()
    t.add_answer('{"q_intent": "Yes.", "q_objection": "Price is a real worry for my family budget."}')
    text = "# Report\nYes. Offers ranked by mean purchase intent.\n"
    assert t.scrub(text) == (text, 0)


def test_taint_whole_and_lines_do_not_split_shared_offer_text():
    t = g.PersonaTaint()
    offer = "Pocket Bookkeeper is a simple app that categorises receipts automatically."
    t.add_whole(f"Here is an offer.\n<offer>\n{offer}\n</offer>")
    t.add_lines('You are a real person.\nPROFILE_JSON: {"id": "p17", "traits": {"price_sensitivity": "high"}}\n')
    assert t.scrub(f"# Idea Sim report\n{offer}\n") == (f"# Idea Sim report\n{offer}\n", 0)
    out, n = t.scrub('debug: PROFILE_JSON: {"id": "p17", "traits": {"price_sensitivity": "high"}}')
    assert n == 1 and "p17" not in out


def _quoted_forms(value: str) -> set[str]:
    """Every way a builder can quote a whole answer: "v" raw, as JSON (ASCII or not), and each of those JSON-escaped
    once more (text that already held quotes, json.dumps'd again)."""
    base = {'"' + value + '"', json.dumps(value), json.dumps(value, ensure_ascii=False)}
    return base | {json.dumps(b)[1:-1] for b in base} | {json.dumps(b, ensure_ascii=False)[1:-1] for b in base}


def test_taint_scrubs_whole_answers_of_any_length_where_they_are_quoted():
    t = g.PersonaTaint()
    t.add_answer(json.dumps({"q_intent": 4, "q_objection": "Costs too much!", "q_current": "Sí, ¡ya!",
                             "q_a": 'Say "no".', "q_b": None, "q_c": ["Ledgr"], "q_d": " Meh "}))
    kept = ["4", "Costs too much!", "Sí, ¡ya!", 'Say "no".', "None", "['Ledgr']", " Meh "]  # as run.py keeps them
    md = "".join(f'- "{v.strip()}" (3 personas, e.g. p1)\n' for v in kept)  # report.md's objection quotes
    lines = "\n".join(json.dumps({"persona": "p1", "question": "q", "text": v}, sort_keys=True) for v in kept)
    for text in (md, lines, json.dumps(md + lines), json.dumps(md + lines, ensure_ascii=False),
                 json.dumps({v: 3 for v in kept})):  # a builder that counts answers by text
        out, n = t.scrub(text)
        assert n >= len(kept) and g.PersonaTaint.MARK in out
        for v in kept:
            assert not [f for f in _quoted_forms(v) | _quoted_forms(v.strip()) if f in out], (v, out)
    assert t.scrub(lines)[0].count('"persona": "p1", "question": "q"') == len(kept)  # only the answers went
    # the same words, unquoted, may be the report's own text and are left alone
    assert t.scrub("Costs too much! 4 None Meh") == ("Costs too much! 4 None Meh", 0)


def test_taint_scrubs_a_sentence_of_a_longer_answer_in_every_escaping():
    """Not a whole value, so only the piece fingerprints can catch it: a builder that quotes one sentence."""
    t = g.PersonaTaint()
    t.add_answer(json.dumps({"q_objection": 'Nice idea. Too pricey for me – I’d say "wait for a sale".'}))
    sentence = 'Too pricey for me – I’d say "wait for a sale".'
    for text in (f"excerpt: {sentence}", json.dumps({"excerpt": sentence}),
                 json.dumps({"excerpt": sentence}, ensure_ascii=False), json.dumps(json.dumps({"excerpt": sentence})),
                 json.dumps(json.dumps({"excerpt": sentence}, ensure_ascii=False), ensure_ascii=False)):
        out, n = t.scrub(text)
        assert n == 1 and "pricey" not in out and g.PersonaTaint.MARK in out, text


def test_taint_reads_a_reply_the_way_the_run_does():
    t = g.PersonaTaint()
    fenced = 'Sure {not json} here:\n```json\n{"q_objection": "Too dear."}\n```'
    assert plan_mod.extract_json(fenced) == {"q_objection": "Too dear."}  # what run.py keeps from this reply
    t.add_answer(fenced)
    assert t.scrub('- "Too dear." (3 personas)') == (f'- "{g.PersonaTaint.MARK}" (3 personas)', 1)
    t.add_answer("Nope, never.")  # not JSON: run.py keeps the whole reply as the intent answer
    assert t.scrub(json.dumps({"text": "Nope, never."})) == (json.dumps({"text": g.PersonaTaint.MARK}), 1)
    t.add_answer('{"q_intent": ""}')  # an empty answer says nothing, and "" is in every JSON document
    assert t.scrub('{"x": ""}') == ('{"x": ""}', 0)


# ---------------------------------------------------------------------------------------------- routing gateway

def _routed(server, cloud=None, tmp_path=None, private=("worker",), budget=None, **kw):
    return g.RoutedGateway(backend=cloud or Cloud(), budget=budget or g.Budget(usd=5.0),
                           log_path=(tmp_path / "cost.jsonl") if tmp_path else None,
                           routes={"worker": [g.LocalBackend(server.url, PIN)]}, private_roles=set(private), **kw)


def test_router_sends_the_private_role_to_loopback_and_every_other_role_to_the_default(server):
    cloud = Cloud()
    gw = _routed(server, cloud)
    assert gw.call("worker", "persona question", system="PROFILE_JSON: {\"id\": \"p9\"}")
    assert [e["body"]["messages"][-1]["content"] for e in server.chats()] == ["persona question"]
    assert cloud.requests == []
    gw.call("planner", "<grounding_columns>\nrole: student\n</grounding_columns><offers>\n[a]\nx\n</offers>")
    assert [r.role for r in cloud.requests] == ["planner"]
    assert cloud.requests[0].model == g.PINNED["planner"]
    assert len(server.chats()) == 1


def test_model_for_reports_the_pinned_local_id(server):
    gw = _routed(server)
    assert gw.model_for("worker") == PIN
    assert gw.model_for("planner") == g.PINNED["planner"]


def test_a_private_role_cannot_fall_back_to_a_non_local_backend(server):
    local = g.LocalBackend(server.url, PIN)
    with pytest.raises(g.GatewayError, match="worker"):
        g.RoutedGateway(backend=Cloud(), routes={}, private_roles={"worker"})
    with pytest.raises(g.GatewayError, match="worker"):
        g.RoutedGateway(backend=Cloud(), routes={"worker": [local, g.Route(Cloud(), "claude-haiku-5-5")]},
                        private_roles={"worker"})


@pytest.mark.parametrize("bad", [
    {"routes": {"intern": "LOCAL"}},
    {"routes": {"worker": []}},
    {"routes": {"worker": ["LOCAL", "LOCAL"]}},
    {"routes": {"worker": ["LOCAL"]}, "pins": {"worker": "claude-opus-5-5"}},
    {"routes": {"worker": [g.Route(Cloud(), "gpt-5")]}},
    {"routes": {"worker": ["MISPINNED"]}},
    {"routes": {"worker": [Cloud()]}},
])
def test_route_tables_are_validated(server, bad):
    local = g.LocalBackend(server.url, PIN)
    sub = {"LOCAL": local, "MISPINNED": g.Route(local, PIN_B)}
    routes = {role: (sub.get(rs, rs) if isinstance(rs, str) else [sub.get(r, r) if isinstance(r, str) else r
                                                                   for r in rs])
              for role, rs in bad["routes"].items()}
    with pytest.raises(g.GatewayError):
        g.RoutedGateway(backend=Cloud(), routes=routes, pins=bad.get("pins"))


def test_costs_and_pins_are_recorded_per_call_and_per_role(server, tmp_path):
    cloud = Cloud(g.ScriptedBackend(lambda r: g.Reply("ok", 1000, 100)))
    gw = _routed(server, cloud, tmp_path)
    gw.call("worker", "q1", system="PROFILE_JSON: {\"id\": \"a\"}", run_id="r1")
    gw.call("worker", "q2", system="PROFILE_JSON: {\"id\": \"b\"}", run_id="r1")
    gw.call("planner", "plan", run_id="r1")
    rows = [json.loads(line) for line in (tmp_path / "cost.jsonl").read_text().splitlines()]
    usage = [e["usage"] for e in server.chats()]
    assert [r["role"] for r in rows] == ["worker", "worker", "planner"]
    for row, u in zip(rows[:2], usage):
        assert row["model"] == PIN and row["usd"] == 0.0 and row["local"] is True
        assert row["endpoint"] == f"127.0.0.1:{server.port}"
        assert (row["input_tokens"], row["output_tokens"]) == (u["prompt_tokens"], u["completion_tokens"])
    opus = g.Gateway.cost("claude-opus-5-5", 1000, 100)
    assert rows[2]["model"] == "claude-opus-5-5" and rows[2]["local"] is False and rows[2]["usd"] == pytest.approx(opus)
    by = gw.by_role()
    assert by["worker"]["model"] == PIN and by["worker"]["usd"] == 0.0 and by["worker"]["local_calls"] == 2
    assert by["worker"]["input_tokens"] == sum(u["prompt_tokens"] for u in usage)
    assert by["worker"]["output_tokens"] == sum(u["completion_tokens"] for u in usage)
    assert by["worker"]["models"][PIN]["calls"] == 2
    assert by["planner"]["model"] == "claude-opus-5-5" and by["planner"]["usd"] == pytest.approx(opus)
    assert gw.spent_usd == pytest.approx(opus) and gw.total_usd() == pytest.approx(opus)
    assert gw.spent_tokens == sum(u["total_tokens"] for u in usage) + 1100


def test_local_tokens_count_against_the_token_budget(server):
    server.brain = lambda req: g.Reply("ok", 60, 0)
    gw = _routed(server, budget=g.Budget(usd=5.0, tokens=100))
    gw.call("worker", "a", system="s1")
    with pytest.raises(g.BudgetExceeded):
        gw.call("worker", "b", system="s1")
    assert len(server.chats()) == 1
    assert gw.spent_usd == 0.0 and gw.spent_tokens == 60


def _system_for(gw, role, model):
    for i in range(10_000):
        s = f"PROFILE_JSON: {{\"id\": \"p{i}\"}}"
        if gw.route_for(role, s).model == model:
            return s
    raise AssertionError("no system prompt routes there")


def test_the_budget_estimate_is_per_route_so_a_free_local_call_cannot_hide_a_paid_one(server):
    paid = Cloud(g.ScriptedBackend(lambda r: g.Reply("x", 100_000, 0)))  # opus: $0.40 a call
    gw = g.RoutedGateway(backend=Cloud(), budget=g.Budget(usd=1.0),
                         routes={"worker": [g.LocalBackend(server.url, PIN), g.Route(paid, "claude-opus-5-5")]})
    s_paid, s_free = _system_for(gw, "worker", "claude-opus-5-5"), _system_for(gw, "worker", PIN)
    gw.call("worker", "a", system=s_paid)
    gw.call("worker", "b", system=s_paid)
    gw.call("worker", "c", system=s_free)
    with pytest.raises(g.BudgetExceeded):
        gw.call("worker", "d", system=s_paid)  # 0.80 + 0.40 > 1.00, even though the last worker call was free
    assert len(paid.requests) == 2 and gw.spent_usd == pytest.approx(0.8)
    by = gw.by_role()["worker"]
    assert by["usd"] == pytest.approx(0.8) and by["model"] == f"{PIN}+claude-opus-5-5"
    assert by["models"]["claude-opus-5-5"]["usd"] == pytest.approx(0.8) and by["models"][PIN]["usd"] == 0.0
    assert by["calls"] == 3 and by["local_calls"] == 1


def test_two_families_split_personas_stably_and_roughly_evenly():
    gw = g.RoutedGateway(backend=Cloud(), routes={"worker": [g.LocalBackend("http://127.0.0.1:1/v1", PIN),
                                                             g.LocalBackend("http://127.0.0.1:2/v1", PIN_B)]},
                         private_roles={"worker"})
    systems = [f"PROFILE_JSON: {{\"id\": \"p{i}\"}}" for i in range(400)]
    first = [gw.route_for("worker", s).model for s in systems]
    assert first == [gw.route_for("worker", s).model for s in systems]
    assert 0.35 < first.count(PIN) / len(first) < 0.65
    assert gw.route_for("planner", systems[0]) is None
    assert gw.model_for("worker") == f"{PIN}+{PIN_B}"


def test_secrets_and_prompts_never_reach_the_routed_cost_log(server, tmp_path):
    secret = "sk-ant-api03-" + "Q" * 40
    server.brain = lambda req: g.Reply(f"echo {secret}", 2, 2)
    gw = _routed(server, Cloud(g.ScriptedBackend(lambda r: g.Reply(f"cloud {secret}", 2, 2))), tmp_path)
    gw.call("worker", f"persona prompt {secret}", system="PROFILE_JSON: {\"id\": \"zz\"}")
    gw.call("planner", f"planner prompt {secret}")
    log = (tmp_path / "cost.jsonl").read_text()
    assert secret not in log and "persona prompt" not in log and "planner prompt" not in log and "zz" not in log


def test_gateway_preflight_checks_every_local_route(server):
    _routed(server).preflight()
    down = g.RoutedGateway(backend=Cloud(), routes={"worker": [g.LocalBackend(server.url, PIN),
                                                               g.LocalBackend(f"http://127.0.0.1:{_free_port()}/v1",
                                                                              PIN_B)]},
                           private_roles={"worker"})
    with pytest.raises(g.GatewayError, match="unreachable"):
        down.preflight()


# ---------------------------------------------------------------------------------------------- full runs (the bar)

def _cfg(tmp_path, name="out", per_segment=4):
    return run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / name, seed=7,
                             per_segment=per_segment, controls=True, judge=True, scorer="hashing",
                             backend_name="mock+local")


def _persona_strings(*servers) -> set[str]:
    """Independent leak oracle: every piece of persona text the local servers received or produced."""
    out: set[str] = set()
    for s in servers:
        for e in s.chats():
            for msg in e["body"]["messages"]:
                out.add(msg["content"])
                out |= {line for line in msg["content"].splitlines() if "PROFILE_JSON" in line}
            out.add(e["reply"])
            out |= {str(v).strip() for v in json.loads(e["reply"]).values()}
    return {x for x in out if len(x) >= 16}


def _leaks(requests, strings) -> list[tuple[str, str]]:
    found = []
    for req in requests:
        hay = req.system + "\n" + req.prompt
        for s in strings:
            if any(f in hay for f in (s, json.dumps(s)[1:-1], json.dumps(s, ensure_ascii=False)[1:-1])):
                found.append((req.role, s[:60]))
    return found


def _answer_values(*servers) -> set[str]:
    """Independent oracle for whole answers of any length: every value in the servers' replies, as run.py keeps it."""
    out: set[str] = set()
    for s in servers:
        for e in s.chats():
            for v in json.loads(e["reply"]).values():
                v = v if isinstance(v, str) else str(v)
                out |= {v, v.strip()} - {""}
    return out


def _quoted_leaks(requests, values) -> list[tuple[str, str]]:
    found = []
    for req in requests:
        hay = req.system + "\n" + req.prompt
        found += [(req.role, v) for v in values if any(f in hay for f in _quoted_forms(v))]
    return found


# Whole answers under 16 characters. Strings are distinctive, so they are searched for unquoted too; non-strings
# (kept by run.py as "4", "True", "None", "['Ledgr', 'Tilly']") only where quoted, since digits are everywhere.
SHORT = {"q_intent": [4, "Nah.", "Sí, ¡ya!", " Meh ", True],
         "q_objection": ["Costs too much!", "Trop cher – non", 'Say "no".', "No.\nNever.", "Zero trust, ugh"],
         "q_current": ["Pen and paper.", None, ["Ledgr", "Tilly"], "Excel\\Sheets"]}
SHORT_STRINGS = sorted({v.strip() for vs in SHORT.values() for v in vs if isinstance(v, str)} | {"Ledgr", "Tilly"})


def _short_brain(req):
    qids = [q for q in re.findall(r"^\d+\. \[(\w+)\]", req.prompt, re.M)]
    pick = {q: SHORT[q][int(hashlib.sha256((req.system + q).encode()).hexdigest(), 16) % len(SHORT[q])]
            for q in qids}
    text = json.dumps(pick)
    return g.Reply(text, len(req.prompt + req.system) // 4 + 1, len(text) // 4 + 1)


def test_short_whole_answers_stay_on_this_machine_in_a_full_local_run(tmp_path):
    """The bar again with answers under 16 characters, which the piece fingerprints skip: report.md quotes them as
    objections and the full-lens judge reads them as JSON. Checked without the gateway's own matching rule: the
    strings are searched for anywhere, unquoted."""
    assert all(len(v) < 16 for v in SHORT_STRINGS)
    srv = FakeOpenAI(brain=_short_brain)
    try:
        cloud = Cloud()
        gw = _routed(srv, cloud, tmp_path)
        with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
            gw.preflight()
            res = run_mod.run(_cfg(tmp_path), gw)
        assert log.blocked == [] and all(_loopback(h) for _, h in log.allowed)
        assert sorted({r.role for r in cloud.requests}) == ["judge", "judge_b", "planner", "writer"]
        assert _leaks(cloud.requests, SHORT_STRINGS) == []
        assert _quoted_leaks(cloud.requests, _answer_values(srv)) == []
        judge_req = next(r for r in cloud.requests if r.role == "judge")
        assert judge_req.prompt.count(g.PersonaTaint.MARK) >= 40  # every sampled answer, and the quotes
        assert res.report["objections"][0]["quotes"]  # the report did quote short objections, locally
    finally:
        srv.stop()


def test_without_the_privacy_promise_short_answers_would_reach_both_judges(tmp_path):
    """Positive control for the two oracles above: the same run with no private role leaks short answers to the
    judge (in its answer sample) and to judge_b (report.md's objection quotes), in every escaping hazard: non-ASCII,
    an embedded quote, a newline, a backslash, and non-string values."""
    srv = FakeOpenAI(brain=_short_brain)
    try:
        cloud = Cloud()
        run_mod.run(_cfg(tmp_path), _routed(srv, cloud, private=()))
    finally:
        srv.stop()
    unquoted = set(_leaks(cloud.requests, SHORT_STRINGS))
    quoted = set(_quoted_leaks(cloud.requests, _answer_values(srv)))
    assert {("judge", v) for v in ("Sí, ¡ya!", 'Say "no".', "No.\nNever.", "Excel\\Sheets", "Nah.")} <= unquoted
    assert {("judge_b", v) for v in ("Trop cher – non", "No.\nNever.")} <= unquoted
    assert {("judge", v) for v in ("4", "True", "None", "['Ledgr', 'Tilly']")} <= quoted


# P1/P2: a persona that writes the layout around other answers' quotes (the judge's answer lines, report.md's
# objection list), and answers made only of whitespace. Under a scrub alone, the layout piece is replaced first
# (longest first) and takes the opening quote of the short answers after it, which then reach the judges; a
# whitespace answer was never fingerprinted.
LAYOUT = ['"question": "q_objection", "text": "', '**self-serve**\n- "', '**done-for-you**\n- "']
SHORT_OBJ = ["Bah humbug", "Nopety", "Zut alors"]
BLANK = ["\u3000\t\u2002", "\t\t \u2003"]
OVERLAP = {"q_intent": [2, 3, "Maybe."], "q_objection": SHORT_OBJ + BLANK, "q_current": LAYOUT + ["Pen and paper."]}
# The brain picks each answer by persona, so the run needs enough personas to give every planted answer. The framing
# control's 5 persona resamples used to supply them; owner decision O21 removed those, so these runs ask 12 per segment.
OVERLAP_PER_SEGMENT = 12


def _overlap_brain(req):
    qids = [q for q in re.findall(r"^\d+\. \[(\w+)\]", req.prompt, re.M)]
    pick = {q: OVERLAP[q][int(hashlib.sha256((req.system + q).encode()).hexdigest(), 16) % len(OVERLAP[q])]
            for q in qids}
    text = json.dumps(pick)
    return g.Reply(text, len(req.prompt + req.system) // 4 + 1, len(text) // 4 + 1)


def _overlap_run(tmp_path, private):
    srv = FakeOpenAI(brain=_overlap_brain)
    try:
        cloud = Cloud()
        res = run_mod.run(_cfg(tmp_path, per_segment=OVERLAP_PER_SEGMENT), _routed(srv, cloud, private=private))
        values = _answer_values(srv)
    finally:
        srv.stop()
    return res, cloud, values


def test_a_persona_writing_the_quote_layout_or_answering_in_whitespace_exposes_no_answer(tmp_path):
    res, cloud, values = _overlap_run(tmp_path, ("worker",))
    assert set(LAYOUT) <= values and set(SHORT_OBJ) <= values and set(BLANK) <= values  # every case was answered
    assert sorted({r.role for r in cloud.requests}) == ["judge", "judge_b", "planner", "writer"]
    assert _leaks(cloud.requests, SHORT_OBJ) == []
    assert _quoted_leaks(cloud.requests, values) == []
    assert {q["text"] for o in res.report["objections"] for q in o["quotes"]} & set(SHORT_OBJ)  # quoted locally


def test_without_the_privacy_promise_the_layout_and_whitespace_answers_would_reach_the_judges(tmp_path):
    """Positive control for the test above: the same oracles find the answers when no role is private."""
    _, cloud, values = _overlap_run(tmp_path, ())
    assert {r for r, _ in _leaks(cloud.requests, SHORT_OBJ)} == {"judge", "judge_b"}
    quoted = set(_quoted_leaks(cloud.requests, values))
    assert {("judge", v) for v in BLANK} <= quoted


# Short answers holding format characters (soft hyphen, ZWJ, BOM, ZWSP) and a CRLF: a filter between the run and the
# judges (report.md's U+FFFD rewrite) would turn them into a form the scrub does not know.
FORMAT = {"q_intent": [4, "Too\u00adpricey", "\ufeffNope"],
          "q_objection": ["Ugh \U0001F468\u200d\U0001F4BB", "\ufeffNope", "No\r\nway", "Pa\u200bss"],
          "q_current": ["Pen\u200band paper", "Too\u00adpricey"]}
FORMAT_STRINGS = sorted({v.strip() for vs in FORMAT.values() for v in vs if isinstance(v, str)})


def _format_brain(req):
    qids = [q for q in re.findall(r"^\d+\. \[(\w+)\]", req.prompt, re.M)]
    pick = {q: FORMAT[q][int(hashlib.sha256((req.system + q).encode()).hexdigest(), 16) % len(FORMAT[q])]
            for q in qids}
    text = json.dumps(pick)
    return g.Reply(text, len(req.prompt + req.system) // 4 + 1, len(text) // 4 + 1)


def _forms(values) -> list[str]:
    """Each value raw, and as the owner-facing filters write it (one_line and printable)."""
    return sorted({f for v in values for f in (v, g.printable(v), g.one_line(v, 300)) if f.strip()})


def test_answers_with_format_characters_stay_on_this_machine_in_any_form(tmp_path):
    srv = FakeOpenAI(brain=_format_brain)
    try:
        cloud = Cloud()
        res = run_mod.run(_cfg(tmp_path), _routed(srv, cloud, tmp_path))
    finally:
        srv.stop()
    assert sorted({r.role for r in cloud.requests}) == ["judge", "judge_b", "planner", "writer"]
    assert _leaks(cloud.requests, _forms(FORMAT_STRINGS)) == []
    assert res.report["objections"][0]["quotes"]  # the report did quote these objections, locally


def test_without_the_privacy_promise_answers_with_format_characters_would_reach_both_judges(tmp_path):
    """Positive control for the test above: the same oracle finds the answers when no role is private."""
    srv = FakeOpenAI(brain=_format_brain)
    try:
        cloud = Cloud()
        run_mod.run(_cfg(tmp_path), _routed(srv, cloud, private=()))
    finally:
        srv.stop()
    found = set(_leaks(cloud.requests, _forms(FORMAT_STRINGS)))
    assert {r for r, _ in found} >= {"judge", "judge_b"}
    raw_quotes = {"Ugh \U0001F468\u200d\U0001F4BB", "\ufeffNope", "No\r\nway", "Pa\u200bss"}  # report.md's objections
    assert {v for r, v in found if r == "judge_b"} & raw_quotes


# Each answer holds a lone surrogate, which the worker writes as a JSON escape with no pair.
LONE = {"q_intent": [4, "Fine by me \ud83d"],
        "q_objection": ["Too dear \ud83d for us", "\udc00Nope at all", "Bad fit\ud800"],
        "q_current": ["Paper\ud800 and pen"]}
LONE_STRINGS = sorted({v.strip() for vs in LONE.values() for v in vs if isinstance(v, str)})


def _lone_brain(req):
    qids = [q for q in re.findall(r"^\d+\. \[(\w+)\]", req.prompt, re.M)]
    pick = {q: LONE[q][int(hashlib.sha256((req.system + q).encode()).hexdigest(), 16) % len(LONE[q])]
            for q in qids}
    text = json.dumps(pick)  # ASCII: the lone surrogate travels as its escape
    return g.Reply(text, len(req.prompt + req.system) // 4 + 1, len(text) // 4 + 1)


def test_answers_with_a_lone_surrogate_stay_on_this_machine_and_do_not_stop_the_run(tmp_path):
    srv = FakeOpenAI(brain=_lone_brain)
    try:
        cloud = Cloud()
        res = run_mod.run(_cfg(tmp_path), _routed(srv, cloud, tmp_path))
    finally:
        srv.stop()
    assert sorted({r.role for r in cloud.requests}) == ["judge", "judge_b", "planner", "writer"]
    assert _leaks(cloud.requests, _forms(LONE_STRINGS)) == []
    assert res.report["objections"][0]["quotes"]


def test_without_the_privacy_promise_answers_with_a_lone_surrogate_would_reach_both_judges_as_u_fffd(tmp_path):
    """Positive control for the test above, and the form the run keeps: U+FFFD, never the lone surrogate."""
    srv = FakeOpenAI(brain=_lone_brain)
    try:
        cloud = Cloud()
        run_mod.run(_cfg(tmp_path), _routed(srv, cloud, tmp_path, private=()))
    finally:
        srv.stop()
    found = _leaks(cloud.requests, _forms(LONE_STRINGS))
    assert {r for r, _ in found} >= {"judge", "judge_b"}
    assert {v for _, v in found} <= {g.printable(s)[:60] for s in LONE_STRINGS}


def _persona_ids(srv) -> set[str]:
    return {json.loads(e["body"]["messages"][0]["content"].split("PROFILE_JSON:", 1)[1].split("\n", 1)[0])["id"]
            for e in srv.chats()}


def test_full_local_run_keeps_every_worker_prompt_and_answer_on_this_machine(server, tmp_path):
    cloud = Cloud()
    gw = _routed(server, cloud, tmp_path)
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        gw.preflight()
        res = run_mod.run(_cfg(tmp_path), gw)
    chats = server.chats()
    rep = json.loads((res.out_dir / "report.json").read_text())

    # egress guard: nothing blocked, every lookup and connect was loopback, one connection per server request
    assert log.blocked == []
    assert log.allowed and all(_loopback(h) for _, h in log.allowed)
    assert len([1 for ev, _ in log.allowed if ev == "socket.connect"]) == len(server.log)

    # every worker call went to the loopback server, pinned to the local model; none went to the cloud
    assert len(chats) == rep["cost"]["by_role"]["worker"]["calls"] > 100
    assert {e["body"]["model"] for e in chats} == {PIN}
    assert sorted({r.role for r in cloud.requests}) == ["judge", "judge_b", "planner", "writer"]

    # no worker prompt, persona profile or persona answer reached the non-local backend, in any escaping
    assert _leaks(cloud.requests, _persona_strings(server)) == []
    assert _quoted_leaks(cloud.requests, _answer_values(server)) == []  # whole answers of any length, where quoted
    judge_req = next(r for r in cloud.requests if r.role == "judge")
    assert g.PersonaTaint.MARK in judge_req.prompt  # the judge is told text was withheld, not silently given less
    priv = gw.privacy()
    assert priv["private_roles"] == ["worker"]
    assert "writer" not in priv["withheld_spans"]
    # P1/P2: the judges' inputs are built with persona text replaced at the source; the scrub is the backstop
    quotes = sum(len(o["quotes"]) for o in rep["objections"])
    assert quotes > 0 and rep["judge"]["withheld"] == {"answers": 40, "quotes": quotes}
    assert f"redacted at the source ({quotes} objection quotes and 40 sampled answers)" in " ".join(rep["caveats"])
    assert priv["routes"]["worker"] == [{"model": PIN, "local": True, "endpoint": f"127.0.0.1:{server.port}"}]

    # pins and costs per role, in the report
    assert rep["models"]["worker"] == PIN and rep["models"]["planner"] == g.PINNED["planner"]
    w = rep["cost"]["by_role"]["worker"]
    assert w["usd"] == 0.0 and w["model"] == PIN and w["local_calls"] == w["calls"]
    assert w["input_tokens"] == sum(e["usage"]["prompt_tokens"] for e in chats)
    assert w["output_tokens"] == sum(e["usage"]["completion_tokens"] for e in chats)
    assert rep["cost"]["by_role"]["planner"]["usd"] > 0
    assert rep["cost"]["usd"] == pytest.approx(sum(r["usd"] for r in rep["cost"]["by_role"].values()))
    rows = [json.loads(line) for line in (tmp_path / "cost.jsonl").read_text().splitlines()]
    assert all(r["local"] and r["usd"] == 0 and r["model"] == PIN for r in rows if r["role"] == "worker")
    assert not any(r["local"] for r in rows if r["role"] != "worker")


def test_without_the_privacy_promise_the_judge_would_see_persona_answers(server, tmp_path):
    """Positive control for the leak oracle: route workers locally but make no privacy promise, and persona answers
    do reach the cloud judge (report.md quotes objections; the full lens reads answers). The guard is load-bearing."""
    cloud = Cloud()
    run_mod.run(_cfg(tmp_path), _routed(server, cloud, private=()))
    roles = {role for role, _ in _leaks(cloud.requests, _persona_strings(server))}
    assert {"judge", "judge_b"} <= roles


def test_routing_workers_locally_does_not_change_the_science(server, tmp_path):
    cloud_gw = g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=5.0))
    plain = run_mod.run(_cfg(tmp_path, "plain"), cloud_gw).report
    local = run_mod.run(_cfg(tmp_path, "local"), _routed(server)).report
    for k in ("arms", "pairwise", "segments", "objections", "controls", "verdicts", "claims", "summary", "status",
              "flags"):
        assert local[k] == plain[k], k
    assert {k: local["judge"][k] for k in ("status", "reasons", "lenses")} == \
           {k: plain["judge"][k] for k in ("status", "reasons", "lenses")}


def test_two_family_run_keeps_each_persona_on_one_family_and_everything_local(tmp_path):
    a, b = FakeOpenAI(models=(PIN,)), FakeOpenAI(models=(PIN_B,), brain=sim.MockSim(noise=0.4))
    try:
        cloud = Cloud()
        gw = g.RoutedGateway(backend=cloud, budget=g.Budget(usd=5.0), log_path=tmp_path / "cost.jsonl",
                             routes={"worker": [g.LocalBackend(a.url, PIN), g.LocalBackend(b.url, PIN_B)]},
                             private_roles={"worker"})
        with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
            gw.preflight()
            res = run_mod.run(_cfg(tmp_path), gw)
        rep = res.report
        ids_a, ids_b = _persona_ids(a), _persona_ids(b)
        personas = {json.loads(line)["id"] for line in (res.out_dir / "personas.jsonl").read_text().splitlines()}
        assert ids_a and ids_b and not (ids_a & ids_b)
        assert personas <= ids_a | ids_b
        assert {e["body"]["model"] for e in a.chats()} == {PIN} and {e["body"]["model"] for e in b.chats()} == {PIN_B}
        w = rep["cost"]["by_role"]["worker"]
        assert rep["models"]["worker"] == f"{PIN}+{PIN_B}"
        assert w["models"][PIN]["calls"] == len(a.chats()) and w["models"][PIN_B]["calls"] == len(b.chats())
        assert w["calls"] == len(a.chats()) + len(b.chats()) and w["usd"] == 0.0
        assert log.blocked == [] and all(_loopback(h) for _, h in log.allowed)
        assert _leaks(cloud.requests, _persona_strings(a, b)) == []
        assert _quoted_leaks(cloud.requests, _answer_values(a, b)) == []
    finally:
        a.stop()
        b.stop()


def test_a_down_server_stops_a_local_run_before_any_cloud_call(tmp_path):
    cloud = Cloud()
    gw = g.RoutedGateway(backend=cloud, routes={"worker": [g.LocalBackend(f"http://127.0.0.1:{_free_port()}/v1",
                                                                          PIN)]},
                         private_roles={"worker"})
    with pytest.raises(g.GatewayError, match="unreachable"):
        gw.preflight()
    assert cloud.requests == []


def test_a_server_that_dies_mid_run_fails_the_run_cleanly(server, tmp_path):
    cloud = Cloud()
    gw = _routed(server, cloud, tmp_path)
    gw.preflight()
    server.stop()
    with pytest.raises(g.GatewayError, match="unreachable"):
        run_mod.run(_cfg(tmp_path), gw)
    assert [r.role for r in cloud.requests] == ["planner"]
    assert not list((tmp_path / "out").glob("*/report.json"))
    rows = [json.loads(line) for line in (tmp_path / "cost.jsonl").read_text().splitlines()]
    assert [r["role"] for r in rows] == ["planner"]


@pytest.mark.parametrize("key", ["sk-local abc", "sk-local\r\nX-Evil: 1", "tab\tkey", "\x00nul"])
def test_an_api_key_that_could_inject_headers_is_refused_when_built(key):
    with pytest.raises(g.GatewayError) as ei:
        g.LocalBackend("http://127.0.0.1:8000/v1", PIN, api_key=key)
    assert key not in str(ei.value)


def test_a_local_run_refuses_a_memory_store_through_the_library_too(server, tmp_path):
    cloud = Cloud()
    cfg = run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=tmp_path / "out", seed=7, per_segment=2,
                            controls=False, judge=False, scorer="hashing", backend_name="mock+local",
                            memory_dir=tmp_path / "memory")
    with pytest.raises(g.GatewayError, match="memory"):
        run_mod.run(cfg, _routed(server, cloud))
    assert cloud.requests == [] and server.chats() == [] and not (tmp_path / "memory").exists()


def test_a_persona_reply_with_a_raw_lone_surrogate_is_withheld_from_a_cloud_prompt_in_either_form(tmp_path):
    # Not JSON, and the lone surrogate travels as the server's own JSON escape, so the reply text holds it raw. The
    # run keeps it as U+FFFD; a cloud prompt holding either form is scrubbed.
    reply = "Honestly " + chr(0xD83D) + " no way, not for a team like ours"
    srv = FakeOpenAI(brain=lambda req: g.Reply(reply, 5, 5))
    try:
        cloud = Cloud()
        gw = _routed(srv, cloud, tmp_path)
        kept = gw.call("worker", "q", system='PROFILE_JSON: {"id": "p1"}')
        assert kept == "Honestly � no way, not for a team like ours"
        for form in (reply, kept):
            gw.call("judge", "quote: " + form)
    finally:
        srv.stop()
    assert [r.prompt for r in cloud.requests] == ["quote: " + g.PersonaTaint.MARK] * 2


FENCED = {"q_intent": "Fine by me Zqx1 persona words", "q_objection": "Too dear for us Zqx2 really",
          "q_current": "Paper Zqx3 and pen"}


def _fenced_brain(req):
    # A fence inside a JSON string: plan.extract_json keeps the fenced object; decoding from the first "{" reads an
    # object that ends inside it.
    qids = [q for q in re.findall(r"^\d+\. \[(\w+)\]", req.prompt, re.M)]
    text = '{"a": "```json {"}": 1, ' + ", ".join(f'"{q}": {json.dumps(FENCED[q])}' for q in qids) + "} ```"
    return g.Reply(text, len(req.prompt + req.system) // 4 + 1, len(text) // 4 + 1)


def test_answers_the_run_keeps_from_a_fence_inside_a_json_string_stay_on_this_machine(tmp_path):
    srv = FakeOpenAI(brain=_fenced_brain)
    try:
        cloud = Cloud()
        res = run_mod.run(_cfg(tmp_path), _routed(srv, cloud, tmp_path))
    finally:
        srv.stop()
    assert sorted({r.role for r in cloud.requests}) == ["judge", "judge_b", "planner", "writer"]
    assert res.report["objections"][0]["quotes"]  # the run kept the fenced answers
    assert _leaks(cloud.requests, ["Zqx1", "Zqx2", "Zqx3"]) == []
