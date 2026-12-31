"""In-process egress guard built on audit hooks (PEP 578).

Inside `guard()`, every name lookup, socket connect, datagram sent to an address and subprocess launch that this Python
process makes is checked against a policy: loopback and the allowlisted model endpoint only, and only allowlisted
executables (the `claude` CLI). Anything else raises EgressBlocked before it happens. Telemetry and model-download
switches for common libraries are set too.

The guard covers this Python process only. It does not limit what a program it allows does once started: on a real run
the model traffic is the `claude` program's own, the guard sees that program start and nothing it sends, and it
accepts any file of that name. So it does not show that a real run reaches the model endpoint alone. What limits
`claude` is outside this process: an OS firewall on the owner's machine, or the network allowlist of the environment
the run is in.

Three more ways out raise no audit event in time: a socket connected before the guard began; C code that opens its own
sockets; and the lookup of a name handed straight to a socket's connect, sendto or sendmsg, which CPython makes before
it raises the event (the traffic itself is still blocked). Nothing in this repo uses them.
"""
from __future__ import annotations

import contextlib
import ipaddress
import os
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODEL_HOSTS = frozenset({"api.anthropic.com"})
OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_DATASETS_OFFLINE": "1",
    "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1", "ANONYMIZED_TELEMETRY": "False",
    "DISABLE_TELEMETRY": "1", "POSTHOG_DISABLED": "1", "WANDB_MODE": "disabled",
}


class EgressBlocked(PermissionError):
    pass


# The socket module's audit events that can reach the network or a name server, and where each holds the host. The rest
# (socket.__new__, bind, gethostname, sethostname, getservbyname, getservbyport) ask this machine only. connect_ex
# raises socket.connect, gethostbyname_ex raises socket.gethostbyname, and getfqdn raises socket.gethostbyaddr.
_LOOKUPS = ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr")  # args: the host, ...
_SENDS = ("socket.connect", "socket.sendto", "socket.sendmsg")  # args: the socket, the address
_REVERSE = "socket.getnameinfo"  # args: the address


@dataclass
class Policy:
    allow_hosts: set[str] = field(default_factory=lambda: set(DEFAULT_MODEL_HOSTS))
    allow_exec: set[str] = field(default_factory=lambda: {"claude"})

    def host_ok(self, host) -> bool:
        if host is None:
            return True
        if isinstance(host, bytes):
            host = host.decode()
        host = str(host).strip("[]").lower()
        if host in ("localhost", "localhost.localdomain"):
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
        return host in self.allow_hosts

    def exec_ok(self, executable) -> bool:
        if executable is None:
            return False
        return Path(os.fsdecode(executable)).name in self.allow_exec


@dataclass
class Log:
    blocked: list = field(default_factory=list)
    allowed: list = field(default_factory=list)


_stack: list = []  # process-wide, so threads started inside a guard are covered too
_installed = False
_install_lock = threading.Lock()


def _active():
    return _stack


def _hook(event: str, args):
    stack = _active()
    if not stack:
        return
    pol, log = stack[-1]
    if event in _LOOKUPS:
        host = args[0]
        ok = pol.host_ok(host)
    elif event in _SENDS or event == _REVERSE:
        addr = args[0] if event == _REVERSE else args[1]
        if not isinstance(addr, tuple):  # an AF_UNIX path is local; sendmsg's None goes where connect was let through
            return
        host = addr[0]
        ok = pol.host_ok(host)
    elif event == "subprocess.Popen":
        host = args[0] if args[0] is not None else (args[1][0] if args[1] else None)
        ok = pol.exec_ok(host)
    elif event in ("os.system", "os.posix_spawn", "os.exec", "os.spawn"):
        host, ok = repr(args)[:80], False
    else:
        return
    (log.allowed if ok else log.blocked).append((event, str(host)))
    if not ok:
        raise EgressBlocked(f"egress blocked: {event} {host!s}")


def _install():
    global _installed
    with _install_lock:
        if not _installed:
            sys.addaudithook(_hook)
            _installed = True


@contextlib.contextmanager
def guard(allow_hosts=None, allow_exec=None):
    """Block all non-loopback egress of this Python process except `allow_hosts`, and all subprocesses except
    `allow_exec` basenames. An allowed subprocess is not limited once it starts (see the module docstring)."""
    _install()
    pol = Policy(set(DEFAULT_MODEL_HOSTS if allow_hosts is None else allow_hosts),
                 set({"claude"} if allow_exec is None else allow_exec))
    log = Log()
    saved = {k: os.environ.get(k) for k in OFFLINE_ENV}
    os.environ.update(OFFLINE_ENV)
    _stack.append((pol, log))
    try:
        yield log
    finally:
        _stack.remove((pol, log))
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
