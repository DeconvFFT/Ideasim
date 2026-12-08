"""In-process egress guard built on audit hooks (PEP 578).

Inside `guard()`, every DNS lookup, socket connect and subprocess launch is checked against a policy: loopback and
the allowlisted model endpoint only, and only allowlisted executables (the `claude` CLI). Anything else raises
EgressBlocked before it happens. Telemetry and model-download switches for common libraries are set too.

This is a process-level control and tested as such; an OS firewall on the owner's machine is a second layer.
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
    if event == "socket.getaddrinfo":
        host = args[0]
        ok = pol.host_ok(host)
    elif event == "socket.connect":
        addr = args[1]
        if not isinstance(addr, tuple):  # AF_UNIX path: local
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
    """Block all non-loopback egress except `allow_hosts`, and all subprocesses except `allow_exec` basenames."""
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
