"""Local web UI: read-only, 127.0.0.1 only, per-server token, DNS-rebinding and cross-site defences.

Every test talks to a real ThreadingHTTPServer on an ephemeral loopback port over raw sockets, so nothing about the
request is normalised by a client library. The only mock in this file is MockSim, which stands in for Claude when the
fixture run is produced.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import re
import select
import shutil
import socket
import socketserver
import stat
import threading
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import pytest
from hypothesis import HealthCheck, event, given, settings, strategies as st

from ideasim import egress, gateway as g, run as run_mod, sim, web

ROOT = Path(__file__).resolve().parent.parent
IDEA = ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md"
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"

CANARY_OUTSIDE = "CANARY-OUTSIDE-THE-OUT-DIR-7f3a"
CANARY_REPORT = "CANARY-INSIDE-A-REPORT-91bc"
XSS = [
    "<script>alert('x')</script>",
    "<img src=x onerror=alert(1)>",
    "\"><svg onload=alert(1)>",
    "[click](javascript:alert(1))",
    "**<b>bold</b>** `<i>code</i>`",
    "</style><script>alert(2)</script>",
    "<!-- comment --><iframe src=//evil.example></iframe>",
]
FRAGMENT_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "li", "table", "thead", "tbody", "tr", "th", "td",
                 "strong", "code"}
PAGE_TAGS = FRAGMENT_TAGS | {"html", "head", "meta", "title", "style", "body", "nav", "main", "a"}
PAGE_ATTRS = {"html": {"lang"}, "meta": {"charset", "name", "content"}, "a": {"href"}}
VOID = {"meta"}
HREF_RE = re.compile(r"^/(runs/[A-Za-z0-9_-]+/(report\.(md|json))?)?$")
BYPASS_HEADERS = ["X-Forwarded-For", "X-Real-IP", "Forwarded", "X-Forwarded-Host", "X-Original-URL", "X-Rewrite-URL",
                  "X-Auth-Token", "X-Api-Key", "Proxy-Authorization", "X-Forwarded-Proto", "X-HTTP-Method-Override"]


# --- raw HTTP client -------------------------------------------------------------------------------------------

@dataclass
class Resp:
    status: int
    headers: list[tuple[str, str]]
    body: bytes

    def h(self, name: str) -> str | None:
        vals = self.all(name)
        return vals[0] if vals else None

    def all(self, name: str) -> list[str]:
        return [v for k, v in self.headers if k == name.lower()]

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")


def send_raw(port: int, data: bytes, timeout: float = 5.0) -> Resp:
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s:
        s.sendall(data)
        return read_resp(s)


def read_resp(s: socket.socket) -> Resp:
    chunks = []
    while True:
        b = s.recv(65536)
        if not b:
            break
        chunks.append(b)
    raw = b"".join(chunks)
    head, _, body = raw.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1])
    headers = []
    for line in lines[1:]:
        k, _, v = line.partition(":")
        headers.append((k.strip().lower(), v.strip()))
    return Resp(status, headers, body)


def http(port: int, method: str = "GET", path: str = "/", headers=(), version: str = "HTTP/1.1") -> Resp:
    lines = [f"{method} {path} {version}"] + [f"{k}: {v}" for k, v in headers]
    return send_raw(port, ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8"))


def host(port: int, name: str = "127.0.0.1") -> tuple[str, str]:
    return ("Host", f"{name}:{port}")


def bearer(tok: str) -> tuple[str, str]:
    return ("Authorization", f"Bearer {tok}")


def basic(tok: str, user: str = "me") -> tuple[str, str]:
    return ("Authorization", "Basic " + base64.b64encode(f"{user}:{tok}".encode()).decode())


def cookie(tok: str) -> tuple[str, str]:
    return ("Cookie", f"theme=dark; {web.COOKIE_NAME}={tok}; other=1")


# --- HTML audit ------------------------------------------------------------------------------------------------

class Audit(HTMLParser):
    """Collects tags, attributes, text and <style> bodies, and checks that non-void tags nest properly."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[str] = []
        self.attrs: list[tuple[str, str, str | None]] = []
        self.text_parts: list[str] = []
        self.styles: list[str] = []
        self.stack: list[str] = []
        self.nested_ok = True
        self.other: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += [(tag, k, v) for k, v in attrs]
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs += [(tag, k, v) for k, v in attrs]

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.nested_ok = False
        else:
            self.stack.pop()

    def handle_data(self, data):
        if self.stack and self.stack[-1] == "style":
            self.styles.append(data)
        else:
            self.text_parts.append(data)

    def handle_comment(self, data):
        self.other.append("comment")

    def handle_pi(self, data):
        self.other.append("pi")

    def unknown_decl(self, data):
        self.other.append("decl")

    @property
    def text(self) -> str:
        return "".join(self.text_parts)


def audit(html_text: str) -> Audit:
    a = Audit()
    a.feed(html_text)
    a.close()
    return a


def assert_safe_page(html_text: str) -> Audit:
    a = audit(html_text)
    assert set(a.tags) <= PAGE_TAGS, set(a.tags) - PAGE_TAGS
    for tag, k, v in a.attrs:
        assert k in PAGE_ATTRS.get(tag, set()), (tag, k, v)
        if tag == "a":
            assert v and HREF_RE.match(v), v
    assert a.nested_ok and not a.stack and not a.other
    assert a.tags.count("style") == 1
    return a


# --- fixtures --------------------------------------------------------------------------------------------------

@dataclass
class Site:
    root: Path
    out: Path
    run_id: str
    srv: web.UIServer
    thread: threading.Thread
    extra: dict = field(default_factory=dict)

    @property
    def port(self) -> int:
        return self.srv.port

    @property
    def token(self) -> str:
        return (self.out / ".ui_token").read_text().strip()

    def ok_headers(self, *more) -> list[tuple[str, str]]:
        return [host(self.port), bearer(self.token), *more]


def start(out: Path, **kw) -> tuple[web.UIServer, threading.Thread]:
    srv = web.make_server(out, port=0, **kw)
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    t.start()
    return srv, t


def stop(srv: web.UIServer, t: threading.Thread) -> None:
    srv.shutdown()
    t.join(5)
    srv.server_close()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    root = tmp_path_factory.mktemp("web")
    out = root / "out"
    gw = g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=5.0), log_path=out / "cost.jsonl")
    res = run_mod.run(run_mod.RunConfig(idea_path=IDEA, grounding_path=POP, out_dir=out, seed=2, per_segment=3,
                                        controls=False), gw)
    outside = root / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text(CANARY_OUTSIDE + "\n")
    (outside / "report.md").write_text("# outside\n" + CANARY_OUTSIDE + "\n")
    (outside / "report.json").write_text(json.dumps({"idea": {"title": CANARY_OUTSIDE}}))

    hostile = out / "run-hostile"
    hostile.mkdir()
    (hostile / "report.md").write_text("# Report " + CANARY_REPORT + "\n\n" + "\n\n".join(XSS) + "\n\n"
                                       "| a | <b>c</b> |\n|---|---|\n| 1 | <script>x</script> |\n\n- item <u>u</u>\n")
    (hostile / "report.json").write_text(json.dumps({"idea": {"title": "<script>alert('title')</script>"},
                                                     "status": "<img src=x onerror=alert(1)>", "flags": []}))
    jsononly = out / "run-jsononly"
    jsononly.mkdir()
    (jsononly / "report.json").write_text("[1, 2, 3]")
    os.symlink(outside, out / "run-link", target_is_directory=True)
    symfile = out / "run-symfile"
    symfile.mkdir()
    os.symlink(outside / "report.md", symfile / "report.md")
    os.symlink(out / ".ui_token", symfile / "report.json")
    fifo = out / "run-fifo"
    fifo.mkdir()
    os.mkfifo(fifo / "report.md")
    (fifo / "report.json").write_text("{}")

    srv, t = start(out)
    s = Site(root, out, res.run_id, srv, t)
    yield s
    stop(srv, t)


# --- binding and token file ------------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", ["0.0.0.0", "", "::", "::1", "localhost", "127.0.0.2", "192.168.1.10",
                                 " 127.0.0.1", "127.0.0.1 ", "127.1", "2130706433"])
def test_make_server_refuses_every_host_but_127_0_0_1(tmp_path, bad):
    with pytest.raises(ValueError):
        web.make_server(tmp_path / "out", host=bad, port=0)
    assert not (tmp_path / "out" / ".ui_token").exists()


def test_server_is_bound_to_loopback_only(site):
    assert site.srv.socket.getsockname()[0] == "127.0.0.1"
    assert site.srv.url == f"http://127.0.0.1:{site.port}/"
    others = set()
    try:
        for fam, _, _, _, addr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if not addr[0].startswith("127."):
                others.add(addr[0])
    except OSError:
        pass
    for ip in others:  # the port is not reachable on any non-loopback interface
        with pytest.raises(OSError):
            socket.create_connection((ip, site.port), timeout=1).close()


def test_token_file_is_owner_only_and_holds_a_fresh_urlsafe_token(tmp_path):
    old = os.umask(0)
    try:
        a, ta = start(tmp_path / "a")
        b, tb = start(tmp_path / "b")
    finally:
        os.umask(old)
    try:
        for srv in (a, b):
            assert srv.token_path == srv.out_dir / ".ui_token"
            st_ = os.lstat(srv.token_path)
            assert stat.S_ISREG(st_.st_mode) and stat.S_IMODE(st_.st_mode) == 0o600
            assert re.fullmatch(r"[A-Za-z0-9_-]{43}", srv.token_path.read_text().strip())
        assert a.token_path.read_text() != b.token_path.read_text()
    finally:
        stop(a, ta)
        stop(b, tb)


def test_token_file_write_does_not_follow_a_planted_symlink(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me")
    os.chmod(victim, 0o644)
    os.symlink(victim, out / ".ui_token")
    srv, t = start(out)
    try:
        assert victim.read_text() == "keep me" and stat.S_IMODE(os.stat(victim).st_mode) == 0o644
        assert not (out / ".ui_token").is_symlink()
        assert stat.S_IMODE(os.lstat(out / ".ui_token").st_mode) == 0o600
    finally:
        stop(srv, t)


def test_token_temp_file_is_created_exclusively_so_a_guessed_name_cannot_redirect_the_write(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me")
    monkeypatch.setattr(web.secrets, "token_hex", lambda n=None: "f" * 16)  # an attacker who guessed the temp name
    os.symlink(victim, out / f".ui_token.{'f' * 16}.tmp")
    with pytest.raises(FileExistsError):
        web.make_server(out, port=0)
    assert victim.read_text() == "keep me"
    assert not (out / ".ui_token").exists()


def test_token_file_is_removed_when_the_server_closes(tmp_path):
    srv, t = start(tmp_path / "out")
    assert srv.token_path.exists()
    stop(srv, t)
    assert not srv.token_path.exists()


def test_a_new_server_rotates_the_token_and_the_old_one_stops_working(tmp_path):
    srv, t = start(tmp_path / "out")
    old = srv.token_path.read_text().strip()
    stop(srv, t)
    srv, t = start(tmp_path / "out")
    try:
        assert http(srv.port, headers=[host(srv.port), bearer(old)]).status == 401
        assert http(srv.port, headers=[host(srv.port), bearer(srv.token_path.read_text().strip())]).status == 200
    finally:
        stop(srv, t)


def test_building_and_serving_does_no_dns_or_outbound_egress(tmp_path, monkeypatch):
    def no_lookup(*a, **k):
        raise AssertionError("the UI must not resolve names")

    monkeypatch.setattr(socket, "getfqdn", no_lookup)
    monkeypatch.setattr(socket, "gethostbyaddr", no_lookup)
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        srv, t = start(tmp_path / "out")
        try:
            r = http(srv.port, headers=[host(srv.port), bearer(srv.token_path.read_text().strip())])
        finally:
            stop(srv, t)
    assert r.status == 200
    assert log.blocked == []


# --- authentication --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("channel", [bearer, basic, cookie, lambda t: ("authorization", f"bearer {t}")])
def test_the_exact_token_on_any_supported_channel_gets_the_index(site, channel):
    r = http(site.port, headers=[host(site.port), channel(site.token)])
    assert r.status == 200
    assert r.h("content-type") == "text/html; charset=utf-8"
    assert site.run_id in r.text and "Pocket Bookkeeper" in r.text


def test_no_token_is_refused_with_401_and_no_content(site):
    for path in ("/", f"/runs/{site.run_id}/", f"/runs/{site.run_id}/report.json", "/runs/run-hostile/report.md",
                 "/no-such-page"):
        r = http(site.port, path=path, headers=[host(site.port)])
        assert r.status == 401, path
        assert site.run_id not in r.text and CANARY_REPORT not in r.text and "Pocket" not in r.text
        assert any(v.lower().startswith("basic ") for v in r.all("www-authenticate"))


def _wrong_tokens(tok: str, other: str) -> list[str]:
    flipped = tok[:5] + ("A" if tok[5] != "A" else "B") + tok[6:]
    return ["", "x", tok[:-1], tok[1:], tok + "A", "A" + tok, tok.upper() if tok.upper() != tok else tok + "z",
            tok.lower() if tok.lower() != tok else tok + "y", tok.swapcase(), flipped, tok[::-1], tok + tok,
            " " + tok, tok + " ", tok + "\t", '"' + tok + '"', other, base64.b64encode(tok.encode()).decode(),
            hashlib.sha256(tok.encode()).hexdigest(), "null", "undefined", "*", "%s", tok[:20]]


def test_wrong_tokens_are_refused_on_every_channel(site):
    other = "Z" * 43
    for cand in _wrong_tokens(site.token, other):
        for hdr in (bearer(cand), basic(cand), cookie(cand), ("Authorization", cand),
                    ("Authorization", f"Basic {cand}"), ("Authorization", f"Token {cand}")):
            r = http(site.port, headers=[host(site.port), hdr])
            assert r.status == 401, (cand, hdr)


def test_basic_username_is_ignored_but_password_must_be_exact(site):
    for user in ("", "admin", "ideasim", site.token):
        assert http(site.port, headers=[host(site.port), basic(site.token, user)]).status == 200
    assert http(site.port, headers=[host(site.port), basic("", site.token)]).status == 401  # token as user only
    raw = base64.b64encode(site.token.encode()).decode()  # no colon at all
    assert http(site.port, headers=[host(site.port), ("Authorization", f"Basic {raw}")]).status == 401
    assert http(site.port, headers=[host(site.port), ("Authorization", "Basic !!!not-base64")]).status == 401


def test_token_in_the_query_string_is_never_accepted(site):
    tok = site.token
    for path in (f"/?token={tok}", f"/?ideasim_token={tok}", f"/?access_token={tok}",
                 f"/runs/{site.run_id}/report.json?token={tok}", f"/?Authorization=Bearer%20{tok}",
                 f"/;token={tok}", f"/{tok}", f"/runs/{tok}/", f"/#token={tok}"):
        r = http(site.port, path=path, headers=[host(site.port)])
        assert r.status == 401, path
    # with a valid header a query string is still refused, so links with tokens never become a habit
    r = http(site.port, path=f"/?token={tok}", headers=site.ok_headers())
    assert r.status == 400


def test_bypass_style_headers_never_authenticate(site):
    tok = site.token
    for name in BYPASS_HEADERS:
        for value in (tok, f"Bearer {tok}", f"127.0.0.1:{site.port}", "127.0.0.1", "/", "GET"):
            r = http(site.port, headers=[host(site.port), (name, value)])
            assert r.status == 401, (name, value)


def test_two_authorization_headers_are_refused_even_if_one_is_right(site):
    tok = site.token
    for pair in ([bearer(tok), bearer("wrong")], [bearer("wrong"), bearer(tok)], [bearer(tok), bearer(tok)],
                 [bearer(tok), basic(tok)]):
        r = http(site.port, headers=[host(site.port), *pair])
        assert r.status == 400, pair


# --- host header (DNS rebinding) and cross-site requests -------------------------------------------------------

def test_host_header_must_name_loopback_and_this_port(site):
    p = site.port
    tok = site.token
    for good in (f"127.0.0.1:{p}", f"localhost:{p}", f"LOCALHOST:{p}"):
        assert http(site.port, headers=[("Host", good), bearer(tok)]).status == 200, good
    bad = ["evil.example", f"evil.example:{p}", "127.0.0.1", "localhost", f"127.0.0.1:{p + 1}", f"[::1]:{p}",
           f"127.0.0.1:{p}.evil.example", f"127.0.0.1:{p}@evil.example", f"evil.example@127.0.0.1:{p}",
           f"0.0.0.0:{p}", f"127.0.0.2:{p}", f"127.0.0.1:0{p}", f"127.0.0.1:{p} ", f"127.0.0.1:{p}, evil.example",
           f"localhost.:{p}", f"127.0.0.1.nip.io:{p}", f"2130706433:{p}", f"localhost:{p}/", ""]
    for h in bad:
        r = http(site.port, headers=[("Host", h), bearer(tok)])
        assert r.status == 421, h
        assert site.run_id not in r.text
    # missing Host (HTTP/1.0 allows it, we do not) and a second Host header
    assert http(site.port, headers=[bearer(tok)], version="HTTP/1.0").status == 421
    assert http(site.port, headers=[host(p), ("Host", "evil.example"), bearer(tok)]).status == 421
    assert http(site.port, headers=[host(p), host(p), bearer(tok)]).status == 421
    # absolute-form targets do not get to choose the host either
    assert http(site.port, path=f"http://evil.example:{p}/", headers=[("Host", "evil.example"), bearer(tok)]).status == 421
    assert http(site.port, path=f"http://127.0.0.1:{p}/", headers=site.ok_headers()).status in (400, 404)


def test_cross_site_browser_requests_are_refused_even_with_credentials(site):
    tok = site.token
    for sfs, want in (("cross-site", 403), ("same-site", 403), ("same-origin", 200), ("none", 200)):
        assert http(site.port, headers=[host(site.port), cookie(tok), ("Sec-Fetch-Site", sfs)]).status == want, sfs
    for origin, want in (("http://evil.example", 403), ("null", 403), (f"http://127.0.0.1:{site.port + 1}", 403),
                         (f"http://127.0.0.1:{site.port}", 200), (f"http://localhost:{site.port}", 200)):
        assert http(site.port, headers=[host(site.port), cookie(tok), ("Origin", origin)]).status == want, origin


# --- methods ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", "PATCH", "OPTIONS", "TRACE", "CONNECT", "PROPFIND",
                                    "MKCOL", "get", "Get", "HEAD2", "FOO"])
def test_only_get_and_head_are_allowed(site, method):
    for headers in (site.ok_headers(("Content-Length", "0")), [host(site.port)]):
        r = http(site.port, method=method, headers=headers)
        assert r.status == 405, method
        assert r.h("allow") == "GET, HEAD"
        assert site.run_id not in r.text


def test_head_matches_get_without_a_body(site):
    for path in ("/", f"/runs/{site.run_id}/", f"/runs/{site.run_id}/report.json"):
        g_ = http(site.port, path=path, headers=site.ok_headers())
        h_ = http(site.port, method="HEAD", path=path, headers=site.ok_headers())
        assert g_.status == h_.status == 200
        assert h_.body == b""
        assert h_.h("content-length") == g_.h("content-length") == str(len(g_.body))
        assert h_.h("content-type") == g_.h("content-type")


# --- routes and content ----------------------------------------------------------------------------------------

def test_index_lists_real_runs_only_and_escapes_their_titles(site):
    r = http(site.port, headers=site.ok_headers())
    a = assert_safe_page(r.text)
    assert site.run_id in a.text and "run-hostile" in a.text and "run-jsononly" in a.text
    assert "<script>alert('title')</script>" in a.text  # shown as text
    assert "<script" not in r.text.replace("&lt;script", "")
    assert "run-link" not in r.text  # symlinked run dirs are not listed
    assert ".ui_token" not in r.text and site.token not in r.text and CANARY_OUTSIDE not in r.text
    hrefs = {v for t, k, v in a.attrs if t == "a"}
    assert f"/runs/{site.run_id}/" in hrefs and f"/runs/{site.run_id}/report.json" in hrefs


def test_report_md_is_rendered_as_escaped_html(site):
    r = http(site.port, path="/runs/run-hostile/", headers=site.ok_headers())
    assert r.status == 200 and r.h("content-type") == "text/html; charset=utf-8"
    a = assert_safe_page(r.text)
    assert "script" not in {t for t in a.tags}
    assert not any(k.startswith("on") or k in ("src", "style") for _, k, _ in a.attrs)
    for payload in XSS[:3] + ["<b>c</b>", "<script>x</script>", "<u>u</u>"]:
        assert payload in a.text, payload  # every payload survives as visible text, never as markup
    assert CANARY_REPORT in a.text
    assert "javascript:" not in " ".join(v or "" for _, _, v in a.attrs)
    real = http(site.port, path=f"/runs/{site.run_id}", headers=site.ok_headers())
    ra = assert_safe_page(real.text)
    assert {"h1", "h2", "table", "li"} <= set(ra.tags)  # structure is kept, not dumped as one block
    assert "Caveats" in ra.text


def test_raw_report_files_are_served_byte_for_byte_with_inert_types(site):
    run = site.out / site.run_id
    r = http(site.port, path=f"/runs/{site.run_id}/report.json", headers=site.ok_headers())
    assert r.status == 200 and r.h("content-type") == "application/json" and r.body == (run / "report.json").read_bytes()
    r = http(site.port, path=f"/runs/{site.run_id}/report.md", headers=site.ok_headers())
    assert r.status == 200 and r.h("content-type") == "text/plain; charset=utf-8"
    assert r.body == (run / "report.md").read_bytes()
    r = http(site.port, path="/runs/run-hostile/report.md", headers=site.ok_headers())
    assert r.h("content-type") == "text/plain; charset=utf-8" and r.h("x-content-type-options") == "nosniff"


def test_missing_and_odd_routes_are_404(site):
    for path in ("/runs/", "/runs", "/runs/run-nope/", "/runs/run-jsononly/", "/runs/run-jsononly/report.md",
                 f"/runs/{site.run_id}/plan.json", f"/runs/{site.run_id}/answers.jsonl", "/cost.jsonl",
                 f"/runs/{site.run_id}/report.json/", f"/runs/{site.run_id}//report.json", "/index.html",
                 "/favicon.ico", f"/RUNS/{site.run_id}/"):
        assert http(site.port, path=path, headers=site.ok_headers()).status == 404, path


TRAVERSALS = [
    "/../outside/secret.txt", "/runs/../../outside/secret.txt", "/runs/..%2f..%2foutside%2fsecret.txt",
    "/runs/%2e%2e/%2e%2e/outside/secret.txt", "/runs/%2e%2e/report.json", "/.ui_token", "/runs/.ui_token",
    "/runs/../.ui_token", "/runs/x/../../.ui_token", "/runs/run-hostile/../../.ui_token", "//etc/passwd",
    "/etc/passwd", "/runs/..", "/runs/.", "/runs/~/report.md", "/runs/run-hostile/report.json/../../../.ui_token",
    "/runs/run-hostile\\..\\..\\.ui_token", "/runs/run-hostile/report.md%00", "/runs/run-hostile/report.md\x00",
    "/runs//etc/passwd/report.json", "/runs/%2Fetc%2Fpasswd/report.md", "/runs/run-link/", "/runs/run-link/report.md",
    "/runs/run-link/report.json", "/runs/run-symfile/report.md", "/runs/run-symfile/report.json",
    "/runs/run-symfile/", "/runs/..%c0%af..%c0%afoutside/report.md", "/runs/%252e%252e/report.md",
    "/runs/run-hostile/./report.md", "/./", "/runs/.ui_token/report.json", "/runs/.hidden/report.md",
]


@pytest.mark.parametrize("path", TRAVERSALS)
def test_path_traversal_and_symlinks_never_escape_or_reach_the_token(site, path):
    r = http(site.port, path=path, headers=site.ok_headers())
    assert r.status in (400, 404), (path, r.status)
    assert CANARY_OUTSIDE not in r.text and site.token not in r.text and "root:" not in r.text


def test_a_fifo_in_place_of_a_report_does_not_hang_the_server(site):
    t0 = time.monotonic()
    r = http(site.port, path="/runs/run-fifo/report.md", headers=site.ok_headers())
    assert r.status == 404 and time.monotonic() - t0 < 3
    r = http(site.port, path="/runs/run-fifo/", headers=site.ok_headers())
    assert r.status == 404


def _counting_os_read(monkeypatch) -> list[int]:
    """Count every byte the server reads from files while patched (sockets use recv, not os.read)."""
    counts: list[int] = []
    real = os.read

    def counting(fd, n):
        data = real(fd, n)
        counts.append(len(data))
        return data

    monkeypatch.setattr(os, "read", counting)
    return counts


def test_the_index_reads_no_report_md_and_skips_an_oversized_report_json(tmp_path, monkeypatch):
    """GET / must not cost the total size of every report: report.md is only checked for, and report.json is read
    only when it is small enough to summarise. A large report is still listed and still served on its own route."""
    out = tmp_path / "out"
    for i in range(3):
        d = out / f"run-big{i}"
        d.mkdir(parents=True)
        (d / "report.md").write_bytes(b"# big\n" + b"x" * (3 << 20))
        doc = {"idea": {"title": f"Big {i}"}, "status": "ok", "pad": "y" * (3 << 20)}
        (d / "report.json").write_text(json.dumps(doc))
    small = out / "run-small"
    small.mkdir()
    (small / "report.md").write_text("# small\n")
    (small / "report.json").write_text(json.dumps({"idea": {"title": "Small one"}, "status": "ok"}))
    srv, t = start(out)
    tok = srv.token_path.read_text().strip()
    try:
        counts = _counting_os_read(monkeypatch)
        r = http(srv.port, headers=[host(srv.port), bearer(tok)])
        read = sum(counts)
        monkeypatch.undo()
        a = assert_safe_page(r.text)
        assert r.status == 200 and "Small one" in a.text
        for i in range(3):
            assert f"run-big{i}" in a.text and f"/runs/run-big{i}/" in {v for t_, k, v in a.attrs if t_ == "a"}
        assert a.text.count("too large to summarise") == 3
        assert read < 4096, read  # only the small report.json; before, about 18 MiB on every index request
        big = http(srv.port, path="/runs/run-big1/report.json", headers=[host(srv.port), bearer(tok)])
        assert big.status == 200 and big.body == (out / "run-big1" / "report.json").read_bytes()
    finally:
        stop(srv, t)


def test_a_run_dir_removed_while_the_index_reads_it_is_skipped_not_a_500(tmp_path, monkeypatch):
    """A run directory deleted mid-listing (here: right after its report.json is read) must not fail the index."""
    out = tmp_path / "out"
    for name in ("run-stays", "run-goes"):
        d = out / name
        d.mkdir(parents=True)
        (d / "report.md").write_text(f"# {name}\n")
        (d / "report.json").write_text(json.dumps({"idea": {"title": name}, "status": "ok"}))
    gone = out / "run-goes"
    real = os.read

    def read_then_remove(fd, n):
        data = real(fd, n)
        if b'"run-goes"' in data and gone.exists():
            shutil.rmtree(gone)
        return data

    srv, t = start(out)
    tok = srv.token_path.read_text().strip()
    try:
        monkeypatch.setattr(os, "read", read_then_remove)
        r = http(srv.port, headers=[host(srv.port), bearer(tok)])
        monkeypatch.undo()
        assert not gone.exists()  # the race did happen
        assert r.status == 200, r.status
        assert "run-stays" in assert_safe_page(r.text).text
    finally:
        stop(srv, t)


# --- response headers ------------------------------------------------------------------------------------------

def _assert_security_headers(r: Resp) -> None:
    csp = r.h("content-security-policy") or ""
    assert csp.startswith("default-src 'none'"), csp
    for d in ("frame-ancestors 'none'", "base-uri 'none'", "form-action 'none'"):
        assert d in csp, d
    assert "unsafe-inline" not in csp and "unsafe-eval" not in csp and "http" not in csp and "*" not in csp
    assert r.h("x-content-type-options") == "nosniff"
    assert r.h("referrer-policy") == "no-referrer"
    assert r.h("cache-control") == "no-store"
    assert r.h("x-frame-options") == "DENY"
    assert r.h("cross-origin-resource-policy") == "same-origin"
    assert not [k for k, _ in r.headers if k.startswith("access-control-")]
    assert r.h("content-type") and "set-cookie" not in {k for k, _ in r.headers}
    assert "python" not in (r.h("server") or "").lower()


def test_security_headers_are_on_every_response(site):
    tok = site.token
    cases = [
        (200, http(site.port, headers=site.ok_headers())),
        (200, http(site.port, path=f"/runs/{site.run_id}/report.json", headers=site.ok_headers())),
        (200, http(site.port, path=f"/runs/{site.run_id}/report.md", headers=site.ok_headers())),
        (400, http(site.port, path="/?a=1", headers=site.ok_headers())),
        (401, http(site.port, headers=[host(site.port)])),
        (403, http(site.port, headers=[host(site.port), bearer(tok), ("Sec-Fetch-Site", "cross-site")])),
        (404, http(site.port, path="/nope", headers=site.ok_headers())),
        (405, http(site.port, method="POST", headers=site.ok_headers())),
        (421, http(site.port, headers=[("Host", "evil.example"), bearer(tok)])),
        (400, send_raw(site.port, b"GARBAGE\r\n\r\n")),
        (400, send_raw(site.port, b"GET /\r\n\r\n")),  # HTTP/0.9: refused, and still answered with headers
        (505, send_raw(site.port, b"GET / HTTP/2.0\r\n\r\n")),
        (400, send_raw(site.port, b"GET / HTTPX/1.1\r\n\r\n")),
        (414, send_raw(site.port, b"GET /" + b"a" * (65537 - 5))),
        (431, send_raw(site.port, b"GET / HTTP/1.1\r\n" + b"".join(b"X-%d: y\r\n" % i for i in range(120)) + b"\r\n")),
    ]
    for want, r in cases:
        assert r.status == want, (want, r.status)
        _assert_security_headers(r)


def test_csp_allows_exactly_the_one_inline_style_and_no_external_assets(site):
    for path in ("/", f"/runs/{site.run_id}/", "/runs/run-hostile/"):
        r = http(site.port, path=path, headers=site.ok_headers())
        a = assert_safe_page(r.text)
        css = "".join(a.styles)
        digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
        assert f"style-src 'sha256-{digest}'" in r.h("content-security-policy")
        assert "url(" not in css and "@import" not in css
        assert not [v for _, k, v in a.attrs if k in ("src", "srcset", "action", "data")]


# --- logging, printing, robustness -----------------------------------------------------------------------------

def test_the_server_never_logs_or_prints_the_token(site, capfd):
    tok = site.token
    http(site.port, path=f"/?token={tok}", headers=[host(site.port)])
    http(site.port, path=f"/runs/{tok}/report.md", headers=site.ok_headers())
    http(site.port, headers=[host(site.port), bearer(tok + "x")])
    http(site.port, method="POST", path=f"/{tok}", headers=site.ok_headers())
    send_raw(site.port, f"GET /{tok} HTTP/9.9\r\n\r\n".encode())
    send_raw(site.port, f"BAD {tok}\r\n\r\n".encode())
    out = capfd.readouterr()
    assert tok not in out.out and tok not in out.err


def test_serve_prints_the_url_and_token_path_but_never_the_token(tmp_path, capfd):
    ready = threading.Event()
    box = {}

    def on_ready(srv):
        box["srv"] = srv
        ready.set()

    t = threading.Thread(target=web.serve, args=(tmp_path / "out",), kwargs={"port": 0, "on_ready": on_ready},
                         daemon=True)
    t.start()
    assert ready.wait(5)
    srv = box["srv"]
    tok = srv.token_path.read_text().strip()
    assert http(srv.port, headers=[host(srv.port), bearer(tok)]).status == 200
    srv.shutdown()
    t.join(5)
    assert not t.is_alive()
    out = capfd.readouterr()
    assert str(srv.token_path) in out.out and srv.url in out.out
    assert tok not in out.out and tok not in out.err
    assert not srv.token_path.exists()


def test_serve_takes_on_ready_as_its_third_argument_and_host_by_keyword_only(tmp_path):
    """The documented signature is serve(out_dir, port=8765, on_ready=None). A callback passed third must be the
    callback, never mistaken for the bind host; host stays a keyword so it cannot be set by position."""
    ready = threading.Event()
    box = {}

    def on_ready(srv):
        box["srv"] = srv
        ready.set()

    t = threading.Thread(target=web.serve, args=(tmp_path / "out", 0, on_ready), daemon=True)
    t.start()
    assert ready.wait(5), "on_ready, passed by position, was never called"
    box["srv"].shutdown()
    t.join(5)
    assert not t.is_alive()
    with pytest.raises(TypeError):
        web.serve(tmp_path / "out2", 0, None, web.LOOPBACK)
    assert not (tmp_path / "out2" / ".ui_token").exists()


def test_sigterm_stops_a_real_serve_process_cleanly_and_removes_the_token(tmp_path):
    import signal
    import subprocess
    import sys

    out = tmp_path / "out"
    code = ("import sys; from pathlib import Path; from ideasim import web; "
            "web.serve(Path(sys.argv[1]), port=0)")
    p = subprocess.Popen([sys.executable, "-c", code, str(out)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    try:
        deadline = time.monotonic() + 10
        while not (out / ".ui_token").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        tok = (out / ".ui_token").read_text().strip()
        port = int(p.stdout.readline().rsplit(":", 1)[1].strip(" /\n"))
        assert http(port, headers=[host(port), bearer(tok)]).status == 200
        p.send_signal(signal.SIGTERM)
        rc = p.wait(10)
        rest, err = p.communicate()
    finally:
        if p.poll() is None:
            p.kill()
    assert rc == 0
    assert not (out / ".ui_token").exists()
    assert tok not in rest + err


def test_an_idle_client_neither_blocks_others_nor_holds_a_thread_forever(tmp_path):
    srv, t = start(tmp_path / "out", timeout=0.5)
    tok = srv.token_path.read_text().strip()
    try:
        idle = socket.create_connection(("127.0.0.1", srv.port), timeout=5)
        t0 = time.monotonic()
        assert http(srv.port, headers=[host(srv.port), bearer(tok)]).status == 200
        assert time.monotonic() - t0 < 2
        idle.settimeout(5)
        assert idle.recv(1024) == b""  # the server hung up on the idle connection
        idle.close()
    finally:
        stop(srv, t)


def _hung_up(s: socket.socket, wait: float) -> bool:
    """True if the server closed this connection within `wait` seconds (EOF or reset), reading any reply first."""
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if not select.select([s], [], [], max(0.0, end - time.monotonic()))[0]:
            return False
        try:
            if s.recv(65536) == b"":
                return True
        except OSError:
            return True
    return False


def test_a_client_that_drips_its_request_is_cut_off_at_the_deadline(tmp_path):
    """The socket timeout alone resets on every byte, so one byte every 0.25 s would hold a thread forever. The
    request as a whole gets the server's timeout (1 s here); the server hangs up well before 4 s of dripping."""
    srv, t = start(tmp_path / "out", timeout=1.0)
    try:
        s = socket.create_connection(("127.0.0.1", srv.port), timeout=5)
        req = f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\nX-Pad: ".encode() + b"a" * 400  # never finishes
        t0, cut = time.monotonic(), None
        for i in range(len(req)):
            try:
                s.sendall(req[i:i + 1])
            except OSError:
                cut = time.monotonic() - t0
                break
            if _hung_up(s, 0.25):
                cut = time.monotonic() - t0
                break
            if time.monotonic() - t0 > 4:
                break
        s.close()
        assert cut is not None, "the server was still reading a dripped request after 4 s"
        assert 0.8 < cut < 2.5, cut
        tok = srv.token_path.read_text().strip()
        assert http(srv.port, headers=[host(srv.port), bearer(tok)]).status == 200
    finally:
        stop(srv, t)


def test_connections_over_the_cap_get_a_503_at_once_and_slots_free_up(tmp_path):
    """A local process cannot pile up handler threads: past max_connections the server answers 503 (with the same
    security headers) and hangs up without starting a thread; when the held connections end, service resumes."""
    srv, t = start(tmp_path / "out", timeout=5.0, max_connections=3)
    tok = srv.token_path.read_text().strip()
    held = []
    try:
        held = [socket.create_connection(("127.0.0.1", srv.port), timeout=5) for _ in range(3)]
        time.sleep(0.3)  # let the server accept all three and start their threads
        t0 = time.monotonic()
        with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as extra:  # sends nothing: reads the 503
            r = read_resp(extra)
        assert r.status == 503 and time.monotonic() - t0 < 1.0
        _assert_security_headers(r)
        assert tok not in r.text
        for s in held:
            s.close()
        deadline, status = time.monotonic() + 3, None
        while time.monotonic() < deadline and status != 200:
            status = http(srv.port, headers=[host(srv.port), bearer(tok)]).status
            time.sleep(0.05)
        assert status == 200
    finally:
        for s in held:
            s.close()
        stop(srv, t)


def _interrupt_inside_start(monkeypatch, wait_for_handler: bool) -> list[threading.Thread]:
    """Make the accept loop's Thread.start() raise KeyboardInterrupt, as SIGTERM does when it lands there, once the
    handler thread has started; with wait_for_handler, only after that thread has finished (slot freed and all).
    Returns the handler threads."""
    handlers: list[threading.Thread] = []
    done = threading.Event()
    real_thread = web.UIServer.process_request_thread

    def recorded(self, request, client_address):
        handlers.append(threading.current_thread())
        try:
            real_thread(self, request, client_address)
        finally:
            done.set()

    real_start = socketserver.ThreadingMixIn.process_request

    def start_then_interrupt(self, request, client_address):
        real_start(self, request, client_address)
        if wait_for_handler:
            assert done.wait(5)
        raise KeyboardInterrupt

    monkeypatch.setattr(web.UIServer, "process_request_thread", recorded)
    monkeypatch.setattr(socketserver.ThreadingMixIn, "process_request", start_then_interrupt)
    return handlers


def _serve_one_request_until_interrupted(srv: web.UIServer) -> None:
    tok = srv.token_path.read_text().strip()

    def client():
        with contextlib.suppress(Exception):  # the server may hang up mid-reply; this test checks the server
            http(srv.port, headers=[host(srv.port), bearer(tok)])

    guard = threading.Timer(5, srv.shutdown)  # a server that keeps serving fails the test, it does not hang it
    threading.Thread(target=client, daemon=True).start()
    guard.start()
    try:
        with pytest.raises(KeyboardInterrupt):
            srv.serve_forever(poll_interval=0.05)
    finally:
        guard.cancel()


def _all_slots_free_once(srv: web.UIServer, n: int) -> bool:
    got = [srv._slots.acquire(blocking=False) for _ in range(n + 1)]
    return got == [True] * n + [False]


def test_an_interrupt_that_lands_after_the_handler_thread_finished_still_stops_the_server(tmp_path, monkeypatch):
    """SIGTERM can land inside Thread.start() after the handler thread has served its request and freed its slot.
    The server must still stop. It once freed the slot a second time there: the BoundedSemaphore raised ValueError,
    which replaced the interrupt, and the stdlib's accept loop logged it and went on serving (1 SIGTERM stop in 60
    hung)."""
    _interrupt_inside_start(monkeypatch, wait_for_handler=True)
    srv = web.make_server(tmp_path / "out", port=0, max_connections=2)
    try:
        _serve_one_request_until_interrupted(srv)
    finally:
        srv.server_close()
    assert _all_slots_free_once(srv, 2)


def test_an_interrupt_that_lands_while_the_handler_thread_runs_frees_its_slot_once(tmp_path, monkeypatch):
    """The other order: the interrupt lands while the handler thread is still serving. The slot is freed once, by
    whichever thread gets there first, and the handler thread does not fail on a second release."""
    go = threading.Event()
    real_finish = web.UIServer.finish_request

    def held_finish(self, request, client_address):
        go.wait(5)
        real_finish(self, request, client_address)

    monkeypatch.setattr(web.UIServer, "finish_request", held_finish)
    thread_errors: list = []
    monkeypatch.setattr(threading, "excepthook", lambda a: thread_errors.append((a.thread, a.exc_type)))
    started = _interrupt_inside_start(monkeypatch, wait_for_handler=False)
    srv = web.make_server(tmp_path / "out", port=0, max_connections=2)
    try:
        _serve_one_request_until_interrupted(srv)
        go.set()
        for th in started:
            th.join(5)
    finally:
        srv.server_close()
    assert started and [e for th, e in thread_errors if th in started] == []
    assert _all_slots_free_once(srv, 2)


def test_a_handler_thread_that_cannot_start_gives_its_slot_back(tmp_path, monkeypatch):
    """When no thread can be started for a connection, the accept loop logs it and goes on serving; the slot that
    connection took must be free again, or each such failure would shrink the server for good."""
    def cannot_start(self, request, client_address):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(socketserver.ThreadingMixIn, "process_request", cannot_start)
    srv, t = start(tmp_path / "out", max_connections=2)
    tok = srv.token_path.read_text().strip()
    try:
        with contextlib.suppress(Exception):  # the server hangs up on this connection
            http(srv.port, headers=[host(srv.port), bearer(tok)])
    finally:
        stop(srv, t)
    assert _all_slots_free_once(srv, 2)

def test_concurrent_requests_all_succeed(site):
    results = []

    def one():
        results.append(http(site.port, path=f"/runs/{site.run_id}/report.json", headers=site.ok_headers()).status)

    threads = [threading.Thread(target=one) for _ in range(24)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(10)
    assert results == [200] * 24


# --- markdown renderer -----------------------------------------------------------------------------------------

def test_render_markdown_structure():
    md = "# Title\n\nSome **bold** and `code`.\n\n## List\n\n- one\n- two\n\n| a | b |\n|---|---|\n| 1 | 2 |\n"
    a = audit(web.render_markdown(md))
    assert a.tags == ["h1", "p", "strong", "code", "h2", "ul", "li", "li", "table", "thead", "tr", "th", "th",
                      "tbody", "tr", "td", "td"]
    assert a.nested_ok and not a.attrs


markdownish = st.text(alphabet=st.sampled_from(list("#*-|`<>&\"'= \n\tab1/:;!\\[]()\r")), max_size=300)


@given(st.one_of(st.text(max_size=300), markdownish))
@settings(max_examples=400, deadline=None)
def test_property_render_markdown_emits_only_safe_tags_and_keeps_every_letter(md):
    frag = web.render_markdown(md)
    a = audit(frag)
    assert set(a.tags) <= FRAGMENT_TAGS
    assert a.attrs == [] and a.nested_ok and not a.stack and not a.other
    keep = re.compile(r"[^A-Za-z0-9]")
    assert keep.sub("", a.text) == keep.sub("", md)


# --- the fuzz: nothing but the exact token ever gets a 200 -----------------------------------------------------

HEADER_CHARS = st.characters(blacklist_characters="\r\n", blacklist_categories=("Cs",))
PATH_CHARS = st.characters(blacklist_categories=("Cs", "Cc", "Zs", "Zl", "Zp"))
COOKIE_CHARS = st.sampled_from([chr(c) for c in range(0x21, 0x7F) if chr(c) not in '";,\\'])


@dataclass
class FuzzReq:
    method: str
    path: str
    version: str
    host: str | None
    host2: str | None
    auth: list[tuple[str, str, str]]  # (kind, a, b): bearer(scheme, cand) | basic(user, cand) | raw(value, "")
    cookies: list[tuple[str, str]] | None
    extra: list[tuple[str, str]]
    sec_fetch_site: str | None
    origin: str | None

    def wire(self) -> bytes:
        h: list[tuple[str, str]] = []
        if self.host is not None:
            h.append(("Host", self.host))
        if self.host2 is not None:
            h.append(("Host", self.host2))
        for kind, a, b in self.auth:
            if kind == "bearer":
                h.append(("Authorization", f"{a} {b}"))
            elif kind == "basic":
                h.append(("Authorization", "Basic " + base64.b64encode(f"{a}:{b}".encode()).decode()))
            else:
                h.append(("Authorization", a))
        if self.cookies is not None:
            h.append(("Cookie", "; ".join(f"{n}={v}" for n, v in self.cookies)))
        h += self.extra
        if self.sec_fetch_site is not None:
            h.append(("Sec-Fetch-Site", self.sec_fetch_site))
        if self.origin is not None:
            h.append(("Origin", self.origin))
        lines = [f"{self.method} {self.path} {self.version}"] + [f"{k}: {v}" for k, v in h]
        return ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")

    def should_pass(self, port: int, token: str, valid_paths: set[str]) -> bool:
        """Spec model, not a copy of the server: every condition below is one line of the slice brief or an RFC."""
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        sent = [x.lstrip(" \t") for x in (self.host, self.host2) if x is not None]  # RFC 9110: leading OWS is no part
        host_ok = len(sent) == 1 and sent[0].isascii() and sent[0].lower() in hosts
        fetch_ok = self.sec_fetch_site in (None, "same-origin", "none") and \
            self.origin in (None, f"http://127.0.0.1:{port}", f"http://localhost:{port}")
        creds = []
        for kind, a, b in self.auth:
            if kind == "bearer" and a.lower() == "bearer":
                creds.append(b)
            elif kind == "basic":
                creds.append(b)
        if len(self.auth) > 1:
            return False
        creds += [v for n, v in (self.cookies or []) if n == web.COOKIE_NAME]
        return (self.method in ("GET", "HEAD") and host_ok and fetch_ok and self.path in valid_paths
                and token in creds)


def weighted(*pairs: tuple[int, st.SearchStrategy]) -> st.SearchStrategy:
    """Pick a branch with the given weights (one_of collapses repeated branches, so it cannot weight)."""
    return st.sampled_from([s for w, s in pairs for _ in range(w)]).flatmap(lambda s: s)


def _fuzz_strategy(site: Site) -> st.SearchStrategy[FuzzReq]:
    tok, port, rid = site.token, site.port, site.run_id
    valid_paths = ["/", f"/runs/{rid}", f"/runs/{rid}/", f"/runs/{rid}/report.md", f"/runs/{rid}/report.json",
                   "/runs/run-hostile/", "/runs/run-hostile/report.json"]
    mutated = st.one_of(
        st.sampled_from([tok[:-1], tok + "A", "A" + tok, tok[1:], tok.swapcase(), tok[::-1], tok + tok, "Z" * 43,
                         tok.upper(), tok.lower()]),
        st.integers(0, len(tok) - 1).map(lambda i: tok[:i] + ("A" if tok[i] != "A" else "B") + tok[i + 1:]),
    )
    cand = weighted((3, st.just(tok)), (2, mutated), (1, st.text(HEADER_CHARS, max_size=50)))
    cookie_cand = weighted((3, st.just(tok)), (2, mutated), (1, st.text(COOKIE_CHARS, max_size=50)))
    good_host = st.sampled_from([f"127.0.0.1:{port}", f"localhost:{port}", f"LocalHost:{port}"])
    bad_host = st.one_of(st.sampled_from(["evil.example", f"evil.example:{port}", "127.0.0.1", "localhost",
                                          f"127.0.0.1:{port + 1}", f"[::1]:{port}", f"127.0.0.1:{port}.evil.example",
                                          f"0.0.0.0:{port}", f"127.0.0.1:{port} ", ""]),
                         st.text(HEADER_CHARS, max_size=30))
    good_path = st.sampled_from(valid_paths)
    bad_path = st.one_of(st.sampled_from(TRAVERSALS + [f"http://127.0.0.1:{port}/", "*", "/runs/run-link/"]),
                         st.text(PATH_CHARS, max_size=40).map(lambda s: "/" + s), st.text(PATH_CHARS, max_size=40))
    path = weighted((5, good_path),
                    (1, st.tuples(good_path, st.sampled_from(["token", "ideasim_token", "access_token"]),
                                  st.one_of(st.just(tok), mutated)).map(lambda t: f"{t[0]}?{t[1]}={t[2]}")),
                    (2, bad_path))
    method = weighted((6, st.sampled_from(["GET", "GET", "GET", "HEAD"])),
                      (1, st.sampled_from(["POST", "PUT", "DELETE", "OPTIONS", "TRACE", "PATCH", "get", "Get"])),
                      (1, st.text(st.sampled_from("ABCDEFGHIJKLMNOPQRSTUVWXYZ"), min_size=1, max_size=8)))
    bearer_ = st.tuples(st.just("bearer"), st.sampled_from(["Bearer"] * 5 + ["bearer", "BEARER", "Token", "Basic"]),
                        cand)
    basic_ = st.tuples(st.just("basic"), st.text(st.characters(blacklist_characters=":", blacklist_categories=("Cs",)),
                                                 max_size=10), cand)
    raw_ = st.tuples(st.just("raw"), st.text(HEADER_CHARS, max_size=60), st.just(""))
    one_auth = weighted((3, bearer_), (2, basic_), (1, raw_))
    auth = weighted((2, st.just([])), (6, st.lists(one_auth, min_size=1, max_size=1)),
                    (1, st.lists(one_auth, min_size=2, max_size=2)))
    cookie_names = st.sampled_from([web.COOKIE_NAME, web.COOKIE_NAME, "IDEASIM_TOKEN", "ideasim-token", "token",
                                    web.COOKIE_NAME[:-1], web.COOKIE_NAME + "2", "x"])
    cookies = weighted((2, st.none()), (1, st.lists(st.tuples(cookie_names, cookie_cand), min_size=1, max_size=3)))
    extra = st.lists(st.tuples(st.sampled_from(BYPASS_HEADERS),
                               st.one_of(st.just(tok), st.just(f"Bearer {tok}"), st.just(f"127.0.0.1:{port}"),
                                         st.just(f"/runs/{rid}/report.json"), st.text(HEADER_CHARS, max_size=30))),
                     max_size=3)
    return st.builds(
        FuzzReq,
        method=method, path=path, version=st.sampled_from(["HTTP/1.1", "HTTP/1.0"]),
        host=weighted((8, good_host), (2, bad_host), (1, st.none())),
        host2=weighted((10, st.none()), (1, good_host), (1, bad_host)),
        auth=auth, cookies=cookies, extra=weighted((3, st.just([])), (1, extra)),
        sec_fetch_site=weighted((4, st.none()),
                                (1, st.sampled_from(["same-origin", "none", "cross-site", "same-site"]))),
        origin=weighted((4, st.none()), (1, st.sampled_from([f"http://127.0.0.1:{port}", f"http://localhost:{port}",
                                                             "http://evil.example", "null"]))),
    )


# Not derandomized on purpose: each gate run tries 1000 new requests. A failure is reproducible from what it prints:
# the falsifying FuzzReq (the request is a pure function of it) and, with print_blob, an @reproduce_failure line.
@given(data=st.data())
@settings(max_examples=1000, deadline=None, print_blob=True,
          suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
def test_fuzz_nothing_but_the_exact_token_ever_gets_a_200(site, data):
    if "fuzz" not in site.extra:
        site.extra["fuzz"] = _fuzz_strategy(site)
    req = data.draw(site.extra["fuzz"])
    rid = site.run_id
    valid = {"/", f"/runs/{rid}", f"/runs/{rid}/", f"/runs/{rid}/report.md", f"/runs/{rid}/report.json",
             "/runs/run-hostile/", "/runs/run-hostile/report.json"}
    r = send_raw(site.port, req.wire())
    expect = req.should_pass(site.port, site.token, valid)
    event(f"status {r.status}")
    assert (r.status == 200) == expect, (r.status, req)
    _assert_security_headers(r)
    assert site.token not in r.text and CANARY_OUTSIDE not in r.text
    if r.status != 200:
        assert CANARY_REPORT not in r.text and rid not in r.text
    elif req.method == "HEAD":
        assert r.body == b""
