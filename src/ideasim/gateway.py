"""Model gateway: the one place every model call goes through.

It pins a model id per role, records tokens and cost per call, enforces a per-run budget, and keeps prompts and
secrets out of logs (only hashes and counts are logged). Backends:

- ClaudeCLIBackend: `claude -p --model <pinned>` on the owner's machine, billed to their Claude subscription.
  The prompt goes on stdin, never argv. Dollar figures are notional API-rate accounting.
- RecordedBackend: replays replies recorded per (role, model, system, prompt) hash. Used by tests and fixtures.
- ScriptedBackend: a function from Request to Reply. Test-only stand-in for the Claude API.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

# Role -> exact model id. Planner, judge and writer never answer as personas; workers never plan.
PINNED: dict[str, str] = {
    "planner": "claude-opus-5-5",
    "worker": "claude-haiku-5-5",
    "judge": "claude-opus-5-5",
    "judge_b": "claude-sonnet-5-5",  # second judge lens on another model
    "writer": "claude-opus-5-5",
    "baseline": "claude-opus-5-5",   # single-call baseline in the backtest
    "dream": "claude-haiku-5-5",     # dream-pass drafter
    "dream_judge": "claude-sonnet-5-5",
}

# USD per million tokens (input, output), Anthropic first-party rates cached 2026-11-03.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.00, 40.00),
    "local": (0.0, 0.0),  # --local workers on an OpenAI-compatible server on this machine
}

SECRET_RE = re.compile(
    r"(sk-ant-[A-Za-z0-9_-]{10,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[bap]-[A-Za-z0-9-]{10,})"
)


class GatewayError(RuntimeError):
    pass


class BudgetExceeded(GatewayError):
    pass


class MissingRecording(GatewayError):
    pass


def redact(text: str) -> str:
    return SECRET_RE.sub("[REDACTED]", text)


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=VALUE lines. Values stay in the returned dict; nothing is exported to os.environ."""
    out: dict[str, str] = {}
    if not Path(path).exists():
        return out
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


@dataclass(frozen=True)
class Request:
    role: str
    model: str
    prompt: str
    system: str = ""
    max_tokens: int = 1024

    def key(self) -> str:
        h = hashlib.sha256()
        for part in (self.role, self.model, self.system, self.prompt):
            h.update(part.encode())
            h.update(b"\x00")
        return h.hexdigest()


@dataclass
class Reply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class Budget:
    usd: float = 5.0
    tokens: int | None = None


Backend = Callable[[Request], Reply]


class ScriptedBackend:
    """Test stand-in for the Claude API: a pure function of the request."""

    def __init__(self, fn: Callable[[Request], Reply]):
        self.fn = fn

    def __call__(self, req: Request) -> Reply:
        return self.fn(req)


class RecordedBackend:
    """Replays recorded replies. `record` appends one; a miss raises MissingRecording (never calls out)."""

    def __init__(self, path: Path, fallback: Backend | None = None):
        self.path = Path(path)
        self.fallback = fallback
        self._rows: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    row = json.loads(line)
                    self._rows[row["key"]] = row

    def record(self, req: Request, reply: Reply) -> None:
        row = {"key": req.key(), "role": req.role, "model": req.model, **asdict(reply)}
        self._rows[row["key"]] = row
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f:
            f.write(json.dumps(row, sort_keys=True) + "\n")

    def __call__(self, req: Request) -> Reply:
        row = self._rows.get(req.key())
        if row is None:
            if self.fallback is None:
                raise MissingRecording(f"no recording for role={req.role} key={req.key()[:12]}")
            reply = self.fallback(req)
            self.record(req, reply)
            return reply
        return Reply(row["text"], row["input_tokens"], row["output_tokens"])


class ClaudeCLIBackend:
    """Calls the Claude Code CLI in print mode, so calls bill to the owner's Claude subscription.

    No tools, no MCP, no session persistence, no user settings: a persona or planner gets text in, text out.
    """

    def __init__(self, binary: str = "claude", timeout: int = 600):
        self.binary = binary
        self.timeout = timeout

    def argv(self, req: Request) -> list[str]:
        a = [self.binary, "-p", "--model", req.model, "--output-format", "json", "--tools", "",
             "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands",
             "--setting-sources", ""]
        if req.system:
            a += ["--system-prompt", req.system]
        return a

    def __call__(self, req: Request) -> Reply:
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LANG", "TERM", "TMPDIR")}
        env["DISABLE_TELEMETRY"] = "1"
        env["DISABLE_ERROR_REPORTING"] = "1"
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        p = subprocess.run(self.argv(req), input=req.prompt, capture_output=True, text=True,
                           timeout=self.timeout, env=env)
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError as e:
            raise GatewayError(f"claude CLI returned non-JSON (exit {p.returncode}): {redact(p.stderr)[:200]}") from e
        if p.returncode != 0 or out.get("is_error"):
            raise GatewayError(f"claude CLI error: {redact(str(out.get('result', '')))[:200]}")
        usage = out.get("usage") or {}
        tin = int(usage.get("input_tokens", 0)) + int(usage.get("cache_read_input_tokens", 0)) \
            + int(usage.get("cache_creation_input_tokens", 0))
        return Reply(str(out.get("result", "")), tin, int(usage.get("output_tokens", 0)))


@dataclass
class Gateway:
    backend: Backend
    budget: Budget = field(default_factory=Budget)
    log_path: Path | None = None
    pins: dict[str, str] | None = None

    def __post_init__(self):
        self._pins = dict(PINNED)
        for role, model in (self.pins or {}).items():
            if model not in PRICES:
                raise GatewayError(f"unknown model {model!r} for role {role!r}")
            self._pins[role] = model
        self.spent_usd = 0.0
        self.spent_tokens = 0
        self._last_cost: dict[str, tuple[float, int]] = {}
        self._roles: dict[str, dict] = {}
        self._lock = threading.Lock()

    def model_for(self, role: str) -> str:
        if role not in self._pins:
            raise GatewayError(f"unknown role {role!r}")
        return self._pins[role]

    @staticmethod
    def cost(model: str, tin: int, tout: int) -> float:
        pin, pout = PRICES[model]
        return tin * pin / 1e6 + tout * pout / 1e6

    def _check_budget(self, role: str) -> None:
        est_usd, est_tok = self._last_cost.get(role, (0.0, 0))
        if self.spent_usd >= self.budget.usd:
            raise BudgetExceeded(f"budget ${self.budget.usd:.2f} spent")
        if self.spent_usd + est_usd > self.budget.usd + 1e-12:
            raise BudgetExceeded(f"budget ${self.budget.usd:.2f} would be exceeded (spent ${self.spent_usd:.4f})")
        if self.budget.tokens is not None and self.spent_tokens + est_tok > self.budget.tokens:
            raise BudgetExceeded(f"token budget {self.budget.tokens} would be exceeded (spent {self.spent_tokens})")

    def call(self, role: str, prompt: str, system: str = "", max_tokens: int = 1024, run_id: str = "") -> str:
        model = self.model_for(role)
        req = Request(role=role, model=model, prompt=prompt, system=system, max_tokens=max_tokens)
        with self._lock:
            self._check_budget(role)
        reply = self.backend(req)
        usd = self.cost(model, reply.input_tokens, reply.output_tokens)
        tok = reply.input_tokens + reply.output_tokens
        with self._lock:
            self.spent_usd += usd
            self.spent_tokens += tok
            self._last_cost[role] = (usd, tok)
            r = self._roles.setdefault(role, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "usd": 0.0})
            r["calls"] += 1
            r["input_tokens"] += reply.input_tokens
            r["output_tokens"] += reply.output_tokens
            r["usd"] += usd
            if self.log_path is not None:
                row = {"run_id": run_id, "role": role, "model": model, "prompt_sha": req.key()[:16],
                       "input_tokens": reply.input_tokens, "output_tokens": reply.output_tokens, "usd": usd}
                Path(self.log_path).parent.mkdir(parents=True, exist_ok=True)
                with Path(self.log_path).open("a") as f:
                    f.write(redact(json.dumps(row, sort_keys=True)) + "\n")
        return reply.text

    def by_role(self) -> dict[str, dict]:
        """Per-role totals. USD is recomputed from summed tokens so it does not depend on call order."""
        out = {}
        for k, v in sorted(self._roles.items()):
            d = dict(v)
            d["usd"] = round(self.cost(self.model_for(k), d["input_tokens"], d["output_tokens"]), 8)
            out[k] = d
        return out

    def total_usd(self) -> float:
        return round(sum(r["usd"] for r in self.by_role().values()), 8)
