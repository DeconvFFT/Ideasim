"""Local web UI: a read-only view of run reports, for the owner's browser only.

Threat model: other local users, other local processes, and any web page open in the owner's browser (cross-site
requests, DNS rebinding). Defences, each one cheap and each one tested:

- Binds 127.0.0.1 and refuses any other address, so nothing off the machine can connect.
- A fresh token per server, `secrets.token_urlsafe(32)`, written to `<out>/.ui_token` with mode 0600 and never
  printed or logged. Every request must carry it, as `Authorization: Bearer`, as the password of HTTP Basic auth
  (the only way a browser can send a header without script), or as the `ideasim_token` cookie. Never in a URL:
  query strings are refused, because URLs end up in history and logs. Compared with `hmac.compare_digest`.
- Host must be `127.0.0.1:<port>` or `localhost:<port>` (DNS rebinding); `Sec-Fetch-Site` and `Origin`, when a
  browser sends them, must say same-origin (cross-site requests that ride on cached credentials).
- GET and HEAD only. No state changes, so nothing to forge.
- No filesystem path is ever built from the URL: a fixed route table matches the raw request target, run ids are
  `[A-Za-z0-9_-]`, and files are opened relative to directory fds with O_NOFOLLOW, regular files only, size-capped.
- Markdown is escaped first and then given a few tags with no attributes, so report text cannot become markup.
- Strict headers on every response, including stdlib error pages: CSP `default-src 'none'` plus the hash of the one
  inline stylesheet, nosniff, no-referrer, no-store, frame denial, same-origin CORP; no CORS headers at all.
- No external assets, no access log, no name lookups (the stdlib's reverse-DNS `getfqdn` at bind is skipped).
- Bounded per client: a whole request must arrive within the timeout (a per-read timeout alone restarts on every
  byte), and past MAX_CONNECTIONS open connections the server answers 503 without starting another thread.
"""
from __future__ import annotations

import base64
import binascii
import contextlib
import hashlib
import hmac
import html
import io
import json
import os
import re
import secrets
import signal
import socket
import socketserver
import stat
import sys
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Iterable

LOOPBACK = "127.0.0.1"
TOKEN_FILE = ".ui_token"
COOKIE_NAME = "ideasim_token"
MAX_FILE_BYTES = 16 * 1024 * 1024
INDEX_JSON_MAX_BYTES = 1024 * 1024  # a larger report.json is listed without its title, not parsed on every GET /
REQUEST_TIMEOUT_S = 10.0
MAX_CONNECTIONS = 64  # a browser opens about 6 per host; the cap only bounds threads a local process can pile up
RUN_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}"
RUN_ID_RE = re.compile(RUN_ID)
ROUTE_VIEW = re.compile(rf"/runs/({RUN_ID})/?")
ROUTE_FILE = re.compile(rf"/runs/({RUN_ID})/report\.(md|json)")
FILE_TYPES = {"md": "text/plain; charset=utf-8", "json": "application/json"}

CSS = (
    "body{font:15px/1.5 system-ui,sans-serif;max-width:62rem;margin:2rem auto;padding:0 1rem;color:#1b1b1b;"
    "background:#fff}table{border-collapse:collapse;margin:1rem 0}th,td{border:1px solid #ccc;padding:.25rem .5rem;"
    "text-align:left;vertical-align:top}code{background:#f2f2f2;padding:0 .2rem}nav{margin-bottom:1rem}"
    "a{color:#0645ad}@media (prefers-color-scheme:dark){body{background:#121212;color:#e8e8e8}th,td{border-color:#444}"
    "code{background:#262626}a{color:#8ab4f8}}"
)
CSS_SHA256 = base64.b64encode(hashlib.sha256(CSS.encode()).digest()).decode()
SECURITY_HEADERS = {
    "Content-Security-Policy": f"default-src 'none'; style-src 'sha256-{CSS_SHA256}'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}
CHALLENGES = ('Basic realm="ideasim", charset="UTF-8"', 'Bearer realm="ideasim"')

_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)


# --- markdown, escaped first --------------------------------------------------------------------------------------

_SEP_CELL = re.compile(r"\s*:?-+:?\s*")
_HEADING = re.compile(r"(#{1,6})\s+(.*)")
_ITEM = re.compile(r"\s*[-*]\s+(.*)")


def _inline(text: str) -> str:
    """Escape, then add <code> and <strong>. Code spans are cut out first so the two never interleave."""
    parts = re.split(r"`([^`]+)`", html.escape(text, quote=True))
    out = []
    for k, part in enumerate(parts):
        out.append(f"<code>{part}</code>" if k % 2 else re.sub(r"\*\*([^*]+?)\*\*", r"<strong>\1</strong>", part))
    return "".join(out)


def _indent(line: str) -> int:
    return len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())


def _sublist(items: list[str]) -> str:
    """Items indented under a list item: one nested list, however deep their indent."""
    return "<ul>" + "".join(f"<li>{_inline(x)}</li>" for x in items) + "</ul>" if items else ""


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _table(rows: list[str]) -> str:
    rows = [r for r in rows if not all(_SEP_CELL.fullmatch(c) for c in _cells(r))]
    if not rows:
        return ""
    head = "".join(f"<th>{_inline(c)}</th>" for c in _cells(rows[0]))
    body = "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in _cells(r)) + "</tr>" for r in rows[1:])
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def render_markdown(md: str) -> str:
    """The markdown subset report.md uses (headings, lists with one level of nesting, tables, bold, code) as an
    attribute-free HTML fragment. An item indented two columns or more past the first item of its list nests under the
    item before it.

    Every input character is HTML-escaped before any tag is added, and no tag ever carries an attribute, so no input
    can produce a link, an image, a script or an event handler.
    """
    lines = md.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            out.append("<p>" + " ".join(para) + "</p>")
            para.clear()

    i = 0
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s:
            flush()
            continue
        m = _HEADING.fullmatch(s)
        if m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
            continue
        if s.startswith("|"):
            flush()
            rows = [s]
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            out.append(_table(rows))
            continue
        m = _ITEM.fullmatch(s)
        if m:
            flush()
            top = _indent(lines[i - 1])
            items: list[tuple[str, list[str]]] = [(m.group(1), [])]
            while i < len(lines) and (n := _ITEM.fullmatch(lines[i].strip())):
                if _indent(lines[i]) >= top + 2:
                    items[-1][1].append(n.group(1))
                else:
                    items.append((n.group(1), []))
                i += 1
            out.append("<ul>" + "".join(f"<li>{_inline(x)}{_sublist(sub)}</li>" for x, sub in items) + "</ul>")
            continue
        para.append(_inline(s))
    flush()
    return "\n".join(x for x in out if x)


def _page(title: str, body: str) -> bytes:
    return ("<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head>\n<body>{body}</body></html>\n"
            ).encode("utf-8")


# --- files, opened without following links ------------------------------------------------------------------------

@contextlib.contextmanager
def _run_dir(root: Path, run_id: str):
    """An fd for root/run_id, a real directory: O_NOFOLLOW, so a symlink is refused (OSError), as is a plain file."""
    rfd = os.open(root, os.O_RDONLY | _O_DIRECTORY | _O_CLOEXEC)
    try:
        dfd = os.open(run_id, os.O_RDONLY | _O_DIRECTORY | os.O_NOFOLLOW | _O_CLOEXEC, dir_fd=rfd)
    finally:
        os.close(rfd)
    try:
        yield dfd
    finally:
        os.close(dfd)


def _open_regular(dfd: int, name: str) -> tuple[int, int] | None:
    """(fd, size) of `name` in directory dfd if it is a regular file (not a link, FIFO or device) within
    MAX_FILE_BYTES, else None. O_NONBLOCK keeps a FIFO from hanging the thread; fstat then rejects it."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | _O_CLOEXEC, dir_fd=dfd)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if stat.S_ISREG(st.st_mode) and st.st_size <= MAX_FILE_BYTES:
            return fd, st.st_size
    except OSError:
        pass
    os.close(fd)
    return None


def _read_fd(fd: int, cap: int) -> bytes | None:
    """The file's bytes, or None if it holds more than cap (it may have grown since fstat)."""
    chunks, total = [], 0
    while total <= cap:
        b = os.read(fd, min(1 << 20, cap + 1 - total))
        if not b:
            break
        chunks.append(b)
        total += len(b)
    return b"".join(chunks) if total <= cap else None


def _read_run_file(root: Path, run_id: str, name: str) -> bytes | None:
    """Bytes of root/run_id/name if both are real (non-symlink) entries and the file is a regular file, else None.

    openat with O_NOFOLLOW at each step, so a symlink swapped in between check and use is refused too.
    """
    if not RUN_ID_RE.fullmatch(run_id) or name not in ("report.md", "report.json"):
        return None
    try:
        with _run_dir(root, run_id) as dfd:
            got = _open_regular(dfd, name)
            if got is None:
                return None
            try:
                return _read_fd(got[0], MAX_FILE_BYTES)
            finally:
                os.close(got[0])
    except OSError:
        return None


def _run_summary(root: Path, run_id: str) -> tuple[float, bool, bool, dict] | None:
    """(mtime, has report.md, has report.json, its summary) for a real run directory with a report, else None.

    Everything goes through one directory fd, so a run directory removed or swapped mid-listing is skipped rather
    than failing the index. The index costs one small read per run, not the size of every report: report.md is only
    checked for, and report.json is parsed only up to INDEX_JSON_MAX_BYTES."""
    try:
        with _run_dir(root, run_id) as dfd:
            mtime = os.fstat(dfd).st_mtime
            md = _open_regular(dfd, "report.md")
            if md is not None:
                os.close(md[0])
            js = _open_regular(dfd, "report.json")
            raw = None
            if js is not None:
                try:
                    raw = _read_fd(js[0], INDEX_JSON_MAX_BYTES) if js[1] <= INDEX_JSON_MAX_BYTES else None
                finally:
                    os.close(js[0])
    except OSError:
        return None
    if md is None and js is None:
        return None
    meta: dict = {}
    if js is not None and raw is None:
        meta = {"_big": True}
    elif raw is not None:
        try:
            doc = json.loads(raw)
            meta = doc if isinstance(doc, dict) else {"_bad": True}
        except ValueError:
            meta = {"_bad": True}
    return mtime, md is not None, js is not None, meta


def _runs(root: Path) -> list[tuple[str, bool, bool, dict]]:
    """(run id, has report.md, has report.json, its summary) for each real run directory under root, newest first."""
    try:
        with os.scandir(root) as it:
            names = [e.name for e in it]
    except OSError:
        return []
    found = []
    for name in names:
        if RUN_ID_RE.fullmatch(name) and (info := _run_summary(root, name)) is not None:
            found.append((info[0], name, *info[1:]))
    found.sort(key=lambda t: (-t[0], t[1]))
    return [t[1:] for t in found]


def _index(root: Path) -> bytes:
    rows = []
    for run_id, has_md, has_json, meta in _runs(root):
        rid = html.escape(run_id)
        idea = meta.get("idea") if isinstance(meta.get("idea"), dict) else {}
        fallback = ("(unreadable report.json)" if meta.get("_bad") else
                    "(report.json too large to summarise)" if meta.get("_big") else "")
        title = html.escape(str(idea.get("title", fallback)))
        status = html.escape(str(meta.get("status", "")))
        name = f'<a href="/runs/{rid}/">{rid}</a>' if has_md else rid
        files = (f'<a href="/runs/{rid}/report.md">md</a> ' if has_md else "") + \
            (f'<a href="/runs/{rid}/report.json">json</a>' if has_json else "")
        rows.append(f"<tr><td>{name}</td><td>{title}</td><td>{status}</td><td>{files}</td></tr>")
    table = ("<table><thead><tr><th>Run</th><th>Idea</th><th>Status</th><th>Files</th></tr></thead><tbody>"
             + "".join(rows) + "</tbody></table>") if rows else "<p>No runs in this folder yet.</p>"
    return _page("Idea Sim runs", f"<main><h1>Idea Sim runs</h1>{table}</main>")


def _report_view(run_id: str, md: bytes) -> bytes:
    rid = html.escape(run_id)
    nav = (f'<nav><a href="/">All runs</a> | <a href="/runs/{rid}/report.md">report.md</a> | '
           f'<a href="/runs/{rid}/report.json">report.json</a></nav>')
    return _page(f"Idea Sim {run_id}", nav + "<main>" + render_markdown(md.decode("utf-8", "replace")) + "</main>")


# --- server -------------------------------------------------------------------------------------------------------

def _write_token(out_dir: Path) -> tuple[str, Path]:
    """Write a fresh token to out_dir/.ui_token, mode 0600, atomically and without following a planted symlink."""
    token = secrets.token_urlsafe(32)
    path = out_dir / TOKEN_FILE
    tmp = out_dir / f"{TOKEN_FILE}.{secrets.token_hex(8)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | _O_CLOEXEC, 0o600)
    try:
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, (token + "\n").encode())
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, path)  # replaces a symlink itself, never its target
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return token, path


def _busy_reply() -> bytes:
    body = b"503 Service Unavailable\n"
    head = ["HTTP/1.0 503 Service Unavailable", "Server: ideasim", *(f"{k}: {v}" for k, v in SECURITY_HEADERS.items()),
            "Content-Type: text/plain; charset=utf-8", f"Content-Length: {len(body)}", "Connection: close",
            "Retry-After: 1"]
    return ("\r\n".join(head) + "\r\n\r\n").encode("ascii") + body


BUSY_REPLY = _busy_reply()


class _DeadlineReader(io.RawIOBase):
    """Socket reads for one request, each allowed only the time left until a single deadline. A socket timeout alone
    restarts on every byte, so a client sending a byte a second could hold a thread forever. GET and HEAD carry no
    body, so the whole request is the head and must arrive within the server's timeout."""

    def __init__(self, sock: socket.socket, timeout: float):
        self._sock = sock
        self._deadline = time.monotonic() + timeout

    def readable(self) -> bool:
        return True

    def readinto(self, b) -> int:
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the request did not arrive in time")
        self._sock.settimeout(left)
        return self._sock.recv_into(b)


class UIServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = MAX_CONNECTIONS  # socketserver's backlog of 5 drops SYNs when a browser opens 6 at once

    def __init__(self, out_dir: Path, port: int, timeout: float, max_connections: int = MAX_CONNECTIONS):
        self.out_dir = Path(out_dir).resolve()
        self.request_timeout = timeout
        self._slots = threading.BoundedSemaphore(max_connections)
        self._held: set = set()  # requests that hold a slot; each is freed once (_free_slot)
        self._held_lock = threading.Lock()
        super().__init__((LOOPBACK, port), _Handler)
        self.port = int(self.server_address[1])
        self.url = f"http://{LOOPBACK}:{self.port}/"
        self.allowed_hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        self.allowed_origins = {f"http://{h}" for h in self.allowed_hosts}
        try:
            token, self.token_path = _write_token(self.out_dir)
        except BaseException:
            super().server_close()
            raise
        self._token_bytes = token.encode()

    def server_bind(self) -> None:
        # HTTPServer.server_bind calls socket.getfqdn, a reverse-DNS lookup; the UI never resolves names.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = LOOPBACK, self.server_address[1]

    def token_ok(self, candidate: bytes) -> bool:
        return hmac.compare_digest(candidate, self._token_bytes)

    def process_request(self, request, client_address) -> None:
        """One thread per connection, up to max_connections; past that, a 503 from this thread and a hang-up."""
        if not self._slots.acquire(blocking=False):
            self._busy(request)
            return
        with self._held_lock:
            self._held.add(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            # This can be SIGTERM's KeyboardInterrupt landing inside Thread.start() after the handler thread began, so
            # that thread frees the slot too: whichever gets there first frees it, once (a second release raised a
            # ValueError that replaced the interrupt, and the accept loop swallowed it and kept serving).
            self._free_slot(request)
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._free_slot(request)

    def _free_slot(self, request) -> None:
        with self._held_lock:
            if request not in self._held:
                return
            self._held.discard(request)
        self._slots.release()

    def _busy(self, request) -> None:
        # Never blocks the accept loop: the socket is non-blocking and the short reply fits an empty send buffer.
        try:
            request.setblocking(False)
            with contextlib.suppress(OSError):
                request.recv(65536)  # take what the client already sent, so the close below is not a reset
            request.send(BUSY_REPLY)
        except OSError:
            pass
        finally:
            self.shutdown_request(request)

    def handle_error(self, request, client_address) -> None:
        exc = sys.exc_info()[0]
        print(f"ideasim UI: request failed ({exc.__name__ if exc else 'error'}); details suppressed", file=sys.stderr)

    def server_close(self) -> None:
        super().server_close()
        try:
            fd = os.open(self.token_path, os.O_RDONLY | os.O_NOFOLLOW | _O_CLOEXEC)
            try:
                mine = hmac.compare_digest(os.read(fd, 256).strip(), self._token_bytes)
            finally:
                os.close(fd)
            if mine:  # a newer server on the same folder owns the file now otherwise
                self.token_path.unlink()
        except (OSError, AttributeError):
            pass


class _Handler(BaseHTTPRequestHandler):
    server: UIServer

    def setup(self) -> None:
        self.timeout = self.server.request_timeout
        super().setup()
        self.rfile.close()  # the stdlib's reader times out per read; this one has a deadline for the whole request
        self.rfile = io.BufferedReader(_DeadlineReader(self.connection, self.timeout))

    def version_string(self) -> str:
        return "ideasim"

    def log_message(self, format, *args) -> None:  # no access log: request lines can hold secrets
        return

    # every response, error pages from the stdlib parser included, goes through _send
    def send_error(self, code, message=None, explain=None) -> None:
        self._send(int(code), f"{int(code)} {HTTPStatus(int(code)).phrase}\n".encode())

    def _send(self, code: int, body: bytes, ctype: str = "text/plain; charset=utf-8",
              extra: Iterable[tuple[str, str]] = ()) -> None:
        if self.request_version == "HTTP/0.9":
            self.request_version = "HTTP/1.0"  # 0.9 responses carry no headers, so never answer in 0.9
        self.send_response(code)
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_one_request(self) -> None:
        """Like the stdlib's, but every method reaches _dispatch, so unknown methods get 405 rather than 501."""
        try:
            self.raw_requestline = self.rfile.readline(65537)
            if len(self.raw_requestline) > 65536:
                self.requestline = self.request_version = self.command = ""
                self.send_error(HTTPStatus.REQUEST_URI_TOO_LONG)
                return
            if not self.raw_requestline:
                self.close_connection = True
                return
            if not self.parse_request():
                return
            self.connection.settimeout(self.timeout)  # the request is in; each write of the reply gets the timeout
            self._dispatch()
            self.wfile.flush()
        except TimeoutError:
            self.close_connection = True
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _one(self, name: str) -> tuple[int, str | None]:
        vals = self.headers.get_all(name) or []
        return len(vals), (vals[0] if vals else None)

    def _authorized(self) -> bool | None:
        """True if a presented credential is the exact token; None if the request is ambiguous (two Authorization)."""
        n, auth = self._one("Authorization")
        if n > 1:
            return None
        cands: list[bytes] = []
        if auth is not None:
            scheme, _, cred = auth.partition(" ")
            if scheme.lower() == "bearer":
                cands.append(cred.encode("latin-1"))  # the parser decoded latin-1; this is the wire bytes
            elif scheme.lower() == "basic":
                try:
                    user_pass = base64.b64decode(cred.encode("ascii"), validate=True)
                except (ValueError, binascii.Error):
                    user_pass = b""
                _, sep, password = user_pass.partition(b":")
                if sep:
                    cands.append(password)
        for header in self.headers.get_all("Cookie") or []:
            for part in header.split(";"):
                name, sep, value = part.lstrip(" \t").partition("=")
                if sep and name == COOKIE_NAME:
                    cands.append(value.encode("latin-1"))
        ok = False
        for c in cands:  # compare every candidate, so timing does not reveal which channel matched
            ok = self.server.token_ok(c) | ok
        return ok

    def _dispatch(self) -> None:
        if self.request_version == "HTTP/0.9" or not hasattr(self.headers, "get_all"):  # 0.9: no headers at all
            self._send(400, b"400 Bad Request\n")
            return
        n, h = self._one("Host")
        if n != 1 or not h.isascii() or h.lower() not in self.server.allowed_hosts:
            self._send(421, b"421 Misdirected Request\n")
            return
        if self.command not in ("GET", "HEAD"):
            self._send(405, b"405 Method Not Allowed\n", extra=[("Allow", "GET, HEAD")])
            return
        sites = self.headers.get_all("Sec-Fetch-Site") or []
        origins = self.headers.get_all("Origin") or []
        if any(s not in ("same-origin", "none") for s in sites) or \
                any(o not in self.server.allowed_origins for o in origins):
            self._send(403, b"403 Forbidden\n")
            return
        auth = self._authorized()
        if auth is None:
            self._send(400, b"400 Bad Request\n")
            return
        if not auth:
            self._send(401, b"401 Unauthorized\n", extra=[("WWW-Authenticate", c) for c in CHALLENGES])
            return
        try:
            self._route(self.requestline.split()[1])
        except Exception:
            self._send(500, b"500 Internal Server Error\n")

    def _route(self, target: str) -> None:
        """Match the raw request target (not the stdlib's '//'-collapsed path) against a fixed table."""
        if "?" in target or "#" in target or not target.startswith("/"):
            self._send(400, b"400 Bad Request\n")
            return
        root = self.server.out_dir
        if target == "/":
            self._send(200, _index(root), "text/html; charset=utf-8")
            return
        m = ROUTE_FILE.fullmatch(target)
        if m:
            data = _read_run_file(root, m.group(1), f"report.{m.group(2)}")
            if data is not None:
                self._send(200, data, FILE_TYPES[m.group(2)])
                return
        m = ROUTE_VIEW.fullmatch(target)
        if m:
            md = _read_run_file(root, m.group(1), "report.md")
            if md is not None:
                self._send(200, _report_view(m.group(1), md), "text/html; charset=utf-8")
                return
        self._send(404, b"404 Not Found\n")


def make_server(out_dir: Path, port: int = 0, host: str = LOOPBACK, timeout: float = REQUEST_TIMEOUT_S,
                max_connections: int = MAX_CONNECTIONS) -> UIServer:
    """Bind the UI on 127.0.0.1:<port> (0 picks a free port) and write a fresh token file; does not start serving.

    `timeout` is the time a client has to send its whole request, and then for each write of the reply.
    `max_connections` caps connections served at once; the next one gets a 503.
    Run `serve_forever()` on the result (tests do it in a thread), then `shutdown()` and `server_close()`, which
    also removes the token file.
    """
    if not isinstance(host, str) or host != LOOPBACK:
        raise ValueError(f"the UI binds {LOOPBACK} only, not {host!r}")
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
        raise ValueError(f"bad port {port!r}")
    if not isinstance(max_connections, int) or isinstance(max_connections, bool) or max_connections < 1:
        raise ValueError(f"bad max_connections {max_connections!r}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    return UIServer(out, port, timeout, max_connections)


def _interrupt(signum, frame) -> None:
    raise KeyboardInterrupt


def serve(out_dir: Path, port: int = 8765, on_ready: Callable[[UIServer], None] | None = None, *,
          host: str = LOOPBACK) -> None:
    """Serve until Ctrl-C or SIGTERM. Prints the URL and where the token is, never the token itself.

    SIGTERM is turned into the same clean stop as Ctrl-C, so a service manager's stop also removes the token file.
    """
    srv = make_server(out_dir, port=port, host=host)
    main = threading.current_thread() is threading.main_thread()
    previous = signal.signal(signal.SIGTERM, _interrupt) if main else None
    try:
        print(f"Idea Sim UI: {srv.url}")
        print(f"Access token: in {srv.token_path} (readable by you only; a new one each start). Paste it as the "
              f"password when the browser asks (any user name), or send 'Authorization: Bearer <token>'.")
        sys.stdout.flush()
        if on_ready is not None:
            on_ready(srv)
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        if main:
            signal.signal(signal.SIGTERM, previous)
