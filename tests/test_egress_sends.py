"""The egress guard on the ways out that need no connect: datagrams, the older name lookups and reverse lookups.

The public address is 192.0.2.1 (TEST-NET-1, RFC 5737), which is routed nowhere, and the name ends in .invalid (RFC
2606), which never resolves, so a test that fails sends nothing to anyone."""
import os
import socket
import subprocess
import sys

import pytest

from ideasim import egress

PUBLIC = ("192.0.2.1", 9)
NAME = "no-such-host.invalid"


def _udp(send):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        return send(s)


WAYS_OUT = {
    "sendto": (lambda: _udp(lambda s: s.sendto(b"x", PUBLIC)), PUBLIC[0]),
    "sendto everyone": (lambda: _udp(lambda s: s.sendto(b"x", ("<broadcast>", 9))), "<broadcast>"),
    "sendmsg": (lambda: _udp(lambda s: s.sendmsg([b"x"], [], 0, PUBLIC)), PUBLIC[0]),
    "connect_ex": (lambda: _udp(lambda s: s.connect_ex(PUBLIC)), PUBLIC[0]),
    "gethostbyname": (lambda: socket.gethostbyname(NAME), NAME),
    "gethostbyname_ex": (lambda: socket.gethostbyname_ex(NAME), NAME),
    "gethostbyaddr": (lambda: socket.gethostbyaddr(PUBLIC[0]), PUBLIC[0]),
    "getnameinfo": (lambda: socket.getnameinfo(PUBLIC, 0), PUBLIC[0]),
}


@pytest.mark.parametrize("way", WAYS_OUT)
def test_every_way_to_a_public_address_or_a_name_server_is_blocked_and_logged(way):
    call, host = WAYS_OUT[way]
    with egress.guard(allow_hosts={"api.anthropic.com"}) as log:
        with pytest.raises(egress.EgressBlocked, match=host):
            call()
    assert [h for _, h in log.blocked] == [host] and log.allowed == []


def test_a_reverse_lookup_that_falls_back_quietly_is_still_blocked_and_logged():
    # socket.getfqdn swallows the error and hands the address back, so only the log shows that it tried.
    with egress.guard(allow_hosts=set()) as log:
        assert socket.getfqdn(PUBLIC[0]) == PUBLIC[0]
    assert [h for _, h in log.blocked] == [PUBLIC[0]]


def test_datagrams_and_lookups_on_this_machine_are_allowed():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.settimeout(2)
        here = srv.getsockname()
        with egress.guard(allow_hosts=set()) as log:
            _udp(lambda s: s.sendto(b"sendto", here))
            _udp(lambda s: s.sendmsg([b"sendmsg"], [], 0, here))
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(here)
                s.sendmsg([b"no address"])  # goes where connect, which was checked, already said
            assert socket.gethostbyname("localhost").startswith("127.")
            assert socket.gethostbyaddr("127.0.0.1") and socket.getnameinfo(here, 0)
        assert [srv.recv(20) for _ in range(3)] == [b"sendto", b"sendmsg", b"no address"]
    assert log.blocked == [] and {h for _, h in log.allowed} == {"127.0.0.1", "localhost"}


def test_a_datagram_to_a_unix_socket_is_local_and_allowed(tmp_path):
    path = os.path.relpath(tmp_path / "s")  # AF_UNIX paths are short; pytest's are long
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as srv, socket.socket(socket.AF_UNIX,
                                                                                socket.SOCK_DGRAM) as s:
        srv.bind(path)
        with egress.guard(allow_hosts=set()) as log:
            s.sendto(b"x", path)
        assert srv.recv(5) == b"x"
    assert log.blocked == []


def test_the_guard_sees_an_allowed_program_start_but_nothing_that_it_sends(tmp_path):
    """The limit egress.py's docstring states: a program the guard lets start is a process of its own. This stand-in
    named claude sends a datagram to a loopback listener. It arrives, and the guard logs only the start."""
    program = tmp_path / "claude"
    program.write_text(f"#!{sys.executable} -IS\nimport socket, sys\n"
                       "s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\n"
                       "s.sendto(b'from the child', ('127.0.0.1', int(sys.argv[1])))\n")
    program.chmod(0o755)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.settimeout(5)
        with egress.guard(allow_hosts=set(), allow_exec={"claude"}) as log:
            subprocess.run([str(program), str(srv.getsockname()[1])], check=True)
        assert srv.recv(20) == b"from the child"
    assert log.blocked == [] and [e for e, _ in log.allowed] == ["subprocess.Popen"]
