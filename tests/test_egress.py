import socket
import subprocess
import sys

import pytest

from ideasim import egress


def test_connect_to_a_public_address_is_blocked_inside_the_guard():
    with egress.guard(allow_hosts={"api.anthropic.com"}) as log:
        s = socket.socket()
        try:
            with pytest.raises(egress.EgressBlocked):
                s.connect(("1.1.1.1", 443))
        finally:
            s.close()
    assert log.blocked and log.blocked[0][0] == "socket.connect"


def test_dns_lookup_of_an_unlisted_host_is_blocked():
    with egress.guard(allow_hosts={"api.anthropic.com"}):
        with pytest.raises(egress.EgressBlocked):
            socket.getaddrinfo("example.com", 443)


def test_loopback_is_allowed():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    try:
        with egress.guard(allow_hosts=set()) as log:
            c = socket.create_connection(("127.0.0.1", port), timeout=2)
            c.close()
        assert not log.blocked
    finally:
        srv.close()


def test_model_endpoint_is_the_only_allowed_public_host():
    pol = egress.Policy(allow_hosts={"api.anthropic.com"}, allow_exec=set())
    assert pol.host_ok("api.anthropic.com")
    assert pol.host_ok("localhost") and pol.host_ok("127.0.0.1") and pol.host_ok("::1")
    for h in ("huggingface.co", "api.zep.ai", "telemetry.example.com", "8.8.8.8", "0.0.0.0"):
        assert not pol.host_ok(h), h


def test_subprocess_is_blocked_unless_the_executable_is_allowlisted():
    with egress.guard(allow_hosts=set(), allow_exec={"claude"}):
        with pytest.raises(egress.EgressBlocked):
            subprocess.run(["curl", "https://example.com"], capture_output=True)


def test_guard_is_inactive_outside_the_context():
    with egress.guard(allow_hosts=set()):
        pass
    # outside: lookups are not blocked by us (may still fail for network reasons, but not EgressBlocked)
    try:
        socket.getaddrinfo("localhost", 80)
    except egress.EgressBlocked:  # pragma: no cover
        pytest.fail("guard leaked outside its context")


def test_huggingface_offline_env_is_set_by_the_guard(monkeypatch):
    import os
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    with egress.guard(allow_hosts=set()):
        assert os.environ["HF_HUB_OFFLINE"] == "1"
        assert os.environ["DO_NOT_TRACK"] == "1"


def test_guard_also_covers_worker_threads():
    import concurrent.futures as cf

    def lookup():
        try:
            socket.getaddrinfo("example.com", 443)
            return "allowed"
        except egress.EgressBlocked:
            return "blocked"

    with egress.guard(allow_hosts=set()):
        with cf.ThreadPoolExecutor(2) as ex:
            assert ex.submit(lookup).result() == "blocked"
