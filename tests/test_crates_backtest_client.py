"""Raw store and crates.io client: one request per second, fixed User-Agent, every request logged, every response kept
gzip-compressed with its sha256 and retrieval time, and re-runs answered from the store. Fake transport and clock."""
import gzip
import hashlib
import json

import pytest

from crates_fakes import FakeClock
from crates_backtest import client as C
from crates_backtest import frame
from crates_backtest.store import RawStore, StoreError

URL = "https://crates.io/api/v1/crates/widget"
URL2 = "https://static.crates.io/readmes/widget/widget-0.1.0.html"


class Transport:
    def __init__(self, clock, replies=None):
        self.clock, self.calls, self.replies = clock, [], dict(replies or {})

    def __call__(self, url, headers):
        self.calls.append((self.clock.monotonic(), url, dict(headers)))
        r = self.replies.get(url, (200, b'{"ok": true}'))
        if isinstance(r, list):
            r = r.pop(0) if len(r) > 1 else r[0]
        if isinstance(r, Exception):
            raise r
        return r


def make(tmp_path, replies=None, clock=None):
    clock = clock or FakeClock()
    t = Transport(clock, replies)
    return C.Client(tmp_path, transport=t, clock=clock), t, clock


def log_lines(tmp_path):
    p = tmp_path / "requests.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def test_user_agent_and_rates_are_the_approved_ones():
    assert frame.USER_AGENT == "ideasim-backtest/1.0 (+https://github.com/DeconvFFT/Ideasim)"
    assert frame.CRATES_INTERVAL_S == 1.0
    assert frame.GH_INTERVAL_S == 2.0   # 30 calls a minute at most


def test_a_get_sends_the_user_agent_and_keeps_the_raw_body_gzipped_with_its_sha256_and_time(tmp_path):
    cl, t, clock = make(tmp_path, {URL: (200, b'{"crate": 1}')})
    e = cl.get(URL)
    assert e.status == 200 and e.body == b'{"crate": 1}'
    assert t.calls[0][2]["User-Agent"] == frame.USER_AGENT
    assert e.sha256 == hashlib.sha256(b'{"crate": 1}').hexdigest()
    assert e.retrieved_at == clock.now().isoformat().replace("+00:00", "Z")
    gz = list((tmp_path / "raw").rglob("*.gz"))
    assert len(gz) == 1 and gzip.decompress(gz[0].read_bytes()) == b'{"crate": 1}'
    meta = json.loads(gz[0].with_suffix(".json").read_text())
    assert meta["key"] == URL and meta["sha256"] == e.sha256 and meta["retrieved_at"] == e.retrieved_at


def test_a_second_get_and_a_new_client_on_the_same_folder_make_no_request(tmp_path):
    cl, t, _ = make(tmp_path)
    first = cl.get(URL)
    assert cl.get(URL) == first
    cl2, t2, _ = make(tmp_path)
    assert cl2.get(URL) == first
    assert len(t.calls) == 1 and t2.calls == [] and cl2.network_calls == 0
    assert len(log_lines(tmp_path)) == 1


def test_requests_are_at_least_one_second_apart(tmp_path):
    cl, t, clock = make(tmp_path)
    cl.get(URL)
    clock.advance(0.25)
    cl.get(URL2)
    cl.get(URL + "?x=1")
    starts = [c[0] for c in t.calls]
    assert all(b - a >= 1.0 for a, b in zip(starts, starts[1:]))
    assert starts[1] - starts[0] == pytest.approx(1.0)


def test_every_request_is_logged_with_its_time_status_and_hash(tmp_path):
    cl, _, clock = make(tmp_path, {URL2: (404, b"nope")})
    cl.get(URL)
    cl.get(URL2)
    rows = log_lines(tmp_path)
    assert [r["url"] for r in rows] == [URL, URL2]
    assert [r["status"] for r in rows] == [200, 404]
    assert all(r["t"].endswith("Z") and len(r["sha256"]) == 64 for r in rows)


def test_a_404_is_an_answer_and_is_kept(tmp_path):
    cl, t, _ = make(tmp_path, {URL2: (404, b"")})
    assert cl.get(URL2).status == 404
    cl2, t2, _ = make(tmp_path)
    assert cl2.get(URL2).status == 404 and t2.calls == []


def test_rate_limits_server_errors_and_dropped_connections_are_retried_and_never_kept(tmp_path):
    cl, t, clock = make(tmp_path, {URL: [(429, b"slow down"), C.TransportError("reset"), (503, b""), (200, b"{}")]})
    assert cl.get(URL).status == 200
    assert len(t.calls) == 4
    assert [r.get("status") for r in log_lines(tmp_path)] == [429, None, 503, 200]
    assert clock.sleeps and max(clock.sleeps) >= C.BACKOFF_S


def test_a_request_that_keeps_failing_stops_the_build_and_keeps_nothing(tmp_path):
    cl, t, _ = make(tmp_path, {URL: [(500, b"")]})
    with pytest.raises(C.ClientError, match="500"):
        cl.get(URL)
    assert len(t.calls) == 1 + C.RETRIES
    assert not list((tmp_path / "raw").rglob("*.json"))


def test_a_refusal_stops_at_once_and_keeps_nothing(tmp_path):
    cl, t, _ = make(tmp_path, {URL: (403, b"blocked")})
    with pytest.raises(C.ClientError, match="403"):
        cl.get(URL)
    assert len(t.calls) == 1 and not list((tmp_path / "raw").rglob("*.json"))


def test_only_crates_io_hosts_are_fetched(tmp_path):
    cl, t, _ = make(tmp_path)
    for bad in ("https://example.com/x", "http://crates.io/api/v1/crates/widget", "https://crates.io.evil.test/x"):
        with pytest.raises(C.ClientError, match="host"):
            cl.get(bad)
    assert t.calls == []


def test_a_changed_stored_body_is_refused(tmp_path):
    cl, _, _ = make(tmp_path)
    cl.get(URL)
    gz = next((tmp_path / "raw").rglob("*.gz"))
    gz.write_bytes(gzip.compress(b'{"crate": "edited"}'))
    with pytest.raises(StoreError, match="sha256"):
        make(tmp_path)[0].get(URL)


def test_store_lists_its_keys_and_writes_whole_files_only(tmp_path):
    s = RawStore(tmp_path)
    s.put("gh:q=1", 200, b"[]", "2026-12-16T00:00:00Z")
    s.put("https://crates.io/x", 404, b"", "2026-12-16T00:00:01Z")
    assert sorted(s.keys()) == ["gh:q=1", "https://crates.io/x"]
    assert sorted(s.keys("gh:")) == ["gh:q=1"]
    assert not [p for p in (tmp_path / "raw").rglob("*") if p.name.startswith(".tmp")]
