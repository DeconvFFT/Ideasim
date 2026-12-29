"""Model gateway: the one place every model call goes through.

It pins a model id per role, records tokens and cost per call, enforces a per-run budget, and keeps prompts and
secrets out of logs (only hashes and counts are logged). Tokens are kept by billing class (uncached input, cache
reads, cache writes, output), per call in the cost log and per role in by_role, and each class is priced at its own
list rate (PRICES), so the notional USD and the USD budget cap tell a cache read from plain input. Each cost-log row
also holds the seconds the backend took, for per-role call times (scripts/model_check.py).

Every call that was started is logged and counts against the budget, also one that fails (CallFailed): at the usage the
backend reported, or, when nothing says what it used (a timeout, output that cannot be read), at the price of one full
turn (failed_cost), and its row then says cost_unknown. MAX_FAILURES of one role in a row stop the run (Failures).

Backends:

- ClaudeCLIBackend: `claude -p --model <pinned>` on the owner's machine, billed to their Claude subscription.
  The prompt goes on stdin and the system prompt in a private temp file, never argv. Dollar figures are notional
  API-rate accounting.
- RecordedBackend: replays replies recorded per (role, model, system, prompt) hash. Used by tests and fixtures.
- ScriptedBackend: a function from Request to Reply. Test-only stand-in for the Claude API.
- LocalBackend: an OpenAI-compatible server on this machine (vLLM, Ollama, llama.cpp, LM Studio) for `--local`
  workers. Loopback only, cost 0, its own model id pinned.

RoutedGateway sends chosen roles (persona workers) to other backends while the rest stay on the default one, and
keeps the --local promise: no persona text leaves the machine.

Per role the gateway also sets the reasoning effort (sent to the CLI as --effort) and a max_tokens backstop (sent to
backends that take one). Replies cut off at max_tokens, refused or empty are counted per role (`incidents`), so a
run can report them instead of scoring them quietly. See notes/audit/harness-audit.md.
"""
from __future__ import annotations

import contextlib
import hashlib
import http.client
import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field, replace
from fractions import Fraction
from pathlib import Path
from typing import Callable

from . import disk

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

# Reasoning effort, sent explicitly so a CLI or API default change cannot move it silently. Each value is the pinned
# model's API default (claude-api model-migration notes, read 2026-12-09): no sweep has measured a better level per
# role yet, so ROLE_EFFORT overrides nothing until one does (notes/audit/harness-audit.md, "measure" findings).
# Effort, not prompt wording, is how a role asks for more or less thinking.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
MODEL_EFFORT: dict[str, str] = {
    "claude-opus-5-5": "medium",
    "claude-sonnet-5-5": "high",
    "claude-haiku-5-5": "medium",
    "claude-fable-5-2": "high",
}
ROLE_EFFORT: dict[str, str] = {}

# max_tokens per role: a backstop against a runaway reply, not a length control (the prompts say what length is
# wanted). Thinking counts toward max_tokens on every pinned model and Opus 5.5 always thinks, so each value leaves
# room for thinking plus the longest reply the role's parser takes. Only backends that take a per-request cap send it
# (LocalBackend does; the claude CLI has no such flag and keeps its own). A reply cut at the cap is counted.
MAX_TOKENS: dict[str, int] = {
    "planner": 32_000,      # the study design: segments, 3-6 questions, hypotheses, degraded offers, blockers, caveats
    "worker": 8_192,        # one persona's answers to 3-6 questions; also bounds a local model's runaway reply
    "writer": 16_000,
    "judge": 16_000,
    "judge_b": 16_000,
    "baseline": 16_000,
    "dream": 32_000,        # up to 12 proposals with verbatim quotes
    "dream_judge": 32_000,
}
DEFAULT_MAX_TOKENS = 16_000  # roles added through pins (the backtest's leak_probe)

@dataclass(frozen=True)
class Rates:
    """USD per million tokens for each billing class. Exact fractions, so per-role sums do not depend on call order."""
    input: Fraction           # uncached input
    output: Fraction
    cache_read: Fraction
    cache_write_5m: Fraction  # a cache write with the 5-minute TTL (the API's default TTL)
    cache_write_1h: Fraction  # a cache write with the 1-hour TTL


def _rates(inp: str, out: str, read: str, write_5m: str, write_1h: str) -> Rates:
    return Rates(*(Fraction(x) for x in (inp, out, read, write_5m, write_1h)))


# Anthropic first-party list rates, USD per million tokens, read 2026-12-15 from the claude-api skill bundled with
# CLI 2.1.339 (shared/ under its directory):
# - models.md gives each model's input and output rates, and its cache-read rate where it names one: Opus 5.5 $0.20,
#   Sonnet 5.5 $0.10, Fable 5.2 $0.20 (its 5-minute and 1-hour cache writes too: $10 and $16). Haiku 5.5 is $0.10 /
#   $0.50 when the prompt is 100K tokens or fewer and $0.50 / $2.50 above (LONG_PROMPT_PRICES).
# - prompt-caching.md, "Economics": cache reads cost ~0.1x the base input rate where models.md names no other rate
#   (Haiku 5.5), and cache writes 1.25x base input for the 5-minute TTL and 2x for the 1-hour TTL.
# Runs on the owner's Claude subscription are billed by plan; these figures are notional API-rate accounting.
PRICES: dict[str, Rates] = {
    #                             input   output  cache read  write 5m  write 1h
    "claude-opus-5-5": _rates("4", "20", "0.20", "5", "8"),
    "claude-sonnet-5-5": _rates("2", "10", "0.10", "2.50", "4"),
    "claude-haiku-5-5": _rates("0.10", "0.50", "0.01", "0.125", "0.20"),
    "claude-fable-5-2": _rates("8", "40", "0.20", "10", "16"),
    "local": _rates("0", "0", "0", "0", "0"),  # --local workers on an OpenAI-compatible server on this machine
}
# Above this many prompt tokens (every input class together), a model is priced at these rates instead (models.md).
LONG_PROMPT_PRICES: dict[str, tuple[int, Rates]] = {
    "claude-haiku-5-5": (100_000, _rates("0.50", "2.50", "0.05", "0.625", "1")),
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


class CallFailed(GatewayError):
    """A model call that was started and gave no reply that can be used, so it may have cost something. A backend
    raises any other error only when it started no call. `usage` (billing_classes) is what the backend reported that
    the call used, or None when nothing it said can be counted. `kind` is what the cost log keeps ("error", "timeout",
    "unreadable", "unsaved" or "interrupted"), because the message can quote text the log must not hold."""

    def __init__(self, message: str, kind: str, usage: dict[str, int] | None = None):
        super().__init__(message)
        self.kind = kind
        self.usage = usage


class RecordingError(GatewayError):
    """The recording cannot be read, or cannot take a reply. The run ends on it: the next call would be paid for and
    its reply lost."""


class UnsavedReply(CallFailed, RecordingError):
    """A call that was paid for and whose reply could not be saved."""


class RepeatedFailures(BudgetExceeded):
    """The run is stopped because its calls keep failing (Failures). It is a BudgetExceeded because that is the stop
    every caller obeys: a backtest ends on it, where after another GatewayError it goes on to pay for its next item."""


MAX_FAILURES = 3  # one run ends at its first failed call anyway; a backtest goes on to its next item, until this many


class Failures:
    """Failed calls in a row, per role and model. At MAX_FAILURES of one the run is stopped: no role calls again. Kept
    per role, so a judge that always fails is seen between the planner and worker calls that work. Gateways given the
    same Failures stop together, which a backtest needs: it opens a gateway per item."""

    def __init__(self):
        self._in_a_row: dict[tuple[str, str], int] = {}
        self._stop = ""
        self._lock = threading.Lock()

    def check(self) -> None:
        if self._stop:
            raise RepeatedFailures(self._stop)

    def worked(self, role: str, model: str) -> None:
        with self._lock:
            self._in_a_row[(role, model)] = 0

    def failed(self, role: str, model: str, err: CallFailed) -> None:
        """Count one; raises RepeatedFailures when it is the one that stops the run."""
        with self._lock:
            n = self._in_a_row[(role, model)] = self._in_a_row.get((role, model), 0) + 1
            if n >= MAX_FAILURES and not self._stop:
                self._stop = (f"{n} {role} calls in a row failed, so no more calls are made. The last error: "
                              f"{str(err).rstrip('.')}. The failed calls are in the cost log and count toward the "
                              f"budget. If the model service is down or a usage limit is reached, wait; if not, fix "
                              f"what the error names. Then run the command again.")
        self.check()


def redact(text: str) -> str:
    return SECRET_RE.sub("[REDACTED]", text)


# Characters that can drive a terminal, hide text, or break printing when model text is shown to the owner: Cc (C0,
# DEL and C1; ESC starts the sequences that clear a screen or set the clipboard), Cf (the bidi controls that reorder
# the text around them, zero-width characters, U+FEFF, and the tag characters that can carry hidden text) and Cs (a
# lone surrogate, which a model can write as a JSON escape, and which print() and UTF-8 files cannot encode). Three Cf
# characters are kept: ordinary text needs them, and they neither move the cursor nor reorder or carry text: the soft
# hyphen, ZWNJ (Persian and Indic words) and ZWJ (emoji sequences).
UNSAFE_CATEGORIES = ("Cc", "Cf", "Cs")
KEPT_FORMAT = "\u00ad\u200c\u200d"


def _unsafe(c: str) -> bool:
    return c not in KEPT_FORMAT and unicodedata.category(c) in UNSAFE_CATEGORIES


def _defuse(s: str, keep: str = "") -> str:
    """s with each unsafe character not in `keep` shown as U+FFFD: visible, and inert on a terminal."""
    if s.isprintable():  # no Cc, Cf or Cs character: one_line's common case (printable()'s text has newlines)
        return s
    return "".join("\ufffd" if c not in keep and _unsafe(c) else c for c in s)


def one_line(text, n: int) -> str:
    """Model or owner text shown on one line of a terminal or file: leading and trailing whitespace is dropped, each
    whitespace run becomes one space, each unsafe character left (see UNSAFE_CATEGORIES) becomes U+FFFD, and secrets
    are redacted before the cut to n characters, so a secret that straddles the cut is still masked."""
    return redact(_defuse(" ".join(str(text).split())))[:n]


def printable(text: str) -> str:
    """Multi-line model text shown as it is (report.md on disk, `ideasim report`): CRLF becomes a newline, and every
    unsafe character but a newline or a tab becomes U+FFFD. Not for text a model reads: the --local persona-text scrub
    matches the raw text."""
    return _defuse(str(text).replace("\r\n", "\n"), keep="\n\t")


def _visible(t: str) -> bool:
    return any(not c.isspace() and unicodedata.category(c) not in UNSAFE_CATEGORIES for c in t)  # kept ZWJ is unseen


_LONE_SURROGATE = re.compile("[\ud800-\udfff]")
_FENCED_JSON = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", re.S)
# The deepest nesting any reply parser reads. Real replies nest a few levels. json's own limit moves with the call
# stack on Python 3.11 (frames count against it), so two parsers of one reply could disagree near it; this cap sits
# far below it on every supported version, so every parser reads a reply the same way.
MAX_JSON_DEPTH = 100
_JSON_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"?|[\[\]{}]')


def _nests_deeper(text: str, i: int = 0, cap: int = MAX_JSON_DEPTH) -> bool:
    """Whether the JSON value json would read from text[i] nests more than cap levels of [ and {. Brackets inside
    strings do not count, as json reads them; the scan stops where the value closes."""
    depth = 0
    for m in _JSON_TOKEN.finditer(text, i):
        t = m.group()
        if t == "[" or t == "{":
            depth += 1
            if depth > cap:
                return True
        elif t == "]" or t == "}":
            depth -= 1
            if depth <= 0:
                return False
    return False


def _whole(s: str) -> str:
    """s with a surrogate pair held as two code points joined into its character, and each lone surrogate shown as
    U+FFFD."""
    return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace") if _LONE_SURROGATE.search(s) else s


def no_lone_surrogates(x):
    """x with no lone surrogate in its strings (dict keys too): each is shown as U+FFFD. A model can write one as a
    JSON escape ("\\ud83d" with no pair), and Python decodes it into a string that no UTF-8 file, hash, pipe, database
    or tokenizer takes. A valid pair is kept as its one character, whether json joined it or a decoder handed it back
    as two code points. Lists and dicts (fresh from json) are changed in place, with an explicit stack, so any depth
    json decodes is fine."""
    if isinstance(x, str):
        return _whole(x)
    stack = [x] if isinstance(x, (list, dict)) else []
    while stack:
        c = stack.pop()
        if isinstance(c, dict):
            if any(isinstance(k, str) and _LONE_SURROGATE.search(k) for k in c):
                items = list(c.items())
                c.clear()
                c.update((_whole(k) if isinstance(k, str) else k, v) for k, v in items)
            pairs = c.items()
        else:
            pairs = enumerate(c)
        for k, v in list(pairs):
            if isinstance(v, str):
                c[k] = _whole(v)
            elif isinstance(v, (list, dict)):
                stack.append(v)
    return x


def reply_json(text: str, object_pairs_hook=None):
    """The JSON object a reply parser keeps (plan.extract_json): the fenced block if the text has one, else the text
    from its first "{" to its last "}", with no lone surrogate (no_lone_surrogates). Raises ValueError when that is
    not JSON, or nests deeper than MAX_JSON_DEPTH. The --local taint fingerprints this object too, so what a run keeps
    of a persona's reply is what the scrub knows."""
    m = _FENCED_JSON.search(text)
    s = m.group(1) if m else text[text.find("{"): text.rfind("}") + 1]
    if _nests_deeper(s):
        raise ValueError(f"reply nests deeper than {MAX_JSON_DEPTH} levels")
    return no_lone_surrogates(json.loads(s, object_pairs_hook=object_pairs_hook))


def one_line_items(value, n: int, k: int, prefix: str = "") -> list[str]:
    """A model's optional list of one-sentence items (the planner's, the dream drafter's or a probe model's
    "problems"), as the owner reads them. An absent or falsy value (null, false, 0, "", [], {}) gives none. A string
    is one item. Any other value,
    and any list item that is not a string, is kept as its JSON, so an item is not dropped for its shape; a null item
    is skipped, as is an item with nothing visible. Each item is one_line(prefix + item, n), and at most k are kept."""
    if not value:
        return []
    items = value if isinstance(value, list) else [value]
    texts = [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in items if x is not None]
    return [one_line(prefix + t, n) for t in texts if _visible(t)][:k]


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
    max_tokens: int = DEFAULT_MAX_TOKENS
    effort: str | None = None  # None: the backend's own default
    seed: int = 0  # the run's seed: runs with other seeds are other samples, even of a request that reads no seed
    draw: int = 0  # the k-th repeat of the same request within one run, which must be a new sample
    needs: str | None = None  # the key of the JSON reply that must hold an answer (json_incident); not part of key()
    asked: tuple[str, ...] = ()  # a persona's question ids in the order the prompt numbers them; not part of key()

    def key(self) -> str:
        """What a recorded reply is replayed for. max_tokens is a backstop and not part of it; effort changes the
        reply, so it is (left out when unset, so recordings made without one still match). seed and draw name which
        sample the request is, so a recording never answers one sample with another's reply; they are never sent to
        a model, and at 0 they are left out, so every key made before they existed is unchanged."""
        h = hashlib.sha256()
        for part in (self.role, self.model, self.system, self.prompt):
            h.update(part.encode())
            h.update(b"\x00")
        if self.effort:
            h.update(b"effort=" + self.effort.encode() + b"\x00")
        if self.seed:
            h.update(b"seed=" + str(self.seed).encode() + b"\x00")
        if self.draw:
            h.update(b"draw=" + str(self.draw).encode() + b"\x00")
        return h.hexdigest()


@dataclass
class Reply:
    text: str
    input_tokens: int = 0  # every input token: uncached, cache reads and cache writes together
    output_tokens: int = 0
    stop: str = ""  # "", "end_turn", "max_tokens" (cut off), "refusal", or another backend reason
    cache_read_tokens: int = 0      # the part of input_tokens served from the prompt cache
    cache_write_tokens: int = 0     # the part of input_tokens written to the prompt cache (any TTL)
    cache_write_1h_tokens: int = 0  # the part of cache_write_tokens written with the 1-hour TTL
    replayed: bool = False  # answered from a recording, not by a model (so its time says nothing about the model)


# The billing classes the cost log and by_role carry, next to input_tokens (all input classes together).
CLASS_FIELDS = ("uncached_input_tokens", "cache_read_tokens", "cache_write_tokens", "cache_write_1h_tokens",
                "output_tokens")
USAGE_FIELDS = ("input_tokens",) + CLASS_FIELDS


def billing_classes(reply: Reply) -> dict[str, int]:
    """The reply's tokens by billing class. Raises CallFailed when they do not add up: a negative count, cache
    tokens beyond the input tokens, or 1-hour writes beyond all writes cannot be priced honestly."""
    tin, read, write, w1h, tout = (reply.input_tokens, reply.cache_read_tokens, reply.cache_write_tokens,
                                   reply.cache_write_1h_tokens, reply.output_tokens)
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (tin, read, write, w1h, tout)) \
            or read + write > tin or w1h > write:
        raise CallFailed(f"reply usage does not add up: input {tin!r}, cache read {read!r}, cache write {write!r} "
                         f"(1-hour {w1h!r}), output {tout!r}", "unreadable")
    return {"input_tokens": tin, "uncached_input_tokens": tin - read - write, "cache_read_tokens": read,
            "cache_write_tokens": write, "cache_write_1h_tokens": w1h, "output_tokens": tout}


def price(model: str, usage: dict[str, int]) -> Fraction:
    """Exact USD for one call's usage (billing_classes) on a model: each class at its list rate (PRICES)."""
    r = PRICES[model]
    tier = LONG_PROMPT_PRICES.get(model)
    if tier is not None and usage["input_tokens"] > tier[0]:
        r = tier[1]
    w1h = usage["cache_write_1h_tokens"]
    return (usage["uncached_input_tokens"] * r.input + usage["cache_read_tokens"] * r.cache_read
            + (usage["cache_write_tokens"] - w1h) * r.cache_write_5m + w1h * r.cache_write_1h
            + usage["output_tokens"] * r.output) / 1_000_000


def failed_cost(req: Request, err: CallFailed, last_usd: float = 0.0,
                rate: Callable[[str, dict[str, int]], Fraction] = price) -> tuple[dict[str, int], Fraction]:
    """The usage and USD a cap is charged for a failed call: what the backend reported it used, else an estimate of one
    full turn: each byte of the prompts as a token (no token is shorter) and a reply that fills its output cap. It is
    never below last_usd, the last cost of the same role and model, which is not used alone: a call that hung ran
    longer than the ones that answered. The claude program can go on for up to four turns once a reply fills its cap
    (notes/slices/gateway-cli-cap.md), so a call that hung there can have cost more than this; MAX_FAILURES bounds how
    often. For anything that keeps a cap of its own."""
    if err.usage is not None:
        return err.usage, rate(req.model, err.usage)
    usage = billing_classes(Reply("", len((req.system + req.prompt).encode()), req.max_tokens))
    return usage, max(rate(req.model, usage), Fraction(last_usd))


def incident(reply: Reply) -> str | None:
    """Why a reply cannot be used as asked, or None: cut off at max_tokens, refused, or empty."""
    if reply.stop == "refusal":
        return "refused"
    if reply.stop == "max_tokens":
        return "cut_off"
    if not reply.text.strip():
        return "empty"
    return None


def no_answer(answers: dict, key: str) -> bool:
    """Whether a JSON reply leaves this key out, null or blank."""
    return answers.get(key) is None or not str(answers[key]).strip()


def persona_answers(text: str, asked: tuple[str, ...] = ()) -> dict:
    """A persona's reply as answers by question id; every reader of one goes through here. asked: the ids in the order
    the prompt numbered them. When the reply's keys are exactly 1..n or exactly q1..qn, none of them an asked id and
    none written twice, each answer goes to the question printed with that number. Any other reply is returned as
    parsed. Raises ValueError as reply_json does."""
    written: list[str] = []

    def keep(pairs):
        written[:] = [k for k, _ in pairs]  # the outermost object closes last
        return dict(pairs)

    answers = reply_json(text, keep)
    if len(written) == len(asked) and not set(asked) & answers.keys():
        for style in ("{}", "q{}"):
            numbered = [style.format(n) for n in range(1, len(asked) + 1)]
            if answers.keys() == set(numbered):
                return {qid: answers[k] for qid, k in zip(asked, numbered)}
    return answers


def json_incident(reply: Reply, needs: str | None = None, asked: tuple[str, ...] = ()) -> str | None:
    """incident, for a reply that was asked for as JSON (a persona's): "not_json" too, when no parser can read it, and
    "no_answer", when the key it needs holds none. It judges the shape alone, never what the reply says, and finds
    what a run counts (run.Context.ask)."""
    kind = incident(reply)
    if kind is None:
        try:
            answers = persona_answers(reply.text, asked)
        except ValueError:
            return "not_json"
        if needs and no_answer(answers, needs):
            kind = "no_answer"
    return kind


class ReplyText(str):
    """The text of a reply as Gateway.call hands it over, with why it cannot be used as asked (incident), if so."""
    incident: str | None = None


def _handed_over(reply: Reply, kind: str | None) -> ReplyText:
    text = ReplyText(no_lone_surrogates(reply.text))
    text.incident = kind
    return text


def unusable(role: str, kind: str, max_tokens: int) -> GatewayError:
    """The error a strict call raises for a reply its caller cannot go on without (gateway.incident's kinds)."""
    what = {"cut_off": f"was cut off at its output cap ({max_tokens} tokens)", "refused": "was a refusal",
            "empty": "was empty"}[kind]
    return GatewayError(f"the {role} reply {what}")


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
    """Replays recorded replies. `record` appends one; a miss raises MissingRecording, or asks `fallback` and records
    its reply when there is one (ask).

    A reply is one line of the file, and it counts as saved once the disk has the whole line (disk.append). Text after
    the last newline is a reply that never got that far, from a run that was killed: it is left out when the file is
    read, and cut off before the next reply is added. Any other line that is no reply is an error."""

    _FIELDS = {"key": str, "text": str, "input_tokens": int, "output_tokens": int}  # what a replay cannot do without

    def __init__(self, path: Path, fallback: Backend | None = None):
        self.path = Path(path)
        self.fallback = fallback
        self._unsaved = ""  # why a paid reply could not be saved
        self._load()

    def _load(self) -> None:
        try:
            data = self.path.read_bytes() if self.path.exists() else b""
        except OSError as e:
            raise RecordingError(f"the recording {self.path} cannot be read ({e.strerror})") from e
        whole = data.rfind(b"\n") + 1
        rows = [self._row(line, n) for n, line in enumerate(data[:whole].split(b"\n"), 1) if line.strip()]
        self._rows: dict[str, dict] = {row["key"]: row for row in rows}
        self._paid = rows  # every line, also one that a later reply to the same request replaced
        self._size, self._whole = len(data), whole

    def _row(self, line: bytes, n: int) -> dict:
        try:
            row = json.loads(line.decode())
        except (ValueError, RecursionError):
            row = None
        if not isinstance(row, dict) or not all(isinstance(row.get(k), t) for k, t in self._FIELDS.items()):
            raise RecordingError(f"line {n} of the recording {self.path} is not a reply, so the file was damaged or "
                                 "edited. Nothing was asked. The other lines may hold replies that were paid for: keep "
                                 "a copy of the file, then take that line out")
        return row

    @contextlib.contextmanager
    def hold(self):
        """Keeps every other process from adding to the file until the block ends. Two runs that add to one recording
        would each pay for what the other already asked."""
        with contextlib.ExitStack() as stack:
            try:
                held = stack.enter_context(disk.hold(self.path))
            except disk.InUse as e:
                raise RecordingError(f"another run is adding to the recording {self.path}. Nothing was asked. Wait for "
                                     "it to end, then run this again: it replays what that run paid for") from e
            except OSError as e:
                raise RecordingError(f"the recording {self.path} cannot be written ({e.strerror}). Nothing was "
                                     "asked") from e
            with held.lock:
                self._catch_up(held)
            yield held

    def _catch_up(self, held: disk.Held) -> None:
        """Reads the file again when something was added to it since: by a run that has ended, or by this process
        through another RecordedBackend."""
        if not held.in_place():
            raise RecordingError(f"the recording {self.path} was moved or replaced during the run. Nothing was asked")
        if os.fstat(held.fd).st_size != self._size:
            self._load()

    def record(self, req: Request, reply: Reply) -> None:
        """Keeps the reply for req. Its text goes through redact(), as the cost log does (owner decision O19), so a
        secret the model wrote never reaches the file and a replay shows [REDACTED] in its place."""
        row = {"key": req.key(), "role": req.role, "model": req.model, "effort": req.effort,
               **{k: v for k, v in asdict(reply).items() if k != "replayed"}}
        row["text"] = redact(row["text"])
        line = (json.dumps(row, sort_keys=True) + "\n").encode()
        with self.hold() as held, held.lock:
            self._catch_up(held)
            if self._size > self._whole:
                os.ftruncate(held.fd, self._whole)
                self._size = self._whole
            disk.append(held.fd, line)
            self._rows[row["key"]] = row
            self._paid.append(row)
            self._size = self._whole = self._size + len(line)

    def paid(self) -> tuple[int, Fraction, int]:
        """How many paid replies the file holds, what they cost in USD at the prices a cap counts with (price), and how
        many of them are left out of that because their model has no known price."""
        usd, unknown = Fraction(0), 0
        for row in self._paid:
            try:
                usd += price(row.get("model"), billing_classes(self._reply(row)))
            except (KeyError, CallFailed):
                unknown += 1
        return len(self._paid), usd, unknown

    def holds(self, req: Request) -> bool:
        """Whether this request would be answered from the recording, which costs nothing."""
        return req.key() in self._rows

    def ask(self, req: Request) -> Reply:
        """A new reply from the fallback, recorded. Whether it could be saved is checked first, as far as that can be
        known, so nothing is paid for a reply that would be lost; if it still cannot be saved when it is there, the
        call was paid for and is a CallFailed, and no other is made."""
        with self.hold() as held:
            if self._unsaved:
                raise RecordingError(f"an earlier reply could not be saved in {self.path} ({self._unsaved}). Nothing "
                                     "was asked")
            if not disk.has_room(Path(held.path).parent):  # the disk that holds the file, where self.path is a link
                raise RecordingError(f"the disk has no room for the recording {self.path} ({disk.NO_ROOM}). Nothing "
                                     "was asked. Make some, then run this again: it replays what was already paid for")
            reply = self.fallback(req)
            try:
                self.record(req, reply)
            except (OSError, RecordingError) as e:
                self._unsaved = getattr(e, "strerror", None) or str(e)
                raise UnsavedReply(f"the reply could not be saved in {self.path} ({self._unsaved}). Fix that, then run "
                                   "this again: it replays every reply saved before and asks for this one again",
                                   "unsaved", billing_classes(reply)) from e
            return reply

    def __call__(self, req: Request) -> Reply:
        if not self.holds(req):
            if self.fallback is None:
                raise MissingRecording(f"no recording for role={req.role} key={req.key()[:12]}")
            with self.hold():
                if not self.holds(req):  # a run that has ended since the file was read may have paid for it
                    return self.ask(req)
        return self.replay(req)

    def replay(self, req: Request) -> Reply:
        """The reply held for a request that holds() says is held."""
        return self._reply(self._rows[req.key()])

    @staticmethod
    def _reply(row: dict) -> Reply:
        # A row recorded before cache classes were kept has none: every input token replays as uncached input.
        return Reply(row["text"], row["input_tokens"], row["output_tokens"], row.get("stop", ""),
                     row.get("cache_read_tokens", 0), row.get("cache_write_tokens", 0),
                     row.get("cache_write_1h_tokens", 0), replayed=True)


_CLI_CAP_ERROR = re.compile(r"exceeded the \d[\d,]* output token maximum")


def _cli_usage(out: dict) -> Reply | None:
    """The usage of a claude CLI result, as a Reply with no text; None when it has none that can be counted."""
    usage = out.get("usage")
    if not isinstance(usage, dict) or not usage:
        return None
    ttl = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    try:
        fresh, read, write, tout = (int(usage.get(k) or 0) for k in (
            "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens"))
        write_1h = min(write, int(ttl.get("ephemeral_1h_input_tokens") or 0))
        reply = Reply("", fresh + read + write, tout, cache_read_tokens=read, cache_write_tokens=write,
                      cache_write_1h_tokens=write_1h)
        billing_classes(reply)
    except (TypeError, ValueError, OverflowError, CallFailed):
        return None
    return reply


class ClaudeCLIBackend:
    """Calls the Claude Code CLI in print mode, so calls bill to the owner's Claude subscription.

    No tools, no MCP, no session persistence, no user settings: a persona or planner gets text in, text out.
    The prompt goes on stdin. The system prompt (a persona's profile, for workers) goes in a file readable by this
    user only (0600, in a fresh 0700 directory), passed as --system-prompt-file and removed when the call returns:
    argv is in the process list, readable by every user on the machine. A request with no system prompt (empty or
    whitespace) is refused before the CLI starts: without --system-prompt-file the CLI would answer with Claude Code's
    own default system prompt, not the role's. Effort goes as --effort. The CLI has no per-request max_tokens flag,
    so req.max_tokens goes in the child's environment as CLAUDE_CODE_MAX_OUTPUT_TOKENS (owner decision O13).
    DISABLE_PROMPT_CACHING=1 too: the CLI cached each whole prompt for an hour, almost never read (owner decision O18).

    Usage: the CLI reports the API's fields, whose input_tokens is the uncached part only. The Reply's input_tokens
    is every input token, with the cache reads, cache writes and the writes' 1-hour part (cache_creation, when
    reported; otherwise every write counts as the 5-minute TTL, the API's default) kept apart.

    Once the program has started, every failure is a CallFailed: an error result with the usage it reports, and a
    timeout, output that is not a result, or a result with no usage that can be counted, with none.
    """

    def __init__(self, binary: str = "claude", timeout: int = 600):
        self.binary = binary
        self.timeout = timeout

    def argv(self, req: Request, system_file: Path | None = None) -> list[str]:
        """The command line. It never holds prompt or system-prompt text; `system_file` is the file holding it."""
        a = [self.binary, "-p", "--model", req.model, "--output-format", "json", "--tools", "",
             "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands",
             "--setting-sources", ""]
        if req.effort:
            if req.effort not in EFFORT_LEVELS:
                raise GatewayError(f"unknown effort {req.effort!r}")
            a += ["--effort", req.effort]
        if system_file is not None:
            a += ["--system-prompt-file", str(system_file)]
        return a

    def __call__(self, req: Request) -> Reply:
        if not req.system.strip():
            raise GatewayError(f"refusing to call the claude CLI for role {req.role!r} with no system prompt: it would "
                               f"run on Claude Code's default system prompt instead of the role's")
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LANG", "TERM", "TMPDIR")}
        env["DISABLE_TELEMETRY"] = "1"
        env["DISABLE_ERROR_REPORTING"] = "1"
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(req.max_tokens)  # the CLI's only per-request output cap
        env["DISABLE_PROMPT_CACHING"] = "1"  # owner decision O18: almost nothing the CLI caches is read back
        with tempfile.TemporaryDirectory(prefix="ideasim-") as d:  # mkdtemp: mode 0700, removed on exit
            path = Path(d) / "system.txt"
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(req.system)
            try:
                p = subprocess.run(self.argv(req, path), input=req.prompt, capture_output=True, text=True,
                                   timeout=self.timeout, env=env)
            except subprocess.TimeoutExpired:
                raise CallFailed(f"claude CLI timed out after {self.timeout}s (role {req.role}, model {req.model})",
                                 "timeout") from None
            except UnicodeDecodeError:
                raise CallFailed("claude CLI returned output that is not text", "unreadable") from None
        try:
            out = json.loads(p.stdout)
        except (ValueError, RecursionError) as e:  # not JSON, or JSON past one of Python's limits
            raise CallFailed(f"claude CLI returned non-JSON (exit {p.returncode}): {redact(p.stderr)[:200]}",
                             "unreadable") from e
        if not isinstance(out, dict):
            raise CallFailed(f"claude CLI returned JSON that is not an object (exit {p.returncode})", "unreadable")
        spent = _cli_usage(out)
        # A reply that reaches CLAUDE_CODE_MAX_OUTPUT_TOKENS makes the CLI ask for more in further turns; it then
        # reports only the last turn's text, as a clean stop, or gives up with an error naming the cap. With no tools a
        # reply takes one turn, so either sign means a cut-off whose text is not the reply: hand back none of it, and
        # keep the usage so the tokens spent are billed (notes/slices/gateway-cli-cap.md).
        capped = bool(out.get("is_error")) and bool(_CLI_CAP_ERROR.search(str(out.get("result", ""))))
        continued = isinstance(out.get("num_turns"), int) and out["num_turns"] > 1
        if (p.returncode != 0 or out.get("is_error")) and not capped:
            raise CallFailed(f"claude CLI error: {redact(str(out.get('result', '')))[:200]}", "error",
                             billing_classes(spent) if spent else None)
        if spent is None:
            raise CallFailed("claude CLI reply has no usage that can be counted, so its cost is unknown", "unreadable")
        # The result's stop reason (CLI 2.1.347 reports stop_reason, seen in real calls); a result without it reads as a
        # normal stop.
        stop = "max_tokens" if capped or continued else str(out.get("stop_reason") or "")
        text = "" if capped or continued else str(out.get("result", ""))
        return replace(spent, text=text, stop=stop)


@dataclass
class Gateway:
    backend: Backend
    budget: Budget = field(default_factory=Budget)
    log_path: Path | None = None
    pins: dict[str, str] | None = None
    efforts: dict[str, str] | None = None  # role -> effort level, over ROLE_EFFORT and MODEL_EFFORT
    failures: Failures = field(default_factory=Failures)  # give several gateways one to stop them together

    def __post_init__(self):
        self._pins = dict(PINNED)
        for role, model in (self.pins or {}).items():
            if model not in PRICES:
                raise GatewayError(f"unknown model {model!r} for role {role!r}")
            self._pins[role] = model
        self._efforts = {**ROLE_EFFORT, **(self.efforts or {})}
        for role, level in self._efforts.items():
            if role not in self._pins:
                raise GatewayError(f"effort set for unknown role {role!r}")
            if level not in EFFORT_LEVELS:
                raise GatewayError(f"effort for {role!r} must be one of {', '.join(EFFORT_LEVELS)} (got {level!r})")
        self.spent_usd = 0.0  # float(self._spent), for readers and the cap's comparisons
        self.spent_tokens = 0  # every token of every class: the token cap bounds context, not price
        self._spent = Fraction(0)
        self._last_cost: dict[str, tuple[float, int]] = {}
        self._roles: dict[str, dict] = {}
        self._incidents: dict[str, dict[str, int]] = {}
        self._lock = threading.Lock()

    def model_for(self, role: str) -> str:
        if role not in self._pins:
            raise GatewayError(f"unknown role {role!r}")
        return self._pins[role]

    def effort_for(self, role: str, model: str) -> str | None:
        """The role's effort: a per-role setting, else the model's API default (None for a local model)."""
        return self._efforts.get(role) or MODEL_EFFORT.get(model)

    @staticmethod
    def max_tokens_for(role: str) -> int:
        return MAX_TOKENS.get(role, DEFAULT_MAX_TOKENS)

    def _count_incident(self, role: str, reply: Reply) -> str | None:
        """Call with the lock held."""
        kind = incident(reply)
        if kind:
            r = self._incidents.setdefault(role, {})
            r[kind] = r.get(kind, 0) + 1
        return kind

    def incidents(self) -> dict[str, dict[str, int]]:
        """Per role, replies that could not be used as asked: {"cut_off", "refused", "empty"} -> count."""
        with self._lock:
            return {role: dict(sorted(v.items())) for role, v in sorted(self._incidents.items())}

    @staticmethod
    def cost(model: str, tin: int, tout: int, cache_read: int = 0, cache_write: int = 0,
             cache_write_1h: int = 0) -> float:
        """USD at list rates. tin is every input token; cache_read and cache_write are the parts of it read from and
        written to the prompt cache, and cache_write_1h the part of the writes with the 1-hour TTL."""
        return float(price(model, billing_classes(Reply("", tin, tout, "", cache_read, cache_write, cache_write_1h))))

    @staticmethod
    def reply_cost(model: str, reply: Reply) -> float:
        """USD at list rates for one reply, each billing class at its own rate."""
        return float(price(model, billing_classes(reply)))

    def _account(self, tally: dict, usage: dict[str, int], usd: Fraction) -> None:
        """Add one call to a per-role (or per-model) tally. Call with the lock held."""
        tally["calls"] += 1
        for k in USAGE_FIELDS:
            tally[k] += usage[k]
        tally["usd"] += usd

    def _spend(self, key: str, usage: dict[str, int], usd: Fraction) -> None:
        """Count one call against the caps. Call with the lock held."""
        tok = usage["input_tokens"] + usage["output_tokens"]
        self._spent += usd
        self.spent_usd = float(self._spent)
        self.spent_tokens += tok
        self._last_cost[key] = (float(usd), tok)

    def _price(self, model: str, usage: dict[str, int]) -> Fraction:
        return price(model, usage)

    def _tallies(self, role: str, model: str) -> list[dict]:
        """The tallies a call counts in. Call with the lock held."""
        return [self._roles.setdefault(role, _tally())]

    def _bill(self, key: str, req: Request, usage: dict[str, int], usd: Fraction, seconds: float, run_id: str,
              **extra) -> None:
        """Count one started call against the caps and in its tallies, and log it. Call with the lock held."""
        self._spend(key, usage, usd)
        for tally in self._tallies(req.role, req.model):
            self._account(tally, usage, usd)
        if self.log_path is not None:
            row = {"run_id": run_id, "role": req.role, "model": req.model, "prompt_sha": req.key()[:16], **usage,
                   "usd": float(usd), "effort": req.effort, "max_tokens": req.max_tokens, "seconds": seconds, **extra}
            if req.draw:
                row["draw"] = req.draw  # a repeat within a run
            self._log(row)

    def _send(self, backend: Backend, req: Request, key: str, run_id: str, **extra) -> tuple[Reply, str | None]:
        """One call to a backend, checked against the caps before it and billed and logged after it, whatever came of
        it: the reply, and why it cannot be used as asked (incident). key is what the cap keeps its last cost by;
        extra goes in the cost-log row. A failed call's row says how it failed, and cost_unknown when its tokens and
        USD are an estimate."""
        self.failures.check()
        with self._lock:
            self._check_budget(key)
        t0 = time.monotonic()
        try:
            reply = backend(req)
            usage = billing_classes(reply)
        except (CallFailed, KeyboardInterrupt) as e:  # Ctrl-C ends the run, but the call it stops was started
            seconds = round(time.monotonic() - t0, 3)
            err = e if isinstance(e, CallFailed) else CallFailed("stopped by Ctrl-C", "interrupted")
            if err.usage is None:
                extra["cost_unknown"] = True
            with self._lock:
                last_usd, last_tok = self._last_cost.get(key, (0.0, 0))
                usage, usd = failed_cost(req, err, last_usd, self._price)
                self._bill(key, req, usage, usd, seconds, run_id, failed=err.kind, **extra)
                # A call that failed cheaply says nothing about what the next one costs.
                now_usd, now_tok = self._last_cost[key]
                self._last_cost[key] = (max(last_usd, now_usd), max(last_tok, now_tok))
            if err is e and not isinstance(e, RecordingError):  # that one ends the run by itself, and says why
                self.failures.failed(req.role, req.model, err)
            raise
        seconds = round(time.monotonic() - t0, 3)
        if reply.replayed:
            extra["replayed"] = True
        else:  # a recording says nothing about whether the model answers now
            self.failures.worked(req.role, req.model)
        with self._lock:
            kind = self._count_incident(req.role, reply)
            if kind:
                extra["incident"] = kind
            self._bill(key, req, usage, self._price(req.model, usage), seconds, run_id, **extra)
        return reply, kind

    def _log(self, row: dict) -> None:
        """Append one cost-log row. Call with the lock held."""
        Path(self.log_path).parent.mkdir(parents=True, exist_ok=True)
        with Path(self.log_path).open("a") as f:
            f.write(redact(json.dumps(row, sort_keys=True)) + "\n")

    def _check_budget(self, role: str) -> None:
        est_usd, est_tok = self._last_cost.get(role, (0.0, 0))
        if self.spent_usd >= self.budget.usd:
            raise BudgetExceeded(f"budget ${self.budget.usd:.2f} spent (the cap is --budget-usd)")
        if self.spent_usd + est_usd > self.budget.usd + 1e-12:
            raise BudgetExceeded(f"budget ${self.budget.usd:.2f} would be exceeded (spent ${self.spent_usd:.4f}; the "
                                 "cap is --budget-usd)")
        if self.budget.tokens is not None and self.spent_tokens + est_tok > self.budget.tokens:
            raise BudgetExceeded(f"token budget {self.budget.tokens} would be exceeded (spent {self.spent_tokens})")

    def call(self, role: str, prompt: str, system: str = "", max_tokens: int | None = None, run_id: str = "",
             strict: bool = False, seed: int = 0, draw: int = 0, needs: str | None = None,
             asked: tuple[str, ...] = ()) -> ReplyText:
        """One model call. seed and draw say which sample this is (Request.key); a recording keeps samples apart.
        max_tokens defaults to the role's backstop (MAX_TOKENS); effort comes from effort_for. A lone surrogate in the
        prompt or the reply is shown as U+FFFD (no_lone_surrogates), so neither can stop the call.
        strict: a reply that is cut off, refused or empty raises GatewayError naming why (after it is billed and
        logged), for a caller that cannot go on without it; otherwise it is only counted (incidents).
        needs: the key of a JSON reply its caller cannot use it without. A recording may ask again when it is missing.
        asked: the question ids a persona was shown, in printed order (persona_answers).
        A call that fails raises CallFailed, also after it is billed and logged, or RepeatedFailures when it is the
        one that stops the run."""
        model = self.model_for(role)
        prompt, system = no_lone_surrogates(prompt), no_lone_surrogates(system)
        req = Request(role=role, model=model, prompt=prompt, system=system,
                      max_tokens=max_tokens or self.max_tokens_for(role), effort=self.effort_for(role, model),
                      seed=seed, draw=draw, needs=needs, asked=asked)
        reply, kind = self._send(self.backend, req, role, run_id)
        if strict and kind:
            raise unusable(role, kind, req.max_tokens)
        return _handed_over(reply, kind)

    def by_role(self) -> dict[str, dict]:
        """Per-role totals: calls, tokens by billing class (USAGE_FIELDS) and USD. USD is the exact sum of each call's
        price, rounded once, so it does not depend on call order."""
        with self._lock:
            return {k: _public(v) for k, v in sorted(self._roles.items())}

    def total_usd(self) -> float:
        """Every role's USD together: the exact sum, rounded once."""
        with self._lock:
            return round(float(sum((t["usd"] for t in self._roles.values()), Fraction(0))), 8)


# --- --local: persona workers on an OpenAI-compatible server on this machine (SPEC 4.1 item 4, SPEC 4.4) ---------

class NotLoopback(GatewayError):
    """A local backend was pointed at, or its name resolved to, somewhere other than this machine."""


def is_loopback_ip(host: str) -> bool:
    """True only for a loopback IP literal (127.0.0.0/8, ::1, ::ffff:127.x). Names are never resolved here."""
    try:
        return ipaddress.ip_address(str(host)).is_loopback
    except ValueError:
        return False


def loopback_base_url(url: str) -> tuple[str, str]:
    """Check an OpenAI-style base URL; return (base ending in /v1, "host:port" for logs) or raise NotLoopback.

    Only plain http to a loopback IP literal or the exact name "localhost" passes. Anything a resolver could map
    elsewhere (other names, "localhost.", decimal or octal IPs, 0.0.0.0) is refused, as are credentials in the URL,
    queries, fragments, other schemes and other paths. https is refused too: on loopback it protects nothing, and
    one plain-http code path keeps the per-connect address filter simple. No socket is opened here.
    """
    if not isinstance(url, str) or not url or any(c.isspace() or ord(c) < 32 for c in url):
        raise NotLoopback("local base URL is empty or has whitespace or control characters")
    try:
        p = urllib.parse.urlsplit(url)
        port = p.port
    except ValueError as e:
        raise NotLoopback(f"local base URL is not valid: {e}") from None
    if p.scheme != "http":
        raise NotLoopback(f"local base URL must start with http:// (got {p.scheme or 'no'} scheme)")
    if p.username is not None or p.password is not None:
        raise NotLoopback("local base URL must not carry credentials; pass api_key instead")
    if p.query or p.fragment:
        raise NotLoopback("local base URL must not have a query or fragment")
    host = p.hostname or ""
    if host != "localhost" and not is_loopback_ip(host):
        raise NotLoopback(f"refusing non-loopback host {host!r}: --local keeps persona text on this machine")
    path = p.path.rstrip("/") or "/v1"
    if not path.endswith("/v1"):
        raise NotLoopback(f"local base URL path must be empty or end in /v1 (got {p.path!r})")
    h = f"[{host}]" if ":" in host else host
    return f"http://{h}{f':{port}' if port is not None else ''}{path}", f"{h}:{port or 80}"


_LOCAL_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,199}")


def check_local_model_id(model) -> str:
    """The exact id the local server serves (e.g. qwen3:8b), so the pin is explicit and cannot pose as a cloud one."""
    if not isinstance(model, str) or not _LOCAL_MODEL_ID.fullmatch(model):
        raise GatewayError(f"pin the exact model id the local server serves, e.g. qwen3:8b (got {str(model)[:40]!r})")
    if model in PRICES or model.lower().startswith("claude"):
        raise GatewayError(f"{model!r} is a cloud model id or the 'local' placeholder; pin the local model's own id")
    return model


class _LoopbackConnection(http.client.HTTPConnection):
    """Connects to loopback addresses only. The host is resolved here and every non-loopback answer is dropped before
    a socket opens, so a resolver (or /etc/hosts) that maps "localhost" elsewhere gets no packet, not even a TCP
    handshake. With no loopback address left, NotLoopback is raised and nothing is sent. The sockaddr connected to is
    the resolved loopback one, never re-resolved."""

    def connect(self):
        sys.audit("http.client.connect", self, self.host, self.port)  # as http.client's own connect does
        infos = socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM)
        loop = [ai for ai in infos if is_loopback_ip(str(ai[4][0]).split("%", 1)[0])]
        if not loop:
            seen = ", ".join(sorted({str(ai[4][0]) for ai in infos})) or "no address"
            raise NotLoopback(f"{self.host} resolves to {seen}, not loopback; no connection was made")
        err: OSError | None = None
        for family, socktype, proto, _, addr in loop:
            sock = socket.socket(family, socktype, proto)
            try:
                if isinstance(self.timeout, (int, float)):
                    sock.settimeout(self.timeout)
                sock.connect(addr)
            except OSError as e:
                sock.close()
                err = e
                continue
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            self.sock = sock
            return
        raise err


class _LoopbackHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_LoopbackConnection, req)


def _loopback_opener() -> urllib.request.OpenerDirector:
    """Plain HTTP plus error handling, nothing else: no ProxyHandler (so http_proxy and friends are ignored), no
    redirect handler (a 3xx is an error, never a second request), no file, ftp or data schemes."""
    o = urllib.request.OpenerDirector()
    for h in (_LoopbackHandler(), urllib.request.HTTPErrorProcessor(), urllib.request.HTTPDefaultErrorHandler()):
        o.add_handler(h)
    return o


_THINK = re.compile(r"\A\s*<think>.*?</think>\s*", re.S)


class LocalBackend:
    """An OpenAI-compatible chat server on this machine (vLLM, Ollama, llama.cpp, LM Studio), for --local workers.

    POST {base}/chat/completions, urllib only. The base URL must be loopback (checked when built, and every connect
    keeps only the loopback addresses the name resolves to); environment proxies and redirects are ignored, so a
    prompt can only reach this machine. The model id is pinned: a request pinned to another model is refused before
    any network, and so is a reply that says another model answered (strict_model=False for servers that report a
    fixed name). Tokens come from the reply's `usage`; a reply without it is an error, since the token budget could
    not be enforced. Cost 0.
    A leading <think>...</think> block (Qwen3, DeepSeek-R1 on Ollama) is dropped: it is not the persona's answer.
    """

    def __init__(self, base_url: str, model: str, timeout: float = 120.0, api_key: str | None = None,
                 strict_model: bool = True, max_response_bytes: int = 8 << 20,
                 temperature: float | None = None, seed: int | None = None):
        self.base_url, self.endpoint = loopback_base_url(base_url)
        self.model = check_local_model_id(model)
        self.timeout = timeout
        self.strict_model = strict_model
        self.max_response_bytes = max_response_bytes
        self.temperature = temperature
        self.seed = seed
        if api_key and (not api_key.isprintable() or any(c.isspace() for c in api_key)):
            raise GatewayError("local api_key has whitespace or control characters")  # never echo the key
        self._api_key = api_key or None
        self._opener = _loopback_opener()

    def __repr__(self) -> str:
        return f"LocalBackend({self.base_url!r}, model={self.model!r})"

    def _mask(self, text: str) -> str:
        text = redact(text)
        return text.replace(self._api_key, "[REDACTED]") if self._api_key else text

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        where = f"local model server {self.endpoint}"
        headers = {"Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        r = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(r, timeout=self.timeout) as resp:
                raw = resp.read(self.max_response_bytes + 1)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                err = json.loads(e.read(4096))
                msg = err.get("error", err) if isinstance(err, dict) else err
                msg = msg.get("message", msg) if isinstance(msg, dict) else msg
                detail = f": {self._mask(str(msg))[:160]}"
            except (ValueError, OSError, http.client.HTTPException):
                pass
            finally:
                e.close()
            hint = " (redirects are not followed)" if 300 <= e.code < 400 else ""
            raise CallFailed(f"{where} returned HTTP {e.code}{hint}{detail}", "error") from None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            reason = getattr(e, "reason", e)
            message = f"{where} unreachable: {type(reason).__name__}: {self._mask(str(reason))[:120]}"
            if isinstance(e, urllib.error.URLError):  # urllib raises it until the request is sent: no call was started
                raise GatewayError(message) from None
            raise CallFailed(message, "timeout" if isinstance(e, TimeoutError) else "unreadable") from None
        if len(raw) > self.max_response_bytes:
            raise CallFailed(f"{where} sent more than {self.max_response_bytes} bytes", "unreadable")
        try:
            out = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            raise CallFailed(f"{where} returned non-JSON", "unreadable") from None
        if not isinstance(out, dict):
            raise CallFailed(f"{where} returned JSON that is not an object", "unreadable")
        return out

    def __call__(self, req: Request) -> Reply:
        if req.model != self.model:
            raise GatewayError(f"pin mismatch: this local backend serves {self.model!r}, the request is pinned to "
                               f"{req.model!r}")
        where = f"local model server {self.endpoint}"
        messages = ([{"role": "system", "content": req.system}] if req.system else []) \
            + [{"role": "user", "content": req.prompt}]
        body = {"model": self.model, "messages": messages, "max_tokens": req.max_tokens, "stream": False}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.seed is not None:
            body["seed"] = self.seed
        out = self._request("POST", "/chat/completions", body)
        served = out.get("model")
        if self.strict_model and served is not None and served != self.model:
            raise CallFailed(f"{where} answered as {str(served)[:80]!r}, not the pinned {self.model!r}", "unreadable")
        try:
            text = out["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise CallFailed(f"{where} reply has no choices[0].message.content", "unreadable") from None
        if not isinstance(text, str):
            raise CallFailed(f"{where} reply content is not text", "unreadable")
        usage = out.get("usage")
        tin = usage.get("prompt_tokens") if isinstance(usage, dict) else None
        tout = usage.get("completion_tokens") if isinstance(usage, dict) else None
        if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (tin, tout)):
            raise CallFailed(f"{where} reply has no valid usage field, so its tokens cannot be budgeted", "unreadable")
        finish = out["choices"][0].get("finish_reason") if isinstance(out["choices"][0], dict) else None
        stop = {"length": "max_tokens", "content_filter": "refusal"}.get(finish, str(finish or ""))
        return Reply(_THINK.sub("", text, count=1), tin, tout, stop)

    def models(self) -> list[str]:
        """Model ids the server lists at GET {base}/models (vLLM, Ollama, llama.cpp and LM Studio all serve it)."""
        data = self._request("GET", "/models").get("data")
        if not isinstance(data, list):
            raise GatewayError(f"local model server {self.endpoint} gave no model list")
        return sorted({str(m["id"]) for m in data if isinstance(m, dict) and "id" in m})

    def preflight(self) -> None:
        """Fail before a run spends anything if the server is down or does not serve the pinned model. No prompt."""
        served = self.models()
        if self.strict_model and self.model not in served:
            raise GatewayError(f"local model server {self.endpoint} does not serve the pinned model {self.model!r} "
                               f"(it serves: {', '.join(served[:8]) or 'nothing'})")


def parse_local(spec: str, **kw) -> LocalBackend:
    """`MODEL@URL`, as the --local flag takes it, e.g. `qwen3:8b@http://127.0.0.1:11434/v1`."""
    model, sep, url = spec.rpartition("@")
    if not sep or not model or not url:
        raise GatewayError("--local takes MODEL@URL, e.g. qwen3:8b@http://127.0.0.1:11434/v1")
    return LocalBackend(url, model, **kw)


@dataclass(frozen=True)
class Route:
    """One place a role's calls can go: a backend and the exact model id it is pinned to."""
    backend: Backend
    model: str

    @property
    def local(self) -> bool:
        return isinstance(self.backend, LocalBackend)


_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")


def _json_objects(text: str) -> list[dict]:
    """Every JSON object that decodes at a "{" of text, outermost first (nested ones are inside them). This is a
    superset of what a reply parser that takes a fenced or bare object (plan.extract_json, used by run.py) can read."""
    dec, out, i = json.JSONDecoder(), [], text.find("{")
    while i != -1:
        if _nests_deeper(text, i):
            # Past MAX_JSON_DEPTH no parser reads it, and retrying from each "{" inside would cost the depth each try.
            # The scan is a backstop: add_answer also fingerprints reply_json's object and the whole reply, which are
            # all a parser keeps.
            break
        try:
            obj, end = dec.raw_decode(text, i)
        except ValueError:
            end = i + 1
        else:
            out.append(no_lone_surrogates(obj))  # as plan.extract_json keeps it
        i = text.find("{", end)
    return out


class PersonaTaint:
    """Fingerprints of persona text, so text bound for a non-local backend can be scrubbed of it.

    Two kinds of match, both literal, each raw and JSON-escaped (once and twice), and each also with "<" escaped the
    way the prompt builders fence data (&lt; and \\u003c):
    - Whole answer values of any length, as quoted tokens: "<value>". That is how downstream code quotes answers
      (report.md writes objections as - "<text>"; the judge json.dumps each answer), so a 4-character answer is
      caught where it is quoted, while the same word elsewhere is left alone. A value is what run.py keeps: the
      reply itself, or str() of each JSON value in it (so 4 is kept as "4").
    - Pieces of min_len characters or more (whole strings, lines, sentences) anywhere, quoted or not.
    A short answer pasted unquoted, cut mid-sentence or paraphrased is not caught; the current prompt builders do
    none of these. Over-scrubbing is the safe failure.
    """

    MARK = "[persona text withheld: local mode]"
    _QUOTED = '"' + MARK + '"'

    def __init__(self, min_len: int = 16):
        self.min_len = min_len
        self._forms: dict[str, str] = {}  # form -> what replaces it
        self._ordered: list[tuple[str, str]] | None = []  # longest first; None until the next scrub sorts it
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._forms)

    def _merge(self, forms: dict[str, str]) -> None:
        # Prompt builders fence data by escaping "<" (plan.as_data: &lt;, plan.json_data: \u003c), so each form is
        # also kept in those two spellings.
        spelled: dict[str, str] = {}
        for f, rep in forms.items():
            for v in (f, f.replace("<", "&lt;"), f.replace("<", "\\u003c")):
                spelled[v] = max(spelled.get(v, rep), rep, key=lambda r: (len(r), r))
        with self._lock:
            for f, rep in spelled.items():
                old = self._forms.get(f)
                new = rep if old is None else max(old, rep, key=lambda r: (len(r), r))  # independent of call order
                if new != old:
                    self._forms[f] = new
                    self._ordered = None  # sorted at the next scrub: workers add often, the cloud scrubs rarely

    def _add(self, pieces) -> None:
        forms = {}
        for p in pieces:
            p = p.strip()
            if len(p) >= self.min_len:
                once = {p, json.dumps(p)[1:-1], json.dumps(p, ensure_ascii=False)[1:-1]}
                for f in once | {json.dumps(x, ensure_ascii=a)[1:-1] for x in once for a in (True, False)}:
                    forms[f] = self.MARK
        self._merge(forms)

    def _add_quoted(self, values) -> None:
        forms = {}
        for v in values:
            for s in {v, v.strip()}:
                if not s.strip():
                    continue  # an empty answer says nothing, and "" is everywhere in JSON
                for q in ('"' + s + '"', json.dumps(s), json.dumps(s, ensure_ascii=False)):
                    forms[q] = self._QUOTED
                    for esc in (json.dumps(q)[1:-1], json.dumps(q, ensure_ascii=False)[1:-1]):
                        forms[esc] = json.dumps(self._QUOTED)[1:-1]
        self._merge(forms)

    def add_whole(self, text: str) -> None:
        """The exact string only: a worker prompt, whose parts (offer, questions) are the cloud's own text."""
        self._add([text])

    def add_lines(self, text: str) -> None:
        """The string and each line: a persona system prompt, whose PROFILE_JSON line is the persona spec."""
        self._add([text, *text.splitlines()])

    def add_answer(self, text: str) -> None:
        """A persona's reply: the reply and every JSON value in it as whole quoted values of any length, and the
        reply, its strings, and their lines and sentences as pieces."""
        strings, values = [text], []  # every string is a value too; the reply itself is what run.py keeps if not JSON
        objs = _json_objects(text)
        try:
            objs.append(reply_json(text))  # what run.py keeps, whatever the scan found (a fence can hide it)
        except ValueError:
            pass  # run.py keeps the whole reply, which is fingerprinted below
        for obj in objs:
            values += [v if isinstance(v, str) else str(v) for v in obj.values()]  # run.py keeps str(value)
            stack = [obj]
            while stack:
                v = stack.pop()
                if isinstance(v, str):
                    strings.append(v)
                elif isinstance(v, dict):
                    stack.extend(v.values())
                elif isinstance(v, list):
                    stack.extend(v)
        self._add_quoted(values + strings)
        self._add([piece for s in strings for piece in (s, *_SENTENCES.split(s))])

    def scrub(self, text: str) -> tuple[str, int]:
        """Replace every fingerprinted span with MARK (quoted where the span was quoted). Returns (text, spans)."""
        with self._lock:
            if self._ordered is None:
                self._ordered = sorted(self._forms.items(), key=lambda kv: (-len(kv[0]), kv[0]))
            forms = self._ordered
        n = 0
        for f, rep in forms:
            if f in text:
                n += text.count(f)
                text = text.replace(f, rep)
        return text, n


def _tally() -> dict:
    """Calls, tokens by billing class, and the exact USD of one role (or one role on one model)."""
    return {"calls": 0, **{k: 0 for k in USAGE_FIELDS}, "usd": Fraction(0)}


def _public(tally: dict) -> dict:
    """A tally as by_role reports it: JSON-ready, USD rounded once from its exact sum."""
    return {**tally, "usd": round(float(tally["usd"]), 8)}


@dataclass
class RoutedGateway(Gateway):
    """A Gateway that sends chosen roles elsewhere: for --local, workers to a loopback server; planner, writer and
    judge stay on the default backend.

    routes: role -> one or more LocalBackend or Route. With several, each persona (the request's system prompt) goes
    to one route by a stable hash, so a persona keeps one model family across every question, framing and control
    in a run: mixing families inside a persona would confound the order and wording controls.
    private_roles: roles whose text must stay on this machine. Each needs routes, all local. What those calls sent
    and got back is fingerprinted and scrubbed from anything later sent to a non-local backend (the judge quotes
    persona answers), so the promise holds whatever the downstream prompt builders do.

    Accounting: each call is priced by the model it ran on (local: 0); the budget estimate is kept per (role, model),
    so a free local call never hides the cost of the next paid one; local tokens count toward the token budget.
    by_role adds the role's model (several joined by "+"), a per-model breakdown and the number of local calls.
    """

    routes: dict = field(default_factory=dict)
    private_roles: frozenset = frozenset()

    def __post_init__(self):
        super().__post_init__()
        self.private_roles = frozenset(self.private_roles)
        self._routes: dict[str, tuple[Route, ...]] = {}
        for role, rs in sorted(self.routes.items()):
            if role not in self._pins:
                raise GatewayError(f"unknown role {role!r}")
            if role in (self.pins or {}):
                raise GatewayError(f"role {role!r} is pinned twice: by pins and by its routes")
            items = []
            for r in (rs if isinstance(rs, (list, tuple)) else [rs]):
                if isinstance(r, LocalBackend):
                    r = Route(r, r.model)
                if not isinstance(r, Route):
                    raise GatewayError(f"a route for {role!r} must be a LocalBackend or Route(backend, model)")
                if r.local and r.model != r.backend.model:
                    raise GatewayError(f"route for {role!r} pins {r.model!r} on a backend serving {r.backend.model!r}")
                if not r.local and r.model not in PRICES:
                    raise GatewayError(f"unknown model {r.model!r} for role {role!r}")
                items.append(r)
            models = [r.model for r in items]
            if not items or len(set(models)) != len(models):
                raise GatewayError(f"role {role!r} needs one or more routes with distinct models (got {models})")
            self._routes[role] = tuple(items)
        for role in sorted(self.private_roles):
            if role not in self._routes or not all(r.local for r in self._routes[role]):
                raise GatewayError(f"private role {role!r} needs local routes only; it must never fall back to a "
                                   f"non-local backend")
        self._local_models = {r.model for rs in self._routes.values() for r in rs if r.local}
        self._taint = PersonaTaint() if self.private_roles else None
        self._by_model: dict[tuple[str, str], dict] = {}
        self._withheld: dict[str, int] = {}

    def model_for(self, role: str) -> str:
        rs = self._routes.get(role)
        return "+".join(r.model for r in rs) if rs else super().model_for(role)

    def route_for(self, role: str, system: str = "") -> Route | None:
        """The route a call takes (None: the default backend). A pure function of (role, system prompt)."""
        rs = self._routes.get(role)
        if not rs:
            return None
        if len(rs) == 1:
            return rs[0]
        return rs[int.from_bytes(hashlib.sha256(system.encode()).digest()[:8], "big") % len(rs)]

    def _price(self, model: str, usage: dict[str, int]) -> Fraction:
        return Fraction(0) if model in self._local_models else super()._price(model, usage)

    def _tallies(self, role: str, model: str) -> list[dict]:
        return [*super()._tallies(role, model), self._by_model.setdefault((role, model), _tally())]

    def call(self, role: str, prompt: str, system: str = "", max_tokens: int | None = None, run_id: str = "",
             strict: bool = False, seed: int = 0, draw: int = 0, needs: str | None = None,
             asked: tuple[str, ...] = ()) -> ReplyText:
        # First: the route, the scrub (whose fingerprints hold no lone surrogate) and the key all read the text sent.
        prompt, system = no_lone_surrogates(prompt), no_lone_surrogates(system)
        route = self.route_for(role, system)
        model = route.model if route else self.model_for(role)
        backend = route.backend if route else self.backend
        local = bool(route and route.local)
        if role in self.private_roles and not local:  # unreachable by construction; kept as a last line
            raise GatewayError(f"refusing to send private role {role!r} off this machine")
        withheld = 0
        if self._taint is not None and not local:
            prompt, a = self._taint.scrub(prompt)
            system, b = self._taint.scrub(system)
            withheld = a + b
        req = Request(role=role, model=model, prompt=prompt, system=system,
                      max_tokens=max_tokens or self.max_tokens_for(role), effort=self.effort_for(role, model),
                      seed=seed, draw=draw, needs=needs, asked=asked)
        extra: dict = {"local": local}
        if local:
            extra["endpoint"] = backend.endpoint
        if withheld:
            extra["withheld"] = withheld
        reply, kind = self._send(backend, req, f"{role}@{model}", run_id, **extra)
        text = _handed_over(reply, kind)
        if self._taint is not None and role in self.private_roles:
            self._taint.add_lines(system)
            self._taint.add_whole(prompt)
            self._taint.add_answer(text)
        if withheld:
            with self._lock:
                self._withheld[role] = self._withheld.get(role, 0) + withheld
        if strict and kind:
            raise unusable(role, kind, req.max_tokens)
        return text

    def by_role(self) -> dict[str, dict]:
        """Per-role totals with the model(s) each role ran on, each with tokens by billing class. USD is the exact sum
        of each call's price (local: 0), rounded once."""
        out = {}
        with self._lock:
            for role, v in sorted(self._roles.items()):
                models = {m: {**_public(t), "local": m in self._local_models}
                          for (r, m), t in sorted(self._by_model.items()) if r == role}
                out[role] = {**_public(v), "model": self.model_for(role),
                             "local_calls": sum(t["calls"] for t in models.values() if t["local"]), "models": models}
        return out

    def privacy(self) -> dict:
        """What stayed on this machine, for the report: private roles, every route, and how many persona-text spans
        were withheld from each non-local role."""
        return {"private_roles": sorted(self.private_roles),
                "routes": {role: [{"model": r.model, "local": r.local,
                                   **({"endpoint": r.backend.endpoint} if r.local else {})} for r in rs]
                           for role, rs in sorted(self._routes.items())},
                "withheld_spans": dict(sorted(self._withheld.items())),
                "fingerprints": len(self._taint) if self._taint is not None else 0}

    def preflight(self) -> None:
        """Check every local server is up and serves its pinned model, before any paid call is made."""
        seen: set[int] = set()
        for rs in self._routes.values():
            for r in rs:
                if r.local and id(r.backend) not in seen:
                    seen.add(id(r.backend))
                    r.backend.preflight()
