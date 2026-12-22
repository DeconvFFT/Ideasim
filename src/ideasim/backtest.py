"""Backtest harness (SPEC 5, milestone M4): does the swarm predict real outcomes better than cheap baselines, and at
what cost?

Flow. A set of items with known outcomes (JSONL, one idea brief each) is frozen: a sha256 manifest covers the items
and a three-way split (dev, validation, sealed test) drawn once from a recorded seed, stratified by outcome. Any later
change refuses to run. Before scoring, a leakage probe asks every model that reads a brief whether it already knows
the outcome; items it names correctly are dropped, with the reason recorded. Five predictors then score the chosen
split: the hybrid swarm (ideasim.run.run as shipped), the all-Opus swarm (same code, every role pinned to the planner
model through the gateway's pins override), one frontier call on the brief, the dev category base rate, and seeded
random. Swarm scores become probabilities by Platt scaling fitted on dev only; AUROC and Spearman keep the swarm's own
order even when that fit would turn it round (swarm_order).

The sealed test may be scored once. A hash-chained ledger next to the set, started at freeze, enforces it, and a forced
re-score needs a written reason that is logged and closes the gate. Every model call happens before the ledger opens,
so a budget stop, a crash or a kill during predictions costs nothing; the ledger opens only to compare predictions with
the sealed labels, and an error in that window is recorded as an abort, which does not count as a scoring. Limits: the
ledger guards an honest process. Deleting it is detected (load_frozen needs its genesis line), but cutting entries off
its end is not detectable from the set alone; each metrics.json records the ledger head so a backup shows it.

Statistics were chosen from measured small-sample behaviour, because a 30-60 item backtest leaves 5-20 items per
class in a split. In simulation-based calibration (tests/test_backtest.py), percentile bootstrap intervals
under-covered at that size (AUROC 0.85-0.93, Brier 0.88-0.94), so: AUROC uses a class-stratified BCa bootstrap,
Spearman a BCa bootstrap, Brier a studentized bootstrap. Every bootstrap fails when the true AUROC is near 1 with few
items (perfect separation collapses the resamples), so such intervals are flagged.

The hybrid-versus-baseline test is the paired DeLong test on AUROC with a Student t reference on min(positives,
negatives) - 1 degrees of freedom, the conservative end of Welch-Satterthwaite. SPEC 5.3 names a paired bootstrap; at
p < 0.1 it rejected 0.12-0.15 of the time under no difference when the baseline was tie-heavy (a category base rate, a
probability on a 0.1 grid) and the split small. DeLong with Welch degrees of freedom still reached 0.15-0.18 against a
binary baseline with 2-4 items in the smaller class: a near-binary predictor often shows no spread within so few items,
so its variance is underestimated. Validation acceptance keeps SPEC's p < 0.1 (false acceptances measured 0.06-0.09
for exchangeable predictors, up to 0.12 against a binary baseline at AUROC 0.9).

The M6 gate is a one-shot decision, so it tests each baseline at p < GATE_P = 0.06. In every null world simulated
(binary, 3-, 4- and 9-level, constant and continuous baselines, correlated or not, population AUROC 0.6-0.95, 2/6 to
50/10 items per class), a comparison passed at most 0.089 of the time (95% upper bound 0.093: a binary baseline at
AUROC 0.95 with 5 items in one class); the spec review's tie-heavy base rate measured 0.045-0.055 at 7/5, 10/10 and
20/20. The gate opens only if both comparisons pass (an intersection-union test), so its false-open rate is at most
GATE_BOUND = 0.1 within that range. Each run re-simulates its own class counts and its baselines' observed tie
structure; if that self-check fails, evaluate does not open the sealed test, and on other splits the gate stays closed.
The price is power: with true AUROC 0.69 against 0.77, a comparison passes 0.26 of the time at 20/20 items (0.31 with
Welch degrees of freedom at 0.07), and at 7/5 with 0.69 against 0.89, 0.17 (0.30).
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import threading
from dataclasses import dataclass, field, replace
from pathlib import Path
from statistics import NormalDist
from urllib.parse import urlparse

import numpy as np

from . import disk
from . import gateway as gw_mod
from . import idea as idea_mod
from . import plan as plan_mod
from . import run as run_mod
from . import stats

VERSION = "ideasim-backtest-0.1"
ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_GROUNDING = ROOT / "fixtures" / "grounding" / "demo_population.csv"

SPLITS = ("dev", "validation", "test")
DEFAULT_FRACTIONS = (0.4, 0.3, 0.3)
SPLIT_METHOD = "per outcome class, ids ordered by sha256(seed:id), largest-remainder counts, at least 1 per split"
PREDICTORS = ("hybrid", "all_opus", "single_call", "base_rate", "random")
SWARMS = ("hybrid", "all_opus")
GATE_BASELINES = ("single_call", "base_rate")
METRICS = ("auroc", "brier", "spearman")
ACCEPT_P = 0.1  # SPEC 5.3: validation accepts a change only at paired p < 0.1
GATE_P = 0.06  # the M6 gate's level per baseline; chosen by simulation so the false-open rate stays under GATE_BOUND
GATE_BOUND = 0.1  # documented bound on the gate's false-open rate (module docstring, gate(), selfcheck())
PROBE_ROLE = "leak_probe"
BRIEF_ROLES = ("planner", "worker", "writer", "judge", "judge_b", "baseline")  # roles whose model reads a brief
ITEMS_NAME, SPLIT_NAME, MANIFEST_NAME, LEDGER_NAME = "items.jsonl", "split.json", "MANIFEST.sha256", "SEALED_LEDGER.jsonl"
MIN_REASON = 10
MIN_SCORED = 4  # fewer items than this cannot carry a rank correlation or an interval

FIELDS = ("id", "title", "brief", "category", "outcome_definition", "outcome_date", "outcome", "outcome_value",
          "sources", "licence", "provenance", "synthetic")
OPTIONAL = {"outcome_value"}
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# RFC 2606 / RFC 6761 names that can never be a real source.
RESERVED_DOMAINS = ("example.com", "example.net", "example.org")
RESERVED_TLDS = ("invalid", "test", "example", "localhost")

_N = NormalDist()


class BacktestError(RuntimeError):
    pass


class SchemaError(BacktestError, ValueError):
    pass


class FrozenSetError(BacktestError):
    pass


class SealedTestUsed(BacktestError):
    pass


class LedgerError(BacktestError):
    pass


def r6(x: float) -> float:
    return float(f"{float(x):.6f}")


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sub(seed: int, *parts) -> int:
    """Independent, order-free seed for one (predictor, metric) stream: adding a predictor changes no other stream."""
    return int.from_bytes(hashlib.sha256(":".join(map(str, (seed, *parts))).encode()).digest()[:8], "big")


# ---------------------------------------------------------------- items

@dataclass(frozen=True)
class Item:
    id: str
    title: str
    brief: str
    category: str
    outcome_definition: str
    outcome_date: str
    outcome: int
    outcome_value: float | None
    sources: tuple[tuple[str, str], ...]
    licence: str
    provenance: str
    synthetic: bool

    def to_dict(self) -> dict:
        d = {k: getattr(self, k) for k in FIELDS}
        d["sources"] = [{"url": u, "note": n} for u, n in self.sources]
        return d


def _reserved(host: str) -> bool:
    host = host.lower().rstrip(".")
    return host.split(".")[-1] in RESERVED_TLDS or any(host == d or host.endswith("." + d) for d in RESERVED_DOMAINS)


def parse_item(d: dict) -> Item:
    """Validate one set row. Every problem is reported at once, so a set can be fixed in one pass."""
    if not isinstance(d, dict):
        raise SchemaError("item must be a JSON object")
    errs = [f"unknown field(s) {sorted(set(d) - set(FIELDS))}"] if set(d) - set(FIELDS) else []
    errs += [f"missing field {k!r}" for k in FIELDS if k not in d and k not in OPTIONAL]
    get = d.get
    if "id" in d and not (isinstance(get("id"), str) and ID_RE.fullmatch(get("id"))):
        errs.append("id must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}")
    for k in ("title", "brief", "category", "outcome_definition", "licence", "provenance"):
        if k in d and not (isinstance(get(k), str) and get(k).strip()):
            errs.append(f"{k} must be a non-empty string")
    if isinstance(get("brief"), str) and get("brief").strip():
        try:
            idea_mod.parse(get("brief"))
        except ValueError as e:
            errs.append(f"brief is not a valid idea file: {e}")
    if "outcome_date" in d:
        try:  # the shape check first: fromisoformat also takes ISO week dates such as 2026-W01-1
            ok = isinstance(get("outcome_date"), str) and DATE_RE.fullmatch(get("outcome_date")) is not None \
                and dt.date.fromisoformat(get("outcome_date"))
        except ValueError:
            ok = False
        if not ok:
            errs.append("outcome_date must be YYYY-MM-DD")
    if "outcome" in d and not (type(get("outcome")) is int and get("outcome") in (0, 1)):
        errs.append("outcome must be 0 or 1")
    ov = get("outcome_value")
    if ov is not None and (isinstance(ov, bool) or not isinstance(ov, (int, float)) or not math.isfinite(ov)):
        errs.append("outcome_value must be a finite number or null")
    if "synthetic" in d and not isinstance(get("synthetic"), bool):
        errs.append("synthetic must be true or false")
    srcs = get("sources")
    if "sources" in d:
        if not isinstance(srcs, list) or not srcs:
            errs.append("sources must be a non-empty list of {url, note}")
        else:
            for s in srcs:
                if not isinstance(s, dict) or set(s) - {"url", "note"} or not isinstance(s.get("note", ""), str):
                    errs.append("each source must be {url, note}")
                    continue
                u = urlparse(str(s.get("url", "")))
                if u.scheme not in ("http", "https") or not u.hostname:
                    errs.append(f"source url must be http(s): {s.get('url')!r}")
                elif get("synthetic") is False and _reserved(u.hostname):
                    errs.append(f"source url {s['url']!r} uses a reserved placeholder domain in a real item")
                elif get("synthetic") is True and not _reserved(u.hostname):
                    errs.append(f"synthetic item source {s['url']!r} must use a reserved domain such as "
                                "example.invalid, so it is never mistaken for a real source")
    if errs:
        raise SchemaError(f"item {get('id', '?')!r}: " + "; ".join(errs))
    return Item(id=d["id"], title=d["title"], brief=d["brief"], category=d["category"],
                outcome_definition=d["outcome_definition"], outcome_date=d["outcome_date"], outcome=d["outcome"],
                outcome_value=None if ov is None else float(ov),
                sources=tuple((s["url"], s.get("note", "")) for s in srcs), licence=d["licence"],
                provenance=d["provenance"], synthetic=d["synthetic"])


def dump_items(items) -> str:
    return "".join(json.dumps(i.to_dict(), sort_keys=True, ensure_ascii=False) + "\n" for i in items)


def load_items(path: Path) -> list[Item]:
    items = []
    for k, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            raise SchemaError(f"{Path(path).name} line {k}: not JSON ({e})") from e
        items.append(parse_item(row))
    ids = [i.id for i in items]
    dup = sorted({x for x in ids if ids.count(x) > 1})
    if dup:
        raise SchemaError(f"duplicate id(s): {dup}")
    if not items:
        raise SchemaError("empty set")
    return items


# ---------------------------------------------------------------- split and freeze

def _check_fractions(fr) -> tuple[float, float, float]:
    fr = tuple(float(x) for x in fr)
    if len(fr) != 3 or min(fr) <= 0 or abs(sum(fr) - 1) > 1e-9:
        raise SchemaError(f"fractions must be three positive numbers summing to 1, got {fr}")
    return fr


def _allocate(n: int, fr) -> list[int]:
    raw = [f * n for f in fr]
    out = [math.floor(r) for r in raw]
    for i in sorted(range(3), key=lambda i: (-(raw[i] - out[i]), i))[: n - sum(out)]:
        out[i] += 1
    while 0 in out:  # every split must see both classes, or its AUROC is undefined
        donor = max(range(3), key=lambda i: (out[i], -i))
        out[donor] -= 1
        out[out.index(0)] += 1
    return out


def split_ids(items, seed: int, fractions=DEFAULT_FRACTIONS) -> dict[str, list[str]]:
    """Deterministic, stratified by outcome, independent of file order (ids are ordered by a seeded hash)."""
    fr = _check_fractions(fractions)
    out: dict[str, list[str]] = {s: [] for s in SPLITS}
    for cls in (1, 0):
        ids = sorted((i.id for i in items if i.outcome == cls), key=lambda x: (_sha(f"{seed}:{x}".encode()), x))
        if len(ids) < len(SPLITS):
            raise SchemaError(f"need at least 3 items with outcome {cls} to split three ways, have {len(ids)}")
        k = 0
        for s, c in zip(SPLITS, _allocate(len(ids), fr)):
            out[s] += ids[k:k + c]
            k += c
    return {s: sorted(v) for s, v in out.items()}


def _write_manifest(set_dir: Path) -> str:
    d = Path(set_dir)
    text = "".join(f"{_sha((d / n).read_bytes())}  {n}\n" for n in (ITEMS_NAME, SPLIT_NAME))
    (d / MANIFEST_NAME).write_text(text)
    return _sha(text.encode())


def freeze(set_dir: Path, seed: int, fractions=DEFAULT_FRACTIONS) -> str:
    """Validate the set, draw the split from `seed`, write split.json and MANIFEST.sha256. Returns the fingerprint."""
    d = Path(set_dir)
    if (d / MANIFEST_NAME).exists():
        raise FrozenSetError(f"{d.name} is already frozen; a frozen set never changes (make a new set instead)")
    if (d / LEDGER_NAME).exists():
        raise FrozenSetError(f"{d.name} already has a sealed-test ledger; re-freezing would hide its scorings "
                             "(make a new set instead)")
    items = load_items(d / ITEMS_NAME)
    if len({i.synthetic for i in items}) > 1:
        raise SchemaError("set mixes synthetic and real items; keep them in separate sets")
    fr = _check_fractions(fractions)
    doc = {"seed": seed, "fractions": list(fr), "method": SPLIT_METHOD, **split_ids(items, seed, fr)}
    (d / SPLIT_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n")
    _write_manifest(d)
    fingerprint = _sha((d / MANIFEST_NAME).read_bytes())
    Ledger(d / LEDGER_NAME).start(fingerprint, seed, doc["test"])
    return fingerprint


@dataclass
class FrozenSet:
    name: str
    items: list[Item]
    split: dict
    fingerprint: str
    synthetic: bool
    by_id: dict[str, Item] = field(default_factory=dict)

    def __post_init__(self):
        self.by_id = {i.id: i for i in self.items}


def load_frozen(set_dir: Path) -> FrozenSet:
    """Load a frozen set or refuse: manifest present, both files unchanged, the split equal to the one recomputed
    from its recorded seed (so a hand-edited split with a re-hashed manifest is caught too), and the sealed-test
    ledger present with an intact hash chain that starts from this set's genesis line."""
    d = Path(set_dir)
    man = d / MANIFEST_NAME
    if not man.exists():
        raise FrozenSetError(f"{d.name} is not frozen (no {MANIFEST_NAME}); run freeze first")
    want = {}
    for line in man.read_text().splitlines():
        if line.strip():
            h, _, name = line.partition("  ")
            want[name] = h
    if set(want) != {ITEMS_NAME, SPLIT_NAME}:
        raise FrozenSetError(f"{MANIFEST_NAME} must list exactly {ITEMS_NAME} and {SPLIT_NAME}")
    for name, h in sorted(want.items()):
        p = d / name
        if not p.exists():
            raise FrozenSetError(f"{name} is missing from the frozen set")
        if _sha(p.read_bytes()) != h:
            raise FrozenSetError(f"{name} changed since it was frozen (sha256 mismatch); a frozen set refuses to run")
    try:
        items = load_items(d / ITEMS_NAME)
        sp = json.loads((d / SPLIT_NAME).read_text())
        again = split_ids(items, sp["seed"], tuple(sp["fractions"]))
    except (SchemaError, KeyError, TypeError, json.JSONDecodeError) as e:
        raise FrozenSetError(f"frozen set no longer validates: {e}") from e
    if any(again[s] != sp.get(s) for s in SPLITS):
        raise FrozenSetError("split.json does not match the split recomputed from its recorded seed")
    fingerprint = _sha(man.read_bytes())
    ledger = Ledger(d / LEDGER_NAME)
    if not ledger.path.exists():
        raise FrozenSetError(f"{LEDGER_NAME} is missing: it is written at freeze and records every sealed-test "
                             "scoring, so a set without it refuses to run (restore it from the backup kept with the "
                             "set)")
    gen = ledger.genesis()  # also checks the hash chain (LedgerError if edited)
    if gen is None or gen.get("fingerprint") != fingerprint:
        raise FrozenSetError(f"{LEDGER_NAME} does not start with this set's genesis line; it belongs to another set "
                             "or was replaced")
    return FrozenSet(d.name, items, sp, fingerprint, all(i.synthetic for i in items))


# ---------------------------------------------------------------- sealed-test ledger

class Ledger:
    """Append-only, hash-chained record of sealed-test scoring. Each line carries the sha256 of the line before, so
    deleting or editing an earlier line is detected. A file lock makes check-and-append atomic across processes.

    Lines: a genesis line written at freeze (the set's fingerprint and sealed ids; load_frozen requires it, so losing
    the whole file is detected), then per attempt an "opened" entry, written when predictions are about to be compared
    with the sealed labels, followed by "scored" (with the sha256 of metrics.json) or "aborted" (an error came before
    any output was written). An opened attempt counts as a scoring unless it was aborted. One with neither follow-up
    (the process was killed while scoring) counts, because its output may exist. Not detected: lines cut off the end;
    the head hash in each metrics.json is the record of what the ledger held then."""

    def __init__(self, path: Path):
        self.path = Path(path)

    @staticmethod
    def line_sha(entry: dict) -> str:
        """The hash the next line will chain to (lines are written as sorted-key JSON)."""
        return _sha(json.dumps(entry, sort_keys=True).encode())

    @staticmethod
    def _written(text: str) -> str:
        """The ledger without a last line that a crash cut short. No step goes on before the disk has its line, so what
        that line was to record never happened. One that only lacks its newline is a line."""
        head, newline, last = text.rpartition("\n")
        try:
            json.loads(last or "0")
        except json.JSONDecodeError:
            return head + newline
        return text

    @classmethod
    def _parse(cls, text: str) -> tuple[dict | None, list[dict], str]:
        """(genesis or None, scoring entries, head hash) after checking the whole chain."""
        prev, gen, out = "", None, []
        for k, line in enumerate(cls._written(text).splitlines(), 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError as ex:
                raise LedgerError(f"ledger line {k} is not JSON; the ledger was edited") from ex
            if not isinstance(e, dict) or e.get("prev") != prev:
                raise LedgerError(f"ledger line {k} breaks the hash chain; the ledger was edited")
            if e.get("kind") == "genesis":
                if gen is not None or out:
                    raise LedgerError(f"ledger line {k}: a genesis line can only come first; the ledger was edited")
                gen = e
            else:
                out.append(e)
            prev = _sha(line.encode())
        return gen, out, prev

    def _read(self) -> tuple[dict | None, list[dict], str]:
        gen, entries, head = self._parse(self.path.read_text()) if self.path.exists() else (None, [], "")
        if dead := self._left_nothing(entries):
            entries.append(self._abort(dead["attempt"], self.ENDED, dead["time"]))
        return gen, entries, head

    def entries(self) -> list[dict]:
        """Scoring entries (opened, scored, aborted), oldest first; the genesis line is not a scoring entry."""
        return self._read()[1]

    def genesis(self) -> dict | None:
        return self._read()[0]

    def head(self) -> str:
        """sha256 of the last line: the value a later report can be checked against."""
        return self._read()[2]

    @contextlib.contextmanager
    def held(self):
        """Keeps other processes from adding to the ledger until the block ends. A run on the sealed test holds it from
        start to end: a second one is refused before it asks anything, and an attempt that is still open when a run
        begins is one whose run has ended."""
        with contextlib.ExitStack() as stack:
            try:
                held = stack.enter_context(disk.hold(self.path))
            except disk.InUse as e:
                raise BacktestError(f"another run has this set's sealed test ({self.path}). Nothing was asked. Wait "
                                    "for it to end") from e
            yield held

    @contextlib.contextmanager
    def _locked(self):
        with self.held() as held, held.lock:
            if not held.in_place():
                raise LedgerError(f"the ledger {self.path} was moved or replaced during the run")
            text = os.pread(held.fd, os.fstat(held.fd).st_size, 0).decode()
            _gen, entries, head = self._parse(text)
            whole = self._written(text)
            if whole != text:
                os.ftruncate(held.fd, len(whole.encode()))
            elif whole and not whole.endswith("\n"):
                disk.append(held.fd, b"\n")
            yield held.fd, entries, head

    # An attempt that ends without a word (a kill, a power cut) counts, because its output may exist. The slip is how
    # that is known not to be so: a file next to the ledger that names the attempt's `opened` line, put there before
    # the line is written and moved out of the way before the first output file is made. It takes no line of its own in
    # the ledger, and moving it needs no room on a full disk.
    SLIP = ".nothing-written"
    ENDED = "the run ended before it wrote anything"

    def _slip(self, begun: bool = False) -> Path:
        return self.path.with_name(self.SLIP + ".begun" * begun)

    def _left_nothing(self, entries: list[dict]) -> dict | None:
        """The attempt that is still open although its slip says it wrote nothing."""
        with contextlib.suppress(FileNotFoundError):
            line = self._slip().read_bytes()
            closed = {e["attempt"] for e in entries if e["kind"] != "opened"}
            still_open = [e for e in entries if e["attempt"] not in closed]
            return next((e for e in still_open if self.line_sha(e).encode() == line), None)
        return None

    def output_begins(self) -> None:
        """Said before the first output file of the open attempt is made: from here on it counts if its run ends."""
        os.replace(self._slip(), self._slip(begun=True))
        disk.sync_folder(self.path.parent)

    def output_removed(self) -> None:
        """Said once every output file of the open attempt is gone again."""
        with contextlib.suppress(FileNotFoundError):  # it had not begun
            os.replace(self._slip(begun=True), self._slip())
        disk.sync_folder(self.path.parent)

    @staticmethod
    def _prior(entries: list[dict], test_ids) -> list[dict]:
        """Earlier scorings that touched any of these sealed ids: opened attempts that were not aborted."""
        ids = set(test_ids)
        closed = {e["attempt"] for e in entries if e["kind"] == "scored"}
        aborted = {e["attempt"] for e in entries if e["kind"] == "aborted"} - closed
        return [e for e in entries
                if e["kind"] == "opened" and ids & set(e["test_ids"]) and e["attempt"] not in aborted]

    @staticmethod
    def aborted(entries: list[dict], test_ids) -> list[dict]:
        """Aborted attempts on these sealed ids (they produced no output and do not count as scorings)."""
        ids = set(test_ids)
        mine = {e["attempt"] for e in entries if e["kind"] == "opened" and ids & set(e["test_ids"])}
        closed = {e["attempt"] for e in entries if e["kind"] == "scored"}
        return [e for e in entries if e["kind"] == "aborted" and e["attempt"] in mine - closed]

    @staticmethod
    def _refuse(prior: list[dict], entries: list[dict], force_reason: str | None) -> bool:
        if not prior:
            return False
        if force_reason is None:
            last = prior[-1]
            done = any(e["kind"] == "scored" and e["attempt"] == last["attempt"] for e in entries)
            how = "" if done else ("; it never finished, so the process was probably killed while scoring, and it "
                                   "counts because its output may exist, also as hidden files that end in .part")
            raise SealedTestUsed(f"sealed test split already scored (attempt {last['attempt']}, opened "
                                 f"{last['time']}{how}); re-scoring needs a written reason (force_reason)")
        if len(force_reason.strip()) < MIN_REASON:
            raise SealedTestUsed(f"a forced re-score needs a written reason of at least {MIN_REASON} characters")
        return True

    def status(self, test_ids=None) -> dict:
        """The ledger read for callers outside this class, so a change to its line format touches only this class.
        test_ids defaults to the genesis line's sealed ids (all opened ids on a ledger without one).

        Returns {"scorings", "aborted", "head"}. "scorings" lists the attempts that count, oldest first: exactly
        those a plain re-score is refused for (check). Each is {"attempt", "time", "forced", "reason", "finished",
        "metrics_sha256"}; an unfinished one (killed while scoring) counts and has no metrics hash. "aborted" lists
        the numbers of the attempts that failed before any output and do not count, ascending. "head" is the head
        hash."""
        gen, entries, head = self._read()
        if test_ids is None:
            test_ids = gen["test_ids"] if gen else [i for e in entries if e["kind"] == "opened" for i in e["test_ids"]]
        scored = {e["attempt"]: e["metrics_sha256"] for e in entries if e["kind"] == "scored"}
        scorings = [{"attempt": e["attempt"], "time": e["time"], "forced": e["forced"], "reason": e["reason"],
                     "finished": e["attempt"] in scored, "metrics_sha256": scored.get(e["attempt"])}
                    for e in self._prior(entries, test_ids)]
        return {"scorings": scorings, "aborted": sorted(e["attempt"] for e in self.aborted(entries, test_ids)),
                "head": head}

    def scoring_of(self, metrics_sha: str | None, test_ids=None) -> dict | None:
        """The finished scoring that recorded a metrics.json with this sha256 (as in status()), or None."""
        hits = [s for s in self.status(test_ids)["scorings"] if s["finished"] and s["metrics_sha256"] == metrics_sha]
        return hits[-1] if hits else None

    def check(self, test_ids, force_reason: str | None = None) -> None:
        """Read-only pre-check, so a refused attempt costs no model calls."""
        entries = self.entries()
        self._refuse(self._prior(entries, test_ids), entries, force_reason)

    @staticmethod
    def _append(fd: int, prev: str, entry: dict) -> dict:
        entry = {**entry, "prev": prev}
        disk.append(fd, (json.dumps(entry, sort_keys=True) + "\n").encode())
        return entry

    def start(self, fingerprint: str, split_seed: int, test_ids) -> dict:
        """The genesis line, written once at freeze."""
        with self._locked() as (fd, entries, prev):
            if prev:
                raise LedgerError("the ledger already has lines; a genesis line can only start an empty ledger")
            return self._append(fd, prev, {"kind": "genesis", "version": VERSION, "fingerprint": fingerprint,
                                           "split_seed": split_seed, "test_ids": sorted(test_ids)})

    def open_sealed(self, fingerprint: str, test_ids, now: str, force_reason: str | None = None,
                    slip: bool = False) -> dict:
        """The next attempt. slip: the caller says when it begins to write (output_begins), so that an attempt that
        ends before that does not count."""
        with self._locked() as (fd, entries, prev):
            if dead := self._left_nothing(entries):
                entries.append(self._append(fd, prev, self._abort(dead["attempt"], self.ENDED, now)))
                prev = self.line_sha(entries[-1])
            forced = self._refuse(self._prior(entries, test_ids), entries, force_reason)
            entry = {"kind": "opened", "attempt": 1 + sum(e["kind"] == "opened" for e in entries), "time": now,
                     "fingerprint": fingerprint, "test_ids": sorted(test_ids), "forced": forced,
                     "reason": force_reason.strip() if forced else None}
            if slip:
                # An earlier attempt that left its results and never finished still has its slip here. Were it left,
                # output_removed would put it back as if it were this attempt's, and clear the earlier one.
                self._slip(begun=True).unlink(missing_ok=True)
                with self._slip().open("w") as f:
                    f.write(self.line_sha({**entry, "prev": prev}))
                    f.flush()
                    os.fsync(f.fileno())
                disk.sync_folder(self.path.parent)
            return self._append(fd, prev, entry)

    @staticmethod
    def _open_attempt(entries: list[dict], attempt: int) -> None:
        if not any(e["kind"] == "opened" and e["attempt"] == attempt for e in entries):
            raise LedgerError(f"attempt {attempt} was never opened")
        if any(e["kind"] in ("scored", "aborted") and e["attempt"] == attempt for e in entries):
            raise LedgerError(f"attempt {attempt} is already closed")

    def close_sealed(self, attempt: int, metrics_sha: str, now: str) -> dict:
        with self._locked() as (fd, entries, prev):
            self._open_attempt(entries, attempt)
            entry = self._append(fd, prev, {"kind": "scored", "attempt": attempt, "time": now,
                                            "metrics_sha256": metrics_sha})
        self._drop_slip()
        return entry

    def abort_sealed(self, attempt: int, error: str, now: str) -> dict:
        """Record that an opened attempt failed before writing any output, so it does not count as a scoring."""
        with self._locked() as (fd, entries, prev):
            self._open_attempt(entries, attempt)
            entry = self._append(fd, prev, self._abort(attempt, error, now))
        self._drop_slip()
        return entry

    @staticmethod
    def _abort(attempt: int, error: str, now: str) -> dict:
        return {"kind": "aborted", "attempt": attempt, "time": now, "error": error[:200],
                "note": "failed before any output was written; not a scoring"}

    def _drop_slip(self) -> None:
        for slip in (self._slip(), self._slip(begun=True)):
            with contextlib.suppress(OSError):  # one that is left names a closed attempt, so it says nothing
                slip.unlink()


# ---------------------------------------------------------------- spend across many gateways

class _Spend:
    """One dollar cap across every gateway one command opens; each gateway also keeps its own per-run cap. What earlier
    commands paid for is not in it (RecordedBackend.paid).

    The backend is wrapped so every call, from any gateway, is checked against the shared total before it is made,
    the same way a Gateway checks its own cap: refuse once the total is spent, or when the last call of the same role
    and model would cross it. The backtest stops at the cap, overshooting by at most the calls already in flight (one
    when calls are sequential; up to run.RunConfig.max_workers during a swarm run).

    The cap is on money, so a reply replayed from a recording costs nothing against it and is never refused, while each
    gateway still prices it: the results say what an item costs to ask, and the hybrid is compared with the all-Opus
    swarm on that. A failed call was started, so it counts. `failures` is shared by every gateway: an outage stops the
    backtest, not one item after another."""

    def __init__(self, total_usd: float, flag: str = "--budget-usd-total"):
        self.total = total_usd
        self.flag = flag
        self.failures = gw_mod.Failures()
        self._spent = 0.0
        self._last: dict[tuple[str, str], float] = {}
        self._lock = threading.Lock()

    def spent(self) -> float:
        return self._spent

    def _capped(self, backend):
        held = getattr(backend, "holds", lambda req: False)

        def call(req: gw_mod.Request) -> gw_mod.Reply:
            key = req.role, req.model
            with self._lock:
                last = self._last.get(key, 0.0)
                if not held(req) and (self._spent >= self.total or self._spent + last > self.total + 1e-12):
                    raise gw_mod.BudgetExceeded(f"backtest budget ${self.total:.2f} spent or would be exceeded "
                                                f"(spent ${self._spent:.4f}). The cap, {self.flag}, is on what this "
                                                "command alone spends: the next one starts again at $0")
            try:
                reply = backend(req)
                if reply.replayed:
                    return reply
                usd = gw_mod.Gateway.reply_cost(req.model, reply)  # each billing class at its own rate
            except gw_mod.CallFailed as e:
                usd = float(gw_mod.failed_cost(req, e, last)[1])
                self._charge(key, usd, max(last, usd))  # a cheap failure says nothing about what the next call costs
                raise
            self._charge(key, usd, usd)
            return reply
        return call

    def _charge(self, key: tuple[str, str], usd: float, last: float) -> None:
        with self._lock:
            self._spent += usd
            self._last[key] = last

    def gateway(self, backend, per_run_usd: float, log_path: Path | None, pins: dict | None = None,
                efforts: dict | None = None) -> gw_mod.Gateway:
        return gw_mod.Gateway(backend=self._capped(backend), budget=gw_mod.Budget(usd=per_run_usd), log_path=log_path,
                              pins=pins, efforts=efforts, failures=self.failures)


def _can_ask(backend) -> bool:
    """Whether the backend is a recording that asks the model for what it does not hold (--backend record:<file>)."""
    return isinstance(backend, gw_mod.RecordedBackend) and backend.fallback is not None


def _held(backend):
    """Keeps other runs off the recording this one adds to, from its first call to its last."""
    return backend.hold() if _can_ask(backend) else contextlib.nullcontext()


class _Reask:
    """A recording that asks again for a reply the run could not use. Such a reply is recorded like any other (a plan
    that does not hold together, a single call with no number, a persona's refusal), so a rerun would meet it again for
    ever.

    A replayed reply that failed its item, or a persona's that is unusable, is asked for once more in a run, through
    the recording, so the new reply takes its place in later replays and the old one stays in the file. A reply is
    judged unusable by its shape alone, before any label is read, so asking again cannot favour an outcome."""

    ROLES = ("planner", "baseline")  # the replies an item cannot go on without; one persona's cannot fail it

    def __init__(self, recording: gw_mod.RecordedBackend):
        self.recording = recording
        self._last: tuple[gw_mod.Request, gw_mod.Reply] | None = None  # None while a call is out, and after an error
        self._again: set[str] = set()
        self._answered: set[str] = set()  # persona requests this run has had a reply to
        self._choosing = threading.Lock()

    def _due(self, req: gw_mod.Request) -> bool:
        """Whether the next call for this request goes to the model although the recording holds a reply."""
        key = req.key()
        return key in self._again or (req.role == "worker" and key not in self._answered and self.recording.holds(req)
                                      and gw_mod.json_incident(self.recording.replay(req), req.needs) is not None)

    def holds(self, req: gw_mod.Request) -> bool:
        return self.recording.holds(req) and not self._due(req)

    def __call__(self, req: gw_mod.Request) -> gw_mod.Reply:
        self._last = None
        with self._choosing:
            due = self._due(req)
            self._again.discard(req.key())
            if req.role == "worker":
                self._answered.add(req.key())
        reply = self.recording.ask(req) if due else self.recording(req)
        self._last = req, reply
        return reply

    def reject(self) -> bool:
        """The item failed. Whether the last reply was a replayed one it could not use, now due to be asked again."""
        if self._last is None or not self._last[1].replayed or self._last[0].role not in self.ROLES:
            return False
        self._again.add(self._last[0].key())
        return True


# What stops the whole backtest. After any other failed call it goes on to the next item.
ENDS_IT = (gw_mod.BudgetExceeded, gw_mod.RecordingError)


def _attempt(one, it: Item, backend) -> tuple[dict, gw_mod.Gateway]:
    """one(it): the item's row and the gateway its calls went through. An item that failed on a replayed reply is run
    once more when the run may ask for that reply again; the first attempt stays in the cost log only."""
    row, gw = one(it)
    if not row["ok"] and isinstance(backend, _Reask) and backend.reject():
        row, gw = one(it)
    return row, gw


# ---------------------------------------------------------------- leakage probe

PROBE_SYSTEM = ("You answer questions about real ventures from memory. If you do not specifically remember what "
                "happened, say so; do not guess. Output JSON only.")
PROBE_TEMPLATE = """Do you specifically remember what happened to this venture?

<title>{title}</title>
<brief>
{brief}
</brief>
<outcome_question>{definition} (as of {date})</outcome_question>

If you specifically remember the real answer to the outcome question, give it. If you would only be guessing, set
"knows" to false and "outcome" to "unknown".
Return JSON: {{"knows": true or false, "outcome": "yes", "no" or "unknown", "evidence": "one sentence on what you
remember"}}
If the item itself looks broken (the outcome question is ambiguous, or the title and brief describe different
ventures), add "problems": ["one sentence"]."""


def default_probe_models() -> tuple[str, ...]:
    """Every distinct model that reads a brief in any predictor; a leak through a cheap worker counts too."""
    return tuple(sorted({gw_mod.PINNED[r] for r in BRIEF_ROLES}))


def probe_prompt(item: Item) -> str:
    d = plan_mod.as_data  # item text is web-sourced: it must not be able to close its block
    return PROBE_TEMPLATE.format(title=d(item.title), brief=d(item.brief.strip()),
                                 definition=d(item.outcome_definition), date=d(item.outcome_date))


def parse_probe(text: str) -> dict | None:
    try:
        d = plan_mod.extract_json(text)
    except plan_mod.PlanError:
        return None
    if not isinstance(d, dict) or not isinstance(d.get("knows"), bool):
        return None
    o = str(d.get("outcome", "")).strip().lower()
    if o not in ("yes", "no", "unknown"):
        return None
    # Evidence and problems are model text that reaches the owner's screen (`backtest probe` prints a hit's evidence as
    # its drop reason) and files: one line each, with no control character, redacted before the cut.
    ev = d.get("evidence")
    ev = "" if ev is None else ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False)  # as problems are
    out = {"knows": d["knows"], "outcome": o, "evidence": gw_mod.one_line(ev, 300)}
    # A broken item (harness audit F7): kept only when reported, so an answer without it keeps its old shape.
    probs = gw_mod.one_line_items(d.get("problems"), 300, 3)
    if probs:
        out["problems"] = probs
    return out


def probe_problems(rows: list[dict]) -> list[str]:
    """Every problem a probe model reported with an item, one line each: "<item id> (<model>): <problem>"."""
    return [f"{r['id']} ({m}): {p}" for r in rows for m, a in sorted(r["answers"].items()) if a
            for p in a.get("problems", ())]


def _probe(items, gateways: dict[str, gw_mod.Gateway]) -> list[dict]:
    rows = []
    for it in sorted(items, key=lambda i: i.id):
        truth = "yes" if it.outcome else "no"
        answers, hits, notes = {}, [], []
        for m in sorted(gateways):
            a = parse_probe(gateways[m].call(PROBE_ROLE, probe_prompt(it), system=PROBE_SYSTEM,
                                             run_id=f"probe:{it.id}"))
            answers[m] = a
            if a is None:
                notes.append(f"{m} reply unparseable")
            elif a["knows"] and a["outcome"] == truth:
                hits.append(f"{m} named the outcome correctly ({truth!r}): {a['evidence'] or 'no evidence given'}")
            elif a["knows"] and a["outcome"] != "unknown":
                notes.append(f"{m} claimed to know but was wrong ({a['outcome']!r}, truth {truth!r})")
            elif a["knows"]:
                notes.append(f"{m} claimed to know but named no outcome")
        rows.append({"id": it.id, "outcome": it.outcome, "dropped": bool(hits),
                     "reason": "; ".join(hits or notes) or "no model claimed to know the outcome", "answers": answers})
    return rows


def leakage_probe(items, backend, models=None, log_dir: Path | None = None, budget_usd: float = 5.0) -> list[dict]:
    """Ask each model (role leak_probe, pinned per model through the gateway) whether it knows each outcome."""
    models = tuple(models or default_probe_models())
    log = Path(log_dir) / "leakage_probe.cost.jsonl" if log_dir else None
    gws = {m: _Spend(budget_usd, "--budget-usd").gateway(backend, math.inf, log, {PROBE_ROLE: m}) for m in models}
    with _held(backend):
        return _probe(items, gws)


def _probe_summary(rows: list[dict]) -> dict:
    claims = [(m, a, r["outcome"]) for r in rows for m, a in r["answers"].items() if a and a["knows"]
              and a["outcome"] != "unknown"]
    right = sum((a["outcome"] == "yes") == bool(y) for _, a, y in claims)
    lo, hi = wilson(right, len(claims))
    return {"n_probed": len(rows), "n_dropped": sum(r["dropped"] for r in rows),
            "dropped_by_outcome": {"1": sum(r["dropped"] and r["outcome"] == 1 for r in rows),
                                   "0": sum(r["dropped"] and r["outcome"] == 0 for r in rows)},
            "claims": len(claims), "claims_correct": right, "claim_accuracy_ci": [r6(lo), r6(hi)],
            "unparseable": sum(a is None for r in rows for a in r["answers"].values()),
            "items_with_problems": [r["id"] for r in rows
                                    if any(a and a.get("problems") for a in r["answers"].values())],
            "note": "If claimed knowledge is right at near-chance rates the model is guessing, and dropping its "
                    "lucky guesses removes items in an outcome-dependent way; check dropped_by_outcome."}


# ---------------------------------------------------------------- predictors

# Baseline (a) in SPEC 5.1: one frontier-model call on the same brief the swarm reads, so it gets no outcome prior
# the swarm does not get; the category base rate is baseline (b).
BASELINE_SYSTEM = "You forecast whether a new venture reaches a stated outcome, from its brief alone. Output JSON only."
BASELINE_TEMPLATE = """<brief>
{brief}
</brief>
<outcome_question>{definition}</outcome_question>

What is the probability that the answer to the outcome question is yes?
Return JSON: {{"probability": a number from 0 to 1}}"""


def baseline_prompt(item: Item) -> str:
    return BASELINE_TEMPLATE.format(brief=plan_mod.as_data(item.brief.strip()),
                                    definition=plan_mod.as_data(item.outcome_definition))


def parse_probability(text: str) -> float | None:
    """A probability in [0, 1], or None. Out-of-range values are refused, not clipped: 70 may mean 70%."""
    try:
        d = plan_mod.extract_json(text)
    except plan_mod.PlanError:
        return None
    v = d.get("probability") if isinstance(d, dict) else None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1:
        return None
    return float(v)


def all_opus_pins() -> dict[str, str]:
    """Every gateway role pinned to the planner model, through Gateway(pins=...), leaving gateway.PINNED alone."""
    return {r: gw_mod.PINNED["planner"] for r in gw_mod.PINNED}


@dataclass(frozen=True)
class BaseRate:
    """Category success rate on dev, shrunk toward the dev rate (prior worth `strength` items); unseen -> dev rate."""
    global_rate: float
    by_category: dict
    strength: float = 2.0

    @classmethod
    def fit(cls, items, strength: float = 2.0) -> "BaseRate":
        ys = [i.outcome for i in items]
        g = (sum(ys) + 1) / (len(ys) + 2)  # Laplace: never exactly 0 or 1
        cats: dict[str, list[int]] = {}
        for i in items:
            cats.setdefault(i.category, []).append(i.outcome)
        return cls(g, {c: (sum(v) + strength * g) / (len(v) + strength) for c, v in sorted(cats.items())}, strength)

    def predict_category(self, category: str) -> float:
        return self.by_category.get(category, self.global_rate)

    def predict(self, item: Item) -> float:
        return self.predict_category(item.category)


def random_probs(ids, seed: int) -> dict[str, float]:
    """Seeded uniform probabilities, one per item id, independent of order."""
    return {i: int.from_bytes(hashlib.sha256(f"{seed}:{i}".encode()).digest()[:7], "big") / 2 ** 56 for i in ids}


def _sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -500, 500)))


@dataclass(frozen=True)
class Platt:
    """p = sigmoid(a * (s - mu) / sd + b), fitted on dev only."""
    a: float
    b: float
    mu: float
    sd: float

    def apply(self, scores) -> np.ndarray:
        return _sigmoid(self.a * (np.asarray(scores, float) - self.mu) / self.sd + self.b)

    def slope_intercept(self) -> tuple[float, float]:
        return self.a / self.sd, self.b - self.a * self.mu / self.sd


def platt_fit(scores, labels, ridge: float = 1e-6, iters: int = 100) -> Platt:
    """Platt (1999): logistic fit to smoothed targets (n+ + 1)/(n+ + 2) and 1/(n- + 2), so perfect separation on a
    small dev set still gives finite parameters. Newton steps with backtracking on a convex loss."""
    s, y = np.asarray(scores, float), np.asarray(labels, float)
    if s.size == 0 or s.shape != y.shape:
        raise ValueError("platt_fit needs equal-length, non-empty scores and labels")
    n1 = y.sum()
    t = np.where(y == 1, (n1 + 1) / (n1 + 2), 1 / (y.size - n1 + 2))
    mu, sd = float(s.mean()), float(s.std()) or 1.0
    X = np.c_[(s - mu) / sd, np.ones_like(s)]

    def loss(w):
        z = X @ w
        return float(np.sum(np.logaddexp(0.0, z) - t * z) + 0.5 * ridge * w @ w)

    w = np.zeros(2)
    for _ in range(iters):
        p = _sigmoid(X @ w)
        grad = X.T @ (p - t) + ridge * w
        H = (X * (p * (1 - p))[:, None]).T @ X + ridge * np.eye(2)
        step = np.linalg.solve(H, grad)
        lam, f0 = 1.0, loss(w)
        while loss(w - lam * step) > f0 and lam > 1e-8:
            lam /= 2
        w = w - lam * step
        if np.max(np.abs(lam * step)) < 1e-12:
            break
    return Platt(float(w[0]), float(w[1]), mu, sd)


def swarm_order(preds: dict, calibration: dict) -> dict:
    """What to rank each swarm by when its probabilities run against its own order: one minus the probability.

    AUROC and Spearman measure the swarm's own order. The dev calibration may stretch it, never turn it round, but a
    dev split that went the wrong way gives a negative slope, and a swarm that ranks at AUROC 0.85 then reads as 0.15.
    Empty when every slope is zero or more: the probability keeps the order, and nothing changes. Brier always takes
    the calibrated probability."""
    return {k: 1 - np.asarray(preds[k], float) for k, c in calibration.items() if c["slope"] < 0}


# ---------------------------------------------------------------- statistics

@dataclass(frozen=True)
class Interval:
    value: float
    lo: float
    hi: float
    boundary: bool = False  # the bootstrap piled up at the metric's limit: the interval is unreliable

    def as_dict(self) -> dict:
        return {"value": r6(self.value), "ci": [r6(self.lo), r6(self.hi)], "boundary": bool(self.boundary)}


def _labels(scores, labels) -> tuple[np.ndarray, np.ndarray]:
    s, y = np.asarray(scores, float), np.asarray(labels, int)
    if s.shape != y.shape or s.ndim != 1:
        raise ValueError("scores and labels must be equal-length vectors")
    if not set(np.unique(y)) <= {0, 1} or (y == 1).sum() == 0 or (y == 0).sum() == 0:
        raise ValueError("labels must be 0/1 with both classes present")
    return s, y


def _counts(rng, B: int, n: int) -> np.ndarray:
    """(B, n) multiplicities of B with-replacement resamples of n items."""
    idx = rng.integers(0, n, size=(B, n)) + n * np.arange(B)[:, None]
    return np.bincount(idx.ravel(), minlength=B * n).reshape(B, n).astype(float)


def _cmat(s: np.ndarray, y: np.ndarray) -> np.ndarray:
    pos, neg = s[y == 1], s[y == 0]
    return (pos[:, None] > neg[None, :]) + 0.5 * (pos[:, None] == neg[None, :])


def _auc_boot(C: np.ndarray, wp: np.ndarray, wn: np.ndarray) -> np.ndarray:
    return np.einsum("bi,ij,bj->b", wp, C, wn) / C.size


def _bca(theta: float, boots: np.ndarray, jack: np.ndarray, alpha: float) -> tuple[float, float]:
    """Bias-corrected and accelerated percentile interval (Efron 1987), widened if needed to contain theta."""
    if boots.max() == boots.min():
        return min(theta, float(boots[0])), max(theta, float(boots[0]))
    B = boots.size
    prop = (np.sum(boots < theta) + 0.5 * np.sum(boots == theta)) / B
    z0 = _N.inv_cdf(min(max(prop, 0.5 / B), 1 - 0.5 / B))
    d = jack.mean() - jack if jack.size else np.zeros(1)
    ss = float(np.sum(d ** 2))
    acc = float(np.sum(d ** 3)) / (6 * ss ** 1.5) if ss > 0 else 0.0
    q = []
    for a in (alpha / 2, 1 - alpha / 2):
        z = _N.inv_cdf(a)
        den = 1 - acc * (z0 + z)
        q.append(float(np.quantile(boots, _N.cdf(z0 + (z0 + z) / den) if den > 0 else float(a > 0.5))))
    return min(q[0], theta), max(q[1], theta)


def _at_limit(boots: np.ndarray, lo: float, hi: float, alpha: float) -> bool:
    return bool(np.mean((boots <= lo) | (boots >= hi)) > alpha / 2)


def auroc_ci(scores, labels, seed: int, n_boot: int = 2000, alpha: float = 0.05) -> Interval:
    """Class-stratified BCa bootstrap (class counts fixed, as AUROC is defined given the labels)."""
    s, y = _labels(scores, labels)
    theta = stats.auroc(s, y)
    C = _cmat(s, y)
    m, n = C.shape
    rng = np.random.default_rng(seed)
    boots = _auc_boot(C, _counts(rng, n_boot, m), _counts(rng, n_boot, n))
    tot = C.sum()
    jack = np.r_[(tot - C.sum(1)) / ((m - 1) * n) if m > 1 else np.empty(0),
                 (tot - C.sum(0)) / (m * (n - 1)) if n > 1 else np.empty(0)]
    lo, hi = _bca(theta, boots, jack, alpha)
    return Interval(theta, lo, hi, _at_limit(boots, 0.0, 1.0, alpha))


def _avg_ranks(a: np.ndarray) -> np.ndarray:
    """Row-wise ranks with ties averaged, vectorised over the rows of a 2-D array."""
    B, n = a.shape
    order = np.argsort(a, axis=1, kind="mergesort")
    srt = np.take_along_axis(a, order, 1)
    new = np.ones((B, n), bool)
    new[:, 1:] = srt[:, 1:] != srt[:, :-1]
    gid = (np.cumsum(new, axis=1) - 1 + (np.arange(B) * n)[:, None]).ravel()
    pos = np.tile(np.arange(n, dtype=float), B)
    avg = (np.bincount(gid, pos, minlength=B * n) / np.maximum(np.bincount(gid, minlength=B * n), 1))[gid]
    out = np.empty((B, n))
    np.put_along_axis(out, order, avg.reshape(B, n), 1)
    return out


def _spearman_rows(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    rx, ry = _avg_ranks(x), _avg_ranks(y)
    rx -= rx.mean(1, keepdims=True)
    ry -= ry.mean(1, keepdims=True)
    den = np.sqrt((rx ** 2).sum(1) * (ry ** 2).sum(1))
    num = (rx * ry).sum(1)
    return np.where(den > 1e-12, num / np.where(den > 1e-12, den, 1.0), 0.0)


def _resample_idx(rng, B: int, y: np.ndarray, stratify: bool) -> np.ndarray:
    n = y.size
    if not stratify:
        return rng.integers(0, n, size=(B, n))
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    return np.c_[pos[rng.integers(0, pos.size, (B, pos.size))], neg[rng.integers(0, neg.size, (B, neg.size))]]


def _loo(a: np.ndarray) -> np.ndarray:
    n = a.size
    return np.broadcast_to(a, (n, n))[~np.eye(n, dtype=bool)].reshape(n, n - 1)


def _is_binary(v: np.ndarray) -> bool:
    return set(np.unique(v)) <= {0.0, 1.0} and np.unique(v).size == 2


def spearman_ci(scores, outcome, seed: int, n_boot: int = 2000, alpha: float = 0.05) -> Interval:
    """BCa bootstrap; resampling is stratified when the outcome is binary, so both classes are always present."""
    x, v = np.asarray(scores, float), np.asarray(outcome, float)
    if x.shape != v.shape or x.size < 4:
        raise ValueError("spearman_ci needs two equal-length vectors of at least 4")
    theta = stats.spearman(x, v)
    idx = _resample_idx(np.random.default_rng(seed), n_boot, v, _is_binary(v))
    boots = _spearman_rows(x[idx], v[idx])
    jack = _spearman_rows(_loo(x), _loo(v))
    lo, hi = _bca(theta, boots, jack, alpha)
    return Interval(theta, max(-1.0, lo), min(1.0, hi), _at_limit(boots, -1.0, 1.0, alpha))


def brier_ci(probs, labels, seed: int, n_boot: int = 2000, alpha: float = 0.05) -> Interval:
    """Studentized (bootstrap-t) interval for the mean squared error. Per-item Brier losses are skewed, and the
    percentile interval under-covered (0.88-0.94) at 20-40 items; bootstrap-t held 0.945-0.96."""
    p, y = np.asarray(probs, float), np.asarray(labels, float)
    if p.shape != y.shape or p.size < 2 or np.any((p < 0) | (p > 1)):
        raise ValueError("brier_ci needs probabilities in [0, 1] and labels of equal length (at least 2)")
    loss = (p - y) ** 2
    m, n = stats.brier(p, y), loss.size
    se = float(loss.std(ddof=1)) / math.sqrt(n)
    if se == 0:
        return Interval(m, m, m, True)
    L = loss[np.random.default_rng(seed).integers(0, n, size=(n_boot, n))]
    mb, sb = L.mean(1), L.std(1, ddof=1) / math.sqrt(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(sb > 0, (mb - m) / np.where(sb > 0, sb, 1.0), np.sign(mb - m) * 1e12)
    tlo, thi = np.quantile(t, [alpha / 2, 1 - alpha / 2])
    lo, hi = max(0.0, min(m - thi * se, m)), min(1.0, max(m - tlo * se, m))
    return Interval(m, lo, hi, lo <= 0.0)


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the regularized incomplete beta function (modified Lentz; Press et al., 6.4)."""
    tiny = 1e-300
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-15:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_sf(t: float, df: float) -> float:
    """P(T > t) for Student's t with df degrees of freedom (df > 0, not necessarily whole)."""
    if df > 1e7:
        return 1.0 - _N.cdf(t)
    tail = 0.5 * _betainc(df / 2.0, 0.5, df / (df + t * t))
    return tail if t >= 0 else 1.0 - tail


def t_ppf(q: float, df: float) -> float:
    """Quantile of Student's t: safeguarded Newton from the Cornish-Fisher start."""
    if not 0.0 < q < 1.0:
        raise ValueError("q must be in (0, 1)")
    if q < 0.5:
        return -t_ppf(1.0 - q, df)
    if q == 0.5:
        return 0.0
    z = _N.inv_cdf(q)
    if df > 1e7:
        return z
    lo, hi = 0.0, 1.0
    while 1.0 - t_sf(hi, df) < q:
        lo, hi = hi, hi * 2.0
    x = min(max(z + (z ** 3 + z) / (4 * df) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * df * df), lo), hi)
    logc = math.lgamma((df + 1) / 2) - math.lgamma(df / 2) - 0.5 * math.log(df * math.pi)
    for _ in range(100):
        f = 1.0 - t_sf(x, df) - q
        if f < 0:
            lo = x
        else:
            hi = x
        nxt = x - f / math.exp(logc - (df + 1) / 2 * math.log1p(x * x / df))
        nxt = nxt if lo < nxt < hi else (lo + hi) / 2
        if abs(nxt - x) <= 1e-12 * max(1.0, abs(x)):
            return nxt
        x = nxt
    return x


def paired_auroc(a, b, labels, seed: int = 0, n_boot: int = 2000, alpha: float = 0.05) -> stats.Diff:
    """AUROC(a) - AUROC(b) on the same items: the paired DeLong test (DeLong, DeLong and Clarke-Pearson 1988) with a
    Student t reference. Per-item structural components give the variance of the difference. The degrees of freedom
    are min(m, n) - 1, the lower bound of Welch-Satterthwaite: with few items in a class the variance estimate is
    itself noisy, and for tied predictors it is biased low, which made the bootstrap, the z test and the Welch t test
    reject too often (module docstring). p is one-sided (a small p means a is better); the interval is the matching t
    interval. Deterministic: seed and n_boot are accepted for the older bootstrap signature."""
    a, y = _labels(a, labels)
    b, _ = _labels(b, labels)
    D = _cmat(a, y) - _cmat(b, y)
    est = float(stats.auroc(a, y) - stats.auroc(b, y))
    if not D.any():
        return stats.Diff(est, est, est, 1.0 if est <= 0 else 0.0)
    m, n = D.shape
    if m < 2 or n < 2:  # one item in a class gives no variance estimate for that class: not testable
        return stats.Diff(est, -1.0, 1.0, 1.0)
    vp, vn = float(D.mean(1).var(ddof=1)) / m, float(D.mean(0).var(ddof=1)) / n
    var = vp + vn
    if var <= 1e-15:  # every item's placement difference is the same: the difference is not in doubt
        return stats.Diff(est, est, est, 0.0 if est > 0 else 1.0)
    se = math.sqrt(var)
    df = min(m, n) - 1  # never above Welch-Satterthwaite's df, so never less conservative
    h = t_ppf(1 - alpha / 2, df) * se
    return stats.Diff(est, max(-1.0, est - h), min(1.0, est + h), t_sf(est / se, df))


def paired_spearman(a, b, outcome, seed: int, n_boot: int = 2000, alpha: float = 0.05) -> stats.Diff:
    a, b, v = (np.asarray(x, float) for x in (a, b, outcome))
    est = stats.spearman(a, v) - stats.spearman(b, v)
    idx = _resample_idx(np.random.default_rng(seed), n_boot, v, _is_binary(v))
    d = _spearman_rows(a[idx], v[idx]) - _spearman_rows(b[idx], v[idx])
    if np.all(d == d[0]):
        return stats.Diff(est, est, est, 1.0 if est <= 0 else 0.0)
    lo, hi = np.quantile(d, [alpha / 2, 1 - alpha / 2])
    return stats.Diff(float(est), float(lo), float(hi), float(np.mean(d <= 0)))


def _diff_dict(d: stats.Diff) -> dict:
    return {"diff": r6(d.estimate), "ci": [r6(d.lo), r6(d.hi)], "p": r6(d.p)}


def score_predictors(preds: dict, y, value=None, seed: int = 0, n_boot: int = 2000, alpha: float = 0.05,
                     reference: str = "hybrid", metrics=METRICS, per_predictor: bool = True,
                     ranks: dict | None = None) -> dict:
    """Metrics with CIs per predictor, and paired comparisons of `reference` against each other predictor. Every
    difference is oriented so that positive means the reference is better. This is the code path the
    simulation-based calibration checks; per_predictor=False skips the per-predictor intervals (the slow part) when
    only the comparisons are needed. AUROC and Spearman read only the order of a predictor's values: `ranks` gives the
    values to order by for a predictor whose probabilities do not keep its own order (swarm_order)."""
    y = np.asarray(y, int)
    target = y if value is None else np.asarray(value, float)
    P = {k: np.asarray(v, float) for k, v in preds.items()}
    R = P | {k: np.asarray(v, float) for k, v in (ranks or {}).items()}
    out: dict = {"predictors": {}, "comparisons": {}}
    for name in sorted(P) if per_predictor else ():
        blk = {}
        if "auroc" in metrics:
            blk["auroc"] = auroc_ci(R[name], y, _sub(seed, name, "auroc"), n_boot, alpha).as_dict()
        if "brier" in metrics:
            blk["brier"] = brier_ci(P[name], y, _sub(seed, name, "brier"), n_boot, alpha).as_dict()
        if "spearman" in metrics:
            blk["spearman"] = spearman_ci(R[name], target, _sub(seed, name, "spearman"), n_boot, alpha).as_dict()
        out["predictors"][name] = blk
    if reference in P:
        r = P[reference]
        for name in sorted(P):
            if name == reference:
                continue
            c, pa = {}, 1.0
            if "auroc" in metrics:
                d = paired_auroc(R[reference], R[name], y, _sub(seed, reference, name, "auroc"), n_boot, alpha)
                c["auroc"], pa = _diff_dict(d), d.p
            if "brier" in metrics:  # baseline loss minus reference loss: positive = reference better
                c["brier"] = _diff_dict(stats.paired_diff((P[name] - y) ** 2, (r - y) ** 2,
                                                          seed=_sub(seed, reference, name, "brier"), n_boot=n_boot,
                                                          alpha=alpha))
            if "spearman" in metrics:
                c["spearman"] = _diff_dict(paired_spearman(R[reference], R[name], target,
                                                           _sub(seed, reference, name, "sp"), n_boot, alpha))
            c["beats"] = bool("auroc" in c and pa < ACCEPT_P)
            out["comparisons"][name] = c
    return out


def accept(new, best, labels, seed: int = 0, n_boot: int = 2000) -> tuple[bool, stats.Diff]:
    """SPEC 5.3 hill-climb rule on validation: keep a change only if it beats the last best at paired p < 0.1 on
    AUROC. The paired test is DeLong with a conservative t reference (paired_auroc), not SPEC's bootstrap: under no
    difference the bootstrap accepted 0.12-0.15 of the time at small sizes with tied predictors; this test accepts
    0.06-0.09 of the time with exchangeable predictors and up to 0.12 against a near-binary predictor at AUROC 0.9."""
    d = paired_auroc(new, best, labels, seed, n_boot)
    return d.p < ACCEPT_P, d


def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


# ---------------------------------------------------------------- simulation-based calibration

def true_auroc(delta: float) -> float:
    """Binormal, equal variance: scores N(delta, 1) for positives, N(0, 1) for negatives."""
    return _N.cdf(delta / math.sqrt(2))


def true_spearman(rho: float) -> float:
    """Spearman correlation of a bivariate normal with Pearson correlation rho (Pearson 1907)."""
    return 6 / math.pi * math.asin(rho / 2)


def true_brier(delta: float, a: float, b: float, prior: float = 0.5) -> float:
    """E[(p - y)^2] for p = sigmoid(a*s + b), s | y ~ N(delta*y, 1), by Gauss-Hermite quadrature."""
    xs, ws = np.polynomial.hermite_e.hermegauss(120)
    ws = ws / ws.sum()
    p1, p0 = _sigmoid(a * (xs + delta) + b), _sigmoid(a * xs + b)
    return float(prior * np.sum(ws * (p1 - 1) ** 2) + (1 - prior) * np.sum(ws * p0 ** 2))


def _paired_truth(effect: float) -> tuple[float, float]:
    """AUROCs in the paired world: shared signal N(y, 1); b adds N(0, 1); a adds N(0, 1) + effect*y."""
    return _N.cdf(0.5), _N.cdf((1 + effect) / 2)


def auroc_coverage(n_pos: int, n_neg: int, delta: float, worlds: int, seed: int, n_boot: int = 1000,
                   alpha: float = 0.05) -> float:
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(n_pos, int), np.zeros(n_neg, int)]
    truth, hits = true_auroc(delta), 0
    for _ in range(worlds):
        iv = auroc_ci(rng.normal(size=y.size) + delta * y, y, int(rng.integers(2 ** 62)), n_boot, alpha)
        hits += iv.lo <= truth <= iv.hi
    return hits / worlds


def random_auroc_coverage(n_pos: int, n_neg: int, worlds: int, seed: int, n_boot: int = 1000) -> float:
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(n_pos, int), np.zeros(n_neg, int)]
    hits = 0
    for _ in range(worlds):
        iv = auroc_ci(rng.random(y.size), y, int(rng.integers(2 ** 62)), n_boot)
        hits += iv.lo <= 0.5 <= iv.hi
    return hits / worlds


def spearman_coverage(n: int, rho: float, worlds: int, seed: int, n_boot: int = 1000, alpha: float = 0.05) -> float:
    rng = np.random.default_rng(seed)
    truth, hits = true_spearman(rho), 0
    for _ in range(worlds):
        z = rng.normal(size=n)
        v = rho * z + math.sqrt(1 - rho * rho) * rng.normal(size=n)
        iv = spearman_ci(z, v, int(rng.integers(2 ** 62)), n_boot, alpha)
        hits += iv.lo <= truth <= iv.hi
    return hits / worlds


def brier_coverage(n: int, delta: float, worlds: int, seed: int, n_boot: int = 1000, alpha: float = 0.05) -> float:
    rng = np.random.default_rng(seed)
    truth, hits = true_brier(delta, 1.0, -delta / 2), 0
    for _ in range(worlds):
        y = rng.integers(0, 2, n)
        p = _sigmoid(rng.normal(size=n) + delta * y - delta / 2)
        iv = brier_ci(p, y, int(rng.integers(2 ** 62)), n_boot, alpha)
        hits += iv.lo <= truth <= iv.hi
    return hits / worlds


def paired_rejection_rate(n_pos: int, n_neg: int, effect: float, worlds: int, seed: int, n_boot: int = 1000,
                          level: float = ACCEPT_P) -> float:
    """Share of worlds where the harness says the hybrid beats the single call (p < level), through score_predictors.
    Both predictors share a continuous signal and add their own noise; with effect 0 they are exchangeable, so this
    is the false-positive rate."""
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(n_pos, int), np.zeros(n_neg, int)]
    rej = 0
    for _ in range(worlds):
        sig = rng.normal(size=y.size) + y
        a = sig + rng.normal(size=y.size) + effect * y
        b = sig + rng.normal(size=y.size)
        m = score_predictors({"hybrid": a, "single_call": b}, y, None, int(rng.integers(2 ** 62)), n_boot,
                             metrics=("auroc",), per_predictor=False)
        rej += m["comparisons"]["single_call"]["auroc"]["p"] < level
    return rej / worlds


def diff_coverage(n_pos: int, n_neg: int, effect: float, worlds: int, seed: int, alpha: float = 0.05) -> float:
    """Coverage of the paired AUROC difference interval (printed in the gate words) in the paired world."""
    lo_t, hi_t = _paired_truth(effect)
    truth = hi_t - lo_t
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(n_pos, int), np.zeros(n_neg, int)]
    hits = 0
    for _ in range(worlds):
        sig = rng.normal(size=y.size) + y
        d = paired_auroc(sig + rng.normal(size=y.size) + effect * y, sig + rng.normal(size=y.size), y, alpha=alpha)
        hits += d.lo <= truth <= d.hi
    return hits / worlds


# Null worlds with ties: the comparisons the gate makes. A category base rate takes a few values and the single call
# often answers on a coarse grid; ties change how a paired test behaves at small sizes, so the calibration has to be
# checked with them, not only with continuous scores.

@dataclass(frozen=True)
class TieWorld:
    """Hybrid against one baseline with equal population AUROC (ties count one half). Each predictor cuts a binormal
    latent (N(d, 1) if the outcome happened, N(0, 1) if not) into levels with the given marginal frequencies; None
    means continuous. The baseline's latent has AUROC `latent_auroc`; the hybrid's shift is solved to match the
    baseline's AUROC after cutting. `rho` correlates the two latents within class."""
    name: str
    base_freqs: tuple[float, ...] | None
    hyb_freqs: tuple[float, ...] | None = None
    latent_auroc: float = 0.75
    rho: float = 0.0


DEFAULT_TIE_WORLDS = (TieWorld("continuous", None), TieWorld("two_levels", (0.5, 0.5)),
                      TieWorld("three_levels", (1 / 3, 1 / 3, 1 / 3)))


def level_freqs(values) -> tuple[float, ...] | None:
    """Marginal frequencies of the distinct values, lowest first, or None when every value is distinct."""
    v = np.asarray(values, float)
    _, c = np.unique(v, return_counts=True)
    return None if c.size == v.size else tuple(float(x) for x in c / v.size)


def _ordinal_cuts(freqs, d: float, pi1: float) -> list[float]:
    cuts = []
    for c in np.cumsum(freqs)[:-1]:
        lo, hi = -12.0, 12.0 + d
        for _ in range(60):
            mid = (lo + hi) / 2
            if pi1 * _N.cdf(mid - d) + (1 - pi1) * _N.cdf(mid) < c:
                lo = mid
            else:
                hi = mid
        cuts.append((lo + hi) / 2)
    return cuts


def _ordinal_auroc(freqs, d: float, pi1: float) -> float:
    if freqs is None:
        return _N.cdf(d / math.sqrt(2))
    edges = [-math.inf, *_ordinal_cuts(freqs, d, pi1), math.inf]
    p1 = np.diff([_N.cdf(e - d) for e in edges])
    p0 = np.diff([_N.cdf(e) for e in edges])
    return float(np.sum(p1 * (np.cumsum(p0) - p0 + 0.5 * p0)))


def _tie_params(w: TieWorld, n_pos: int, n_neg: int) -> tuple:
    pi1 = n_pos / (n_pos + n_neg)
    d_b = math.sqrt(2) * _N.inv_cdf(w.latent_auroc)
    target = _ordinal_auroc(w.base_freqs, d_b, pi1)
    if w.hyb_freqs is None:
        d_h = math.sqrt(2) * _N.inv_cdf(min(max(target, 1e-9), 1 - 1e-9))
    else:  # AUROC rises with the shift; solve for the hybrid's shift by bisection
        lo, hi = -8.0, 8.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if _ordinal_auroc(w.hyb_freqs, mid, pi1) < target:
                lo = mid
            else:
                hi = mid
        d_h = (lo + hi) / 2
    cut = lambda f, d: None if f is None else np.array(_ordinal_cuts(f, d, pi1))  # noqa: E731
    return d_b, cut(w.base_freqs, d_b), d_h, cut(w.hyb_freqs, d_h)


def tie_world_rate(w: TieWorld, n_pos: int, n_neg: int, worlds: int, seed: int, n_boot: int = 1000) -> int:
    """Number of null worlds (out of `worlds`) in which the gate's check that the hybrid beats this baseline passes,
    run through score_predictors and gate(), the code evaluate runs. The gate opens only if that check passes, so the
    rate bounds the gate's false-open rate when this baseline is as good as the hybrid, whatever the other does."""
    d_b, cuts_b, d_h, cuts_h = _tie_params(w, n_pos, n_neg)
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(n_pos, int), np.zeros(n_neg, int)]
    passed = 0
    for _ in range(worlds):
        eb = rng.normal(size=y.size)
        zb = d_b * y + eb
        zh = d_h * y + w.rho * eb + math.sqrt(1 - w.rho ** 2) * rng.normal(size=y.size)
        b = zb if cuts_b is None else np.searchsorted(cuts_b, zb).astype(float)
        h = zh if cuts_h is None else np.searchsorted(cuts_h, zh).astype(float)
        m = score_predictors({"hybrid": h, "base_rate": b}, y, None, int(rng.integers(2 ** 62)), n_boot,
                             metrics=("auroc",), per_predictor=False)
        gt = gate("test", False, False, m["comparisons"], {})
        passed += next(c["passed"] for c in gt["checks"] if c["name"] == "beats_base_rate")
    return passed


def _credibly_above(k: int, n: int, bound: float) -> bool:
    """The one-sided 99% Wilson lower bound of k/n is above `bound`: rare by chance when the true rate is at most
    the bound, so a flag means a real excess."""
    return wilson(k, n, z=2.326347874)[0] > bound


def selfcheck(n_pos: int, n_neg: int, worlds: int = 200, seed: int = 0, n_boot: int = 1000,
              observed: dict | None = None, fpr_worlds: int = 2000) -> dict:
    """Calibration of this harness at a given split size (and, given `observed` predictions on the scored split,
    with the baselines' own tie structure).

    - AUROC 95% CI coverage over `worlds` worlds: band +/-3.2 Monte Carlo SE around 0.95.
    - The paired test's false-positive rate at ACCEPT_P in the exchangeable continuous world (validation acceptance).
    - The gate's false-open rate at GATE_P in tie worlds over `fpr_worlds` worlds: a continuous, a two-level and a
      three-level baseline, plus one world per observed gate baseline with its observed level frequencies against
      the observed hybrid's, at latent AUROC 0.75. gate_ok is false if any rate is credibly above GATE_BOUND.
    `ok` is false on any problem (selfcheck_problems); the gate then stays closed, and evaluate does not open the sealed
    test.
    - Power at GATE_P against AUROC 0.69 -> 0.77.
    `observed` maps predictor names to their predictions on the scored split; only value ties are read, not labels."""
    se_c = math.sqrt(0.95 * 0.05 / worlds)
    cov = {f"{true_auroc(d):.2f}": auroc_coverage(n_pos, n_neg, d, worlds, _sub(seed, "cov", d), n_boot)
           for d in (0.0, 1.0)}
    cb = [r6(max(0.0, 0.95 - 3.2 * se_c)), r6(min(1.0, 0.95 + 3.2 * se_c))]
    k_fpr = round(paired_rejection_rate(n_pos, n_neg, 0.0, fpr_worlds, _sub(seed, "fpr"), n_boot) * fpr_worlds)
    tw = list(DEFAULT_TIE_WORLDS)
    hyb = level_freqs(observed["hybrid"]) if observed and "hybrid" in observed else None
    for name in GATE_BASELINES:
        if observed and name in observed:
            tw.append(TieWorld(f"observed_{name}", level_freqs(observed[name]), hyb))
    gate_rates = {}
    for w in tw:
        k = tie_world_rate(w, n_pos, n_neg, fpr_worlds, _sub(seed, "gate", w.name), n_boot)
        lo, hi = wilson(k, fpr_worlds)
        gate_rates[w.name] = {"rate": r6(k / fpr_worlds), "ci": [r6(lo), r6(hi)],
                              "baseline_levels": "continuous" if w.base_freqs is None else len(w.base_freqs),
                              "hybrid_levels": "continuous" if w.hyb_freqs is None else len(w.hyb_freqs),
                              "above_bound": _credibly_above(k, fpr_worlds, GATE_BOUND)}
    lo_auc, hi_auc = _paired_truth(0.5)
    pw = paired_rejection_rate(n_pos, n_neg, 0.5, fpr_worlds, _sub(seed, "power"), n_boot, level=GATE_P)
    fpr_lo, fpr_hi = wilson(k_fpr, fpr_worlds)
    fpr_above = _credibly_above(k_fpr, fpr_worlds, ACCEPT_P)
    gate_ok = not any(v["above_bound"] for v in gate_rates.values())
    return {"n_pos": n_pos, "n_neg": n_neg, "worlds": worlds, "seed": seed, "n_boot": n_boot,
            "fpr_worlds": fpr_worlds,
            "auroc_coverage": {k: r6(v) for k, v in cov.items()}, "coverage_band": cb,
            "paired_fpr": r6(k_fpr / fpr_worlds), "paired_fpr_ci": [r6(fpr_lo), r6(fpr_hi)],
            "fpr_band": [0.0, ACCEPT_P], "paired_fpr_above": fpr_above,
            "gate": {"p_level": GATE_P, "bound": GATE_BOUND, "false_open": gate_rates},
            "power": {"auroc_from": r6(lo_auc), "auroc_to": r6(hi_auc), "rate": r6(pw), "p_level": GATE_P},
            "gate_ok": bool(gate_ok),
            "ok": bool(all(cb[0] <= v <= cb[1] for v in cov.values()) and not fpr_above and gate_ok)}


# ---------------------------------------------------------------- synthetic set (harness tests only)

_SYN_CATS = (("synthetic-home-gadget", 0.35), ("synthetic-smb-software", 0.0), ("synthetic-creator-tool", -0.35))
_SYN_THINGS = ("plant-watering kit", "invoice tracker", "podcast editor", "bike lock", "meal planner",
               "receipt scanner", "label printer", "language tutor", "sleep tracker", "photo organiser",
               "shift scheduler", "dog-walking app", "smart thermostat", "habit app", "tool library", "seed planner")
_SYN_POS = ("simple to set up", "free trial", "saves hours every week", "cheaper than the usual option",
            "works on every phone", "cancel any time", "no install needed", "set and forget")
_SYN_NEG = ("expensive", "requires a 12-month contract", "complicated setup", "only works with one brand",
            "subscription required", "you enter everything by hand")


def _u(seed: int, *parts) -> float:
    """Uniform in (0, 1) from a hash: stable across Python and numpy versions, unlike library generators."""
    return (int.from_bytes(hashlib.sha256(":".join(map(str, (seed, *parts))).encode()).digest()[:7], "big") + 0.5) \
        / 2 ** 56


def make_synthetic_set(n: int = 40, seed: int = 20261208) -> list[Item]:
    """Clearly synthetic items for harness tests. A latent quality q sets how many positive and negative cue phrases
    the offer carries and, with noise, the outcome (value >= 100 means 'reached 100% of goal'). Categories shift q,
    so the base rate has something to learn. Says nothing about real ventures."""
    items = []
    for i in range(n):
        cat, shift = _SYN_CATS[i % len(_SYN_CATS)]
        q = _N.inv_cdf(_u(seed, i, "quality")) + shift
        e = _N.inv_cdf(_u(seed, i, "noise"))
        pos = sorted(_SYN_POS, key=lambda w: _u(seed, i, "pos", w))[: min(4, max(0, round(2 + 1.2 * q)))]
        neg = sorted(_SYN_NEG, key=lambda w: _u(seed, i, "neg", w))[: min(4, max(0, round(2 - 1.2 * q)))]
        thing = _SYN_THINGS[int(_u(seed, i, "thing") * len(_SYN_THINGS))]
        value = round(100 * math.exp(0.6 * (q + 0.8 * e)), 1)
        iid, title = f"syn-{i:03d}", f"[SYNTHETIC] {thing} {i:02d}"
        offer = f"A {thing}: " + "; ".join(pos + neg or ["no details"]) + "."
        brief = (f"---\ntitle: {title}\ncategory: {cat}\n---\nSynthetic backtest item for harness tests; not a real "
                 f"venture.\n\n## Arm: main\n{offer}\n")
        items.append(parse_item({
            "id": iid, "title": title, "brief": brief, "category": cat,
            "outcome_definition": "Reached at least 100% of its (synthetic) crowdfunding goal by the outcome date",
            "outcome_date": f"2026-{1 + i % 9:02d}-{1 + (7 * i) % 28:02d}", "outcome": int(value >= 100),
            "outcome_value": value,
            "sources": [{"url": f"https://example.invalid/synthetic/{iid}",
                         "note": "synthetic item; no real-world source exists"}],
            "licence": "Apache-2.0 (generated test data)",
            "provenance": f"ideasim.backtest.make_synthetic_set(n={n}, seed={seed}) item {i}", "synthetic": True}))
    return items


# ---------------------------------------------------------------- the run

@dataclass
class BacktestConfig:
    set_dir: Path
    out_dir: Path
    split: str = "validation"
    grounding_path: Path = DEFAULT_GROUNDING
    backend_name: str = "unknown"  # who answers, as the results name it (cli.backend_label)
    paid: bool = True  # whether the backend spends money; a caller that does not say is held to the paid run's rules
    seed: int = 0
    per_segment: int = 4
    controls: bool = True
    n_boot: int = 2000
    budget_usd_run: float = 5.0
    budget_usd_total: float = 100.0
    probe_models: tuple[str, ...] | None = None
    ledger_path: Path | None = None  # must be None or the set's own SEALED_LEDGER.jsonl; anything else is refused
    force_reason: str | None = None
    now: str = ""
    selfcheck_worlds: int = 200  # coverage worlds (bootstrap, slow); 0 skips the self-check and keeps the gate closed,
    #                              so a real set's first sealed scoring refuses it (closed_by_construction)
    selfcheck_fpr_worlds: int = 2000  # false-positive and power worlds (analytic test, fast)
    predictors: tuple[str, ...] = PREDICTORS
    scorer: str = "auto"  # passed to run.RunConfig: "auto" is the product scorer; "hashing" is fast for mocks
    efforts: dict[str, str] | None = None  # role -> effort level for every predictor's calls (gateway.Gateway.efforts)
    reask_unusable: bool = False  # ask again, once a run, for a recorded reply that could not be used (_Reask)


def _row(name: str, split: str, it: Item) -> dict:
    return {"id": it.id, "split": split, "predictor": name, "outcome": it.outcome, "outcome_value": it.outcome_value,
            "score": None, "probability": None, "ok": True, "error": None, "run_id": None, "controls": None,
            "scorer": None, "segments_unasked": None, "segments_thin": None,
            "persona_replies": None, "persona_replies_unusable": None,
            "usd": 0.0, "tokens": 0}


def _usage(row: dict, gw: gw_mod.Gateway, runs: list) -> None:
    by_role = gw.by_role()
    runs.append((by_role, {r: gw.model_for(r) for r in by_role}))
    row["usd"] = r6(gw.total_usd())
    row["tokens"] = int(gw.spent_tokens)


def _short_segments(people: list[dict]) -> dict:
    """A run's planned segments (plan.segment_people) that asked nobody, and those that asked fewer than planned."""
    return {"segments_unasked": [s["segment"] for s in people if not s["asked"]],
            "segments_thin": [s["segment"] for s in people if 0 < s["asked"] < s["planned"]]}


def _items_short(rows: list[dict]) -> dict:
    """Which of a swarm's scored items had such a segment. The dev split's count too: they set the calibration."""
    ran = [r for r in rows if r["ok"]]
    return {"runs": len(ran), "unasked": sorted(r["id"] for r in ran if r["segments_unasked"]),
            "thin": sorted(r["id"] for r in ran if r["segments_thin"])}


# A prediction fails when more than 1 in this many of the persona replies its score is made of could not be used: cut
# off, refused, empty, not JSON, or without an answer to the purchase question. Fixed on 2026-12-22, before any real
# backtest call was made, so it was not chosen by looking at results. The real runs until then had about 1 such reply in
# 5,000.
UNUSABLE_ONE_IN = 10


def too_many_unusable(unusable: int, asked: int) -> bool:
    return unusable * UNUSABLE_ONE_IN > asked


def _replies_short(rows: list[dict]) -> dict:
    """How many persona replies of a swarm's items could not be used, the dev split's too, and which items had one."""
    ran = {r["id"]: (r["persona_replies_unusable"], r["persona_replies"]) for r in rows
           if r["persona_replies"] is not None}
    return {"asked": sum(asked for _, asked in ran.values()), "unusable": sum(bad for bad, _ in ran.values()),
            "by_prediction": {i: {"unusable": bad, "asked": asked} for i, (bad, asked) in ran.items() if bad},
            "failed": sorted(i for i, counts in ran.items() if too_many_unusable(*counts))}


def _swarm_rows(name: str, items, split: str, cfg: BacktestConfig, backend, spend: _Spend, out: Path,
                runs: list) -> list[dict]:
    pins = all_opus_pins() if name == "all_opus" else None
    (out / "briefs").mkdir(parents=True, exist_ok=True)

    def one(it: Item) -> tuple[dict, gw_mod.Gateway]:
        path = out / "briefs" / f"{it.id}.md"
        path.write_text(it.brief)
        gw = spend.gateway(backend, cfg.budget_usd_run, out / "cost" / f"{name}.jsonl", pins, cfg.efforts)
        rc = run_mod.RunConfig(idea_path=path, grounding_path=Path(cfg.grounding_path), out_dir=out / "runs" / name,
                               seed=cfg.seed, per_segment=cfg.per_segment, controls=cfg.controls,
                               judge=cfg.controls, backend_name=f"backtest-{name}", scorer=cfg.scorer)
        row = _row(name, split, it)
        try:
            res = run_mod.run(rc, gw)
        except ENDS_IT:
            raise
        except (plan_mod.PlanError, gw_mod.GatewayError, ValueError, KeyError, AttributeError, TypeError,
                OverflowError) as e:
            # A plan of the wrong shape breaks the run before any persona is asked. Later, the last three are bugs.
            if isinstance(e, (AttributeError, TypeError, OverflowError)) and set(gw.by_role()) != {"planner"}:
                raise
            row.update(ok=False, error=f"{type(e).__name__}: {gw_mod.redact(str(e))[:200]}")
        else:
            asked, bad = res.persona_replies["base"]
            row.update(run_id=res.run_id, persona_replies=asked, persona_replies_unusable=bad)
            if too_many_unusable(bad, asked):
                row.update(ok=False, error=f"{bad} of {asked} persona replies could not be used (cut off, refused, "
                                           f"empty, not JSON or no answer), more than 1 in {UNUSABLE_ONE_IN}")
                return row, gw
            c = res.report.get("controls", {})
            row.update(score=r6(max(a["mean"] for a in res.report["arms"])),
                       scorer=res.report.get("embedder"), **_short_segments(res.report["segment_people"]),
                       controls=None if c.get("status") != "run" else
                       {"passed": bool(c.get("passed")),
                        "results": {k: bool(v.get("passed")) for k, v in sorted(c.get("results", {}).items())}})
        return row, gw

    rows = []
    for it in items:
        row, gw = _attempt(one, it, backend)
        _usage(row, gw, runs)
        rows.append(row)
    return rows


def _single_rows(items, split: str, cfg: BacktestConfig, backend, spend: _Spend, out: Path, runs: list) -> list[dict]:
    def one(it: Item) -> tuple[dict, gw_mod.Gateway]:
        gw = spend.gateway(backend, cfg.budget_usd_run, out / "cost" / "single_call.jsonl", efforts=cfg.efforts)
        row = _row("single_call", split, it)
        try:
            p = parse_probability(gw.call("baseline", baseline_prompt(it), system=BASELINE_SYSTEM,
                                          run_id=f"single:{it.id}", seed=cfg.seed))
        except ENDS_IT:
            raise
        except gw_mod.GatewayError as e:
            p, row["error"] = None, f"{type(e).__name__}: {gw_mod.redact(str(e))[:200]}"
        if p is None:
            row.update(ok=False, error=row["error"] or "reply had no probability in [0, 1]")
        else:
            row.update(score=r6(p), probability=r6(p))
        return row, gw

    rows = []
    for it in items:
        row, gw = _attempt(one, it, backend)
        _usage(row, gw, runs)
        rows.append(row)
    return rows


def _cost(runs: list) -> dict:
    n = len(runs)
    if n == 0:
        return {"runs": 0, "usd_per_run": 0.0, "tokens_per_run": 0.0, "usd_total": 0.0, "tokens_total": 0,
                "by_role": {}}
    agg: dict[str, dict] = {}
    for by_role, models in runs:
        for role, r in by_role.items():
            a = agg.setdefault(role, {"model": models[role], "calls": 0, "tokens": 0, "usd": 0.0, "cache_read": 0,
                                      "cache_write": 0})
            a["calls"] += r["calls"]
            a["tokens"] += r["input_tokens"] + r["output_tokens"]  # input_tokens already includes the cache classes
            a["cache_read"] += r.get("cache_read_tokens", 0)  # 0 for usage logged before the gateway split them out
            a["cache_write"] += r.get("cache_write_tokens", 0)
            a["usd"] += r["usd"]
    usd, tok = sum(a["usd"] for a in agg.values()), sum(a["tokens"] for a in agg.values())
    return {"runs": n, "usd_per_run": r6(usd / n), "tokens_per_run": r6(tok / n), "usd_total": r6(usd),
            "tokens_total": int(tok),
            "by_role": {role: {"model": a["model"], "calls_per_run": r6(a["calls"] / n),
                               "tokens_per_run": r6(a["tokens"] / n),
                               "cache_read_tokens_per_run": r6(a["cache_read"] / n),
                               "cache_write_tokens_per_run": r6(a["cache_write"] / n), "usd_per_run": r6(a["usd"] / n)}
                        for role, a in sorted(agg.items())}}


def _both_classes(items, name: str) -> None:
    """Checked before the sealed ledger opens, so a split that cannot be scored never burns the one scoring."""
    if len(items) < MIN_SCORED:
        raise BacktestError(f"the {name} split has too few items ({len(items)}, need {MIN_SCORED}) after leakage drops")
    ys = {i.outcome for i in items}
    if ys != {0, 1}:
        raise BacktestError(f"the {name} split has only outcome {sorted(ys)} after leakage drops; metrics need both")


def selfcheck_problems(sc: dict) -> list[str]:
    """What a self-check found wrong, in words; empty when it passed. Any problem keeps the gate closed, and on the
    sealed test evaluate stops before opening the ledger, so a harness that fails its own check never spends it."""
    out = []
    lo, hi = sc["coverage_band"]
    off = {k: v for k, v in sc["auroc_coverage"].items() if not lo <= v <= hi}
    if off:
        out.append("AUROC 95% interval coverage outside its band " + f"[{lo:.3f}, {hi:.3f}]: " +
                   ", ".join(f"{v:.3f} at true AUROC {k}" for k, v in off.items()))
    if sc["paired_fpr_above"]:
        out.append(f"the paired test's false-positive rate in the exchangeable world, {sc['paired_fpr']:.3f}, is "
                   f"credibly above {ACCEPT_P}")
    high = sorted(k for k, v in sc["gate"]["false_open"].items() if v["above_bound"])
    if high:
        out.append(f"the gate's false-open rate is credibly above {GATE_BOUND} in " + ", ".join(high))
    return out


def gate(split: str, synthetic: bool, rescored: bool, comparisons: dict, failures: dict,
         selfcheck: dict | None = None) -> dict:
    """M6 gate (SPEC milestone M4): open only if, on the first scoring of the sealed test of a real set, the hybrid
    beats both the single call and the base rate on AUROC at paired p < GATE_P (0.06), with no imputed failures and,
    when a self-check is passed in, a self-check with no problems.

    False-open bound: requiring both wins is an intersection-union test, so the gate opens falsely no more often than
    the comparison whose null holds passes. At p < 0.06 the paired DeLong test passed at most 0.089 of null worlds in
    every world simulated (binary to 9-level, constant and continuous baselines, AUROC 0.6-0.95, 2/6 to 50/10 items;
    the spec review's tie-heavy base rate 0.045-0.055 at 7/5, 10/10 and 20/20), so GATE_BOUND = 0.1 holds in that
    range. At p < 0.1 the same test reached 0.12, which is why the gate uses 0.06. Each run's self-check re-measures
    this at its own size and ties; evaluate passes it in."""
    checks = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "passed": bool(ok), "detail": detail})

    add("sealed_test", split == "test", "scored the sealed test split" if split == "test" else
        f"this scored the {split} split, not the sealed test; only the sealed test can open M6")
    add("first_scoring", not rescored, ("first scoring of the sealed test" if split == "test" else
                                         "not a sealed-test scoring") if not rescored else
        "the sealed test was re-scored (forced); a re-scored test is no longer sealed and cannot open M6")
    add("real_set", not synthetic, "a real backtest set" if not synthetic else
        "the backtest set is synthetic; synthetic outcomes cannot open M6")
    for base, label in (("single_call", "single call"), ("base_rate", "base rate")):
        c = (comparisons.get(base) or {}).get("auroc")
        if c is None:
            add(f"beats_{base}", False, f"the hybrid was not compared with the {label}")
            continue
        ok = c["p"] < GATE_P
        add(f"beats_{base}", ok, f"the hybrid {'beat' if ok else 'did not beat'} the {label}: AUROC difference "
            f"{c['diff']:+.3f} (95% CI {c['ci'][0]:+.3f} to {c['ci'][1]:+.3f}), paired DeLong t test p = "
            f"{c['p']:.3f} (the gate needs p < {GATE_P}, which keeps its false-open rate under {GATE_BOUND})")
    bad = {k: v for k, v in sorted(failures.items()) if v}
    add("no_failures", not bad, "no prediction failures" if not bad else
        "some predictions failed and were imputed with the dev base rate (" +
        ", ".join(f"{k} {v}" for k, v in bad.items()) + ")")
    if selfcheck is not None:
        if selfcheck.get("status") == "not run":
            add("selfcheck", False, "the self-check was not run, so the gate's false-open rate at this size and with "
                "these ties is unverified")
        else:
            bad_sc = selfcheck_problems(selfcheck)
            add("selfcheck", not bad_sc, f"the self-check passed at {selfcheck['n_pos']}/{selfcheck['n_neg']} items, "
                f"with the gate's false-open rate under {GATE_BOUND} in every tie world" if not bad_sc else
                f"the self-check failed at {selfcheck['n_pos']}/{selfcheck['n_neg']} items ({'; '.join(bad_sc)}), so "
                "the harness's numbers cannot be trusted at this size")
    is_open = all(c["passed"] for c in checks)
    if is_open:
        words = ("M6 gate: OPEN. On the first scoring of the sealed test of a real set, the hybrid beat both the "
                 f"single call and the base rate (paired DeLong t test p < {GATE_P} on AUROC). The owner still decides "
                 "whether M6 starts.")
    else:
        words = "M6 gate: CLOSED. M6 does not start. " + " ".join(
            c["detail"][0].upper() + c["detail"][1:] + "." for c in checks if not c["passed"])
    return {"open": is_open, "checks": checks, "words": words}


def closed_by_construction(predictors, selfcheck_worlds: int) -> list[str]:
    """Why a configuration's gate stays closed whatever the predictions are; empty when it can open. evaluate refuses a
    first scoring of a real set's sealed test when this is not empty: that scoring happens once, and spending it on a
    run that cannot open M6 would leave the set unable to open it ever (a forced re-score cannot open the gate)."""
    why = []
    if selfcheck_worlds <= 0:
        why.append("selfcheck_worlds is 0, so the self-check does not run and the gate needs it")
    missing = [p for p in ("hybrid",) + GATE_BASELINES if p not in predictors]
    if missing:
        why.append("the predictors leave out " + ", ".join(missing) + ", which the gate compares")
    return why


def _utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def panel_info(path: Path) -> dict:
    """The panel a backtest asks, as its results name it. Raises BacktestError if the table cannot be read."""
    try:
        table = plan_mod.Grounding.load(path)
    except (plan_mod.PlanError, ValueError, AttributeError) as e:  # AttributeError: a sidecar that is not an object
        raise BacktestError(f"cannot read the panel {path}: {e}") from e
    return {"source": table.source, "fidelity": table.fidelity, "rows": len(table.rows),
            "sha256": _sha(Path(path).read_bytes())}


def panel_problem(path: Path) -> str | None:
    """Why this panel cannot stand for real customers: it is made up, or it does not say what it is. The label is read
    from the sidecar itself, because Grounding.load fills in "demographic-only" when there is none, and a made-up table
    copied without its sidecar then looks like one drawn from real people."""
    path, sidecar = Path(path), Path(path).with_suffix(".meta.json")
    label = json.loads(sidecar.read_text()).get("fidelity") if sidecar.exists() else None
    if not isinstance(label, str) or not label.strip():
        return (f"{path.name} does not say what it is: " +
                (f"{sidecar.name} next to it gives no fidelity" if sidecar.exists() else
                 f"{sidecar.name} is missing next to it") +
                ". Put its .meta.json back (copy both files together), or pass --grounding with a table that has one")
    if label.strip().lower().startswith("synthetic"):
        return (f"{path.name} is a made-up panel, so its answers say nothing about real customers. Pass --grounding "
                "with a table of the people the ventures were for")
    return None


def _keep_panel(path: Path, out: Path, checked: dict) -> Path:
    """The panel the swarm is asked on: a copy in the run's own folder, taken before the first call. A run lasts hours
    and reads its table once per item, so a file edited or swapped meanwhile would split the items between two panels
    while the results named one. Raises BacktestError if the file has changed since it was checked."""
    path, kept = Path(path), out / "panel" / Path(path).name
    kept.parent.mkdir(exist_ok=True)
    for src, dst in ((path, kept), (path.with_suffix(".meta.json"), kept.with_suffix(".meta.json"))):
        if src.exists():
            shutil.copyfile(src, dst)
        else:
            dst.unlink(missing_ok=True)
    if panel_info(kept) != checked:
        raise BacktestError(f"the panel {path} changed while the backtest was starting. Nothing was asked: run it "
                            "again")
    return kept


def _errors(rows: list[dict], most: int) -> str:
    """The failed rows' errors, one indented line each."""
    bad = [r for r in rows if not r["ok"]]
    return "".join(f"\n  {r['predictor']}, {r['id']}: {gw_mod.one_line(r['error'], 200)}" for r in bad[:most]) + (
        f"\n  and {len(bad) - most} more" if len(bad) > most else "")


def _rerun(backend) -> str:
    """How to ask again for what failed without paying for the rest again."""
    if _can_ask(backend):
        return ("Run the same command again with --reask-unusable. The recording holds every other reply, so the "
                "rerun pays only for what failed, and it asks again for a reply that came back but could not be used")
    if isinstance(backend, gw_mod.RecordedBackend):
        return ("This was a replay, which asks no model. To ask for what failed, use --backend record:<the same file> "
                "with --spend-ok and --reask-unusable: it pays only for what failed")
    return ("This run kept no recording, so a rerun asks and pays for every call again. Use --backend "
            "record:<file> for it, so that a later rerun pays only for what failed")


def failed_predictions(rows: list[dict], backend) -> str | None:
    """Why the sealed test must not be opened on these predictions, and what to do; None when every prediction the gate
    compares came through. One failed prediction closes the gate, and the test is scored once, so scoring it then would
    waste it. The hybrid's dev predictions count too: they calibrate its scores."""
    bad = [r for r in rows if not r["ok"] and r["predictor"] in ("hybrid",) + GATE_BASELINES]
    if not bad:
        return None
    n = len(bad)
    return ("the sealed test was not opened, so this run did not use up its one scoring: "
            f"{n} prediction{'' if n == 1 else 's'} the gate compares failed, and scoring with a failed prediction "
            f"closes the gate.{_errors(bad, 20)}\n{_rerun(backend)}.")


def preflight(cfg: BacktestConfig, backend) -> tuple[FrozenSet, Ledger, dict | None]:
    """Everything that can refuse a backtest before it costs or writes anything: the configuration, the frozen set, its
    ledger, who would answer, and which panel would be asked. Returns the set, its ledger and the panel (None when no
    swarm is asked, since only a swarm asks one). evaluate starts here, so a script is held to the same refusals as the
    command; the command also calls it before it makes the output folder."""
    if cfg.split not in SPLITS:
        raise BacktestError(f"split must be one of {SPLITS}")
    unknown = sorted(set(cfg.predictors) - set(PREDICTORS))
    if unknown or not cfg.predictors:
        raise BacktestError(f"unknown or empty predictors: {unknown}")
    if cfg.selfcheck_worlds > 0 and cfg.selfcheck_fpr_worlds < 1:
        raise BacktestError("selfcheck_fpr_worlds must be at least 1 when the self-check runs")
    if cfg.reask_unusable and not _can_ask(backend):
        raise BacktestError("--reask-unusable replaces a reply in a recording, so it needs --backend record:<file>")
    fs = load_frozen(cfg.set_dir)
    ledger = Ledger(Path(cfg.set_dir) / LEDGER_NAME)
    if cfg.ledger_path is not None and Path(cfg.ledger_path).resolve() != ledger.path.resolve():
        raise BacktestError(f"the sealed-test ledger is {LEDGER_NAME} next to the set, started at freeze; another "
                            "ledger path would let the sealed test be scored again")
    sealed = cfg.split == "test"
    if sealed:
        ledger.check(fs.split["test"], cfg.force_reason)
        why = closed_by_construction(cfg.predictors, cfg.selfcheck_worlds)
        if why and not fs.synthetic and not Ledger._prior(ledger.entries(), fs.split["test"]):
            raise BacktestError("the sealed test was not opened: this would be its first scoring, and its gate is "
                                "closed by construction (" + "; ".join(why) + "). The sealed test scores once, and a "
                                "forced re-score cannot open the gate, so score it with a configuration whose gate "
                                "can open")
    if sealed and not fs.synthetic and cfg.backend_name in ("mock", "unknown"):
        raise BacktestError("the sealed test was not opened. It holds real ventures and is scored once, and " +
                            ("the mock is a scripted stand-in, not a model. Rehearse with --split dev or --split "
                             "validation" if cfg.backend_name == "mock" else
                             "nothing says which backend would answer. Set backend_name in BacktestConfig"))
    if not any(p in SWARMS for p in cfg.predictors):
        return fs, ledger, None
    panel = panel_info(cfg.grounding_path)
    if not fs.synthetic and (sealed or cfg.paid) and (problem := panel_problem(cfg.grounding_path)):
        kept_safe = "the sealed test was not opened" if sealed else "nothing was asked and nothing was spent"
        raise BacktestError(f"{kept_safe}. {fs.name} holds real ventures, and {problem}")
    return fs, ledger, panel


def evaluate(cfg: BacktestConfig, backend) -> dict:
    """Score one split. Writes predictions.jsonl, leakage.jsonl, metrics.json and metrics.md to cfg.out_dir and
    returns the metrics. preflight refuses first, before any model call: a second scoring of the sealed test unless
    cfg.force_reason is given and, on a real set, a first scoring whose gate is closed by construction
    (closed_by_construction), a sealed scoring by the mock, and a paid or sealed run on a made-up or unlabelled panel.

    Order matters for the sealed test. Every model call (probe and predictors) and the self-check come first; they
    read no sealed label beyond the probe's answer check and the class counts, so a budget stop, an error or a kill
    there leaves the ledger untouched, and so does a failed prediction, which would close the gate
    (failed_predictions). Then the ledger opens, predictions are compared with the labels, the outputs are written, and
    the ledger records the scoring. An error after the ledger opens but before any output is written is recorded as an
    abort and does not count as a scoring. The output files come to be together, once the disk has them all; if that
    fails, what is there of them is taken away again, and the attempt is an abort too. From the moment one may exist
    until it is known to be gone, an attempt that ends counts."""
    ledger = Ledger(Path(cfg.set_dir) / LEDGER_NAME)
    alone = ledger.held() if cfg.split == "test" and ledger.path.exists() else contextlib.nullcontext()
    with _held(backend), alone:
        return _evaluate(cfg, backend)


def _evaluate(cfg: BacktestConfig, backend) -> dict:
    fs, ledger, panel = preflight(cfg, backend)
    ask = _Reask(backend) if cfg.reask_unusable else backend
    out = Path(cfg.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if panel:
        cfg = replace(cfg, grounding_path=_keep_panel(cfg.grounding_path, out, panel))
    spend = _Spend(cfg.budget_usd_total)

    dev = [fs.by_id[i] for i in fs.split["dev"]]
    scored = dev if cfg.split == "dev" else [fs.by_id[i] for i in fs.split[cfg.split]]
    models = tuple(cfg.probe_models or default_probe_models())
    probe_runs: list = []
    pgws = {m: spend.gateway(backend, math.inf, out / "cost" / "leakage_probe.jsonl",
                             {PROBE_ROLE: m}) for m in models}
    probe_rows = _probe(dev if cfg.split == "dev" else dev + scored, pgws)
    for g in pgws.values():
        probe_runs.append((g.by_role(), {r: g.model_for(r) for r in g.by_role()}))
    dropped = sorted(r["id"] for r in probe_rows if r["dropped"])
    dev = [i for i in dev if i.id not in dropped]
    scored = [i for i in scored if i.id not in dropped]
    _both_classes(dev, "dev")
    _both_classes(scored, cfg.split)

    base = BaseRate.fit(dev)
    rows: list[dict] = []
    prob: dict[str, dict[str, float]] = {}
    costs: dict[str, dict] = {}
    calib: dict[str, dict] = {}
    active = [p for p in PREDICTORS if p in cfg.predictors]
    for name in active:
        runs: list = []
        if name in SWARMS:
            dev_rows = _swarm_rows(name, dev, "dev", cfg, ask, spend, out, runs)
            split_rows = dev_rows if cfg.split == "dev" else _swarm_rows(name, scored, cfg.split, cfg, ask, spend, out,
                                                                         runs)
            fit = [r for r in dev_rows if r["ok"]]
            if len({r["outcome"] for r in fit}) < 2:
                raise BacktestError(f"{name}: too few successful dev runs to fit Platt scaling. {_rerun(backend)}. "
                                    "What failed:" + _errors(dev_rows, 3))
            pl = platt_fit([r["score"] for r in fit], [r["outcome"] for r in fit])
            sl, ic = pl.slope_intercept()
            calib[name] = {"a": r6(pl.a), "b": r6(pl.b), "mu": r6(pl.mu), "sd": r6(pl.sd), "slope": r6(sl),
                           "intercept": r6(ic), "n_dev": len(fit), "fitted_on": "dev",
                           "scorers": sorted({r["scorer"] for r in dev_rows + split_rows if r["scorer"]})}
            for r in dev_rows + ([] if cfg.split == "dev" else split_rows):
                r["probability"] = r6(pl.apply([r["score"]])[0]) if r["ok"] else None
            rows += dev_rows + ([] if cfg.split == "dev" else split_rows)
        elif name == "single_call":
            split_rows = _single_rows(scored, cfg.split, cfg, ask, spend, out, runs)
            rows += split_rows
        else:
            rp = random_probs([i.id for i in scored], cfg.seed) if name == "random" else {}
            split_rows = []
            for it in scored:
                r = _row(name, cfg.split, it)
                p = base.predict(it) if name == "base_rate" else rp[it.id]
                r.update(score=r6(p), probability=r6(p))
                split_rows.append(r)
            rows += split_rows
        costs[name] = _cost(runs)
        prob[name] = {r["id"]: (r["probability"] if r["ok"] else base.global_rate) for r in split_rows}
        costs[name]["failures"] = sum(not r["ok"] for r in split_rows)
    if cfg.split == "test" and (failed := failed_predictions(rows, backend)):
        raise BacktestError(failed)

    control = {}
    for name in SWARMS:
        if name not in active:
            continue
        cs = [r["controls"] for r in rows if r["predictor"] == name and r["split"] == cfg.split and r["controls"]]
        if not cs:
            control[name] = {"status": "not run"}
            continue
        k = sum(c["passed"] for c in cs)
        lo, hi = wilson(k, len(cs))
        names = sorted({n for c in cs for n in c["results"]})
        control[name] = {"rate": r6(k / len(cs)), "ci": [r6(lo), r6(hi)], "n": len(cs),
                         "by_control": {n: r6(sum(c["results"].get(n, False) for c in cs) / len(cs)) for n in names}}

    ids = [i.id for i in scored]
    y = np.array([i.outcome for i in scored])
    has_value = all(i.outcome_value is not None for i in scored)
    value = np.array([i.outcome_value for i in scored]) if has_value else None
    preds = {k: [prob[k][i] for i in ids] for k in active}
    ranks = swarm_order(preds, calib)
    failures = {k: costs[k]["failures"] for k in active}
    n_pos, n_neg = int(y.sum()), int(y.size - y.sum())
    check = (selfcheck(n_pos, n_neg, cfg.selfcheck_worlds, cfg.seed, min(cfg.n_boot, 1000),
                       observed={k: ranks.get(k, preds[k]) for k in ("hybrid",) + GATE_BASELINES if k in preds},
                       fpr_worlds=cfg.selfcheck_fpr_worlds)
             if cfg.selfcheck_worlds > 0 else {"status": "not run"})

    if cfg.split == "test" and check.get("status") != "not run" and selfcheck_problems(check):
        raise BacktestError("the self-check failed at this split's size (" + "; ".join(selfcheck_problems(check)) +
                            "). The sealed test was not opened. The self-check reads no labels, so fix the harness; "
                            "if this is a chance failure, rerun with more selfcheck_worlds or selfcheck_fpr_worlds")
    sealed = None
    if cfg.split == "test":  # from here on the sealed labels are compared with predictions
        for folder in (out, ledger.path.parent):
            if not disk.has_room(folder):
                raise BacktestError("the sealed test was not opened: the disk has no room for the results in "
                                    f"{folder} ({disk.NO_ROOM}). Make some, then run this again")
        sealed = ledger.open_sealed(fs.fingerprint, fs.split["test"], now=cfg.now or _utcnow(),
                                    force_reason=cfg.force_reason, slip=True)
    results = disk.Together(out)
    try:
        sc = score_predictors(preds, y, value, cfg.seed, cfg.n_boot, ranks=ranks)
        for k in active:
            sc["predictors"][k]["failures"] = failures[k]
        gt = gate(cfg.split, fs.synthetic, bool(sealed and sealed["forced"]), sc["comparisons"],
                  {k: failures.get(k, 0) for k in ("hybrid",) + GATE_BASELINES}, check)

        cost_target = None
        if "hybrid" in active and "all_opus" in active and costs["all_opus"]["usd_per_run"] > 0:
            ratio = costs["hybrid"]["usd_per_run"] / costs["all_opus"]["usd_per_run"]
            c = sc["comparisons"]["all_opus"]["auroc"]
            within = c["ci"][0] <= 0 <= c["ci"][1] or c["ci"][0] > 0
            cost_target = {"ratio": r6(ratio), "ratio_ok": bool(ratio <= 1 / 3), "auroc_vs_all_opus": c,
                           "auroc_within_noise": bool(within), "met": bool(ratio <= 1 / 3 and within),
                           "note": "SPEC 5.2 target: hybrid at no more than 1/3 of all-Opus cost, matching it within "
                                   "noise. Within noise means the 95% CI of the AUROC difference includes 0 or "
                                   "favours the hybrid; that is not a proof of equivalence."}

        sealed_info = None
        if sealed is not None:
            aborted = [e["attempt"] for e in Ledger.aborted(ledger.entries(), fs.split["test"])]
            sealed_info = {**{k: sealed[k] for k in ("attempt", "forced", "reason", "time")},
                           "ledger_head": Ledger.line_sha(sealed),
                           "aborted_before": [n for n in aborted if n != sealed["attempt"]]}
        m = {
            "version": VERSION, "primary_metric": "auroc", "accept_p": ACCEPT_P, "gate_p": GATE_P,
            "gate_bound": GATE_BOUND,
            "set": {"name": fs.name, "fingerprint": fs.fingerprint, "n_items": len(fs.items),
                    "synthetic": fs.synthetic},
            "panel": panel, "backend": cfg.backend_name,
            "split": cfg.split, "in_sample": cfg.split == "dev", "seed": cfg.seed, "n_boot": cfg.n_boot,
            "per_segment": cfg.per_segment, "controls": cfg.controls,
            "efforts": dict(sorted((cfg.efforts or {}).items())),
            "items": {"scored": len(scored), "n_pos": n_pos, "n_neg": n_neg, "dev": len(dev),
                      "dropped_leakage": dropped},
            "leakage": {**_probe_summary(probe_rows), "models": list(models), "cost": _cost(probe_runs)},
            "spearman_target": "outcome_value" if has_value else "outcome",
            "calibration": calib,
            "base_rate": {"global": r6(base.global_rate),
                          "by_category": {k: r6(v) for k, v in base.by_category.items()}, "fitted_on": "dev"},
            "predictors": sc["predictors"], "comparisons": sc["comparisons"],
            "acceptance": {k: {"accepted": c["beats"], "p": c["auroc"]["p"]} for k, c in sc["comparisons"].items()},
            "segments": {k: _items_short([r for r in rows if r["predictor"] == k]) for k in SWARMS if k in active},
            "persona_replies": {k: _replies_short([r for r in rows if r["predictor"] == k]) for k in SWARMS
                                if k in active},
            "control_pass_rate": control, "cost": costs, "cost_target": cost_target,
            "selfcheck": check, "sealed": sealed_info, "gate": gt, "m6_gate": gt["open"],
        }
        m = json.loads(json.dumps(m))
        md = render_md(m)
        order = {p: k for k, p in enumerate(PREDICTORS)}
        rows.sort(key=lambda r: (order[r["predictor"]], SPLITS.index(r["split"]), r["id"]))
        files = {"predictions.jsonl": "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows),
                 "leakage.jsonl": "".join(json.dumps(r, sort_keys=True) + "\n" for r in probe_rows),
                 "metrics.json": json.dumps(m, indent=2, sort_keys=True) + "\n", "metrics.md": md}
        files = {name: text.encode() for name, text in files.items()}
        if sealed is not None:
            ledger.output_begins()
        results.write(files)
    except BaseException as e:
        with contextlib.suppress(BacktestError, OSError):  # if any of it fails the attempt stays as it was
            results.remove()
            if sealed is not None:
                ledger.output_removed()
                ledger.abort_sealed(sealed["attempt"], type(e).__name__, now=cfg.now or _utcnow())
        raise
    if sealed is not None:
        ledger.close_sealed(sealed["attempt"], _sha(files["metrics.json"]), now=cfg.now or _utcnow())
    return m


# ---------------------------------------------------------------- report

def _ci(v: dict, nd: int = 2) -> str:
    star = "*" if v.get("boundary") else ""
    return f"{v['value']:.{nd}f} ({v['ci'][0]:.{nd}f} to {v['ci'][1]:.{nd}f}){star}"


def _dci(c: dict) -> str:
    return f"{c['diff']:+.3f} ({c['ci'][0]:+.3f} to {c['ci'][1]:+.3f}), p {c['p']:.3f}"


def _who_was_asked(s: dict) -> str:
    """One swarm's line of the summary, from _items_short."""
    if not s["unasked"] and not s["thin"]:
        return f"the panel filled every planned segment in all {s['runs']} runs."
    said = []
    if s["unasked"]:
        said.append(f"in {len(s['unasked'])} of {s['runs']} runs nobody in the panel fits one of the planned segments, "
                    f"so those scores leave its people out: {', '.join(s['unasked'])}.")
    if s["thin"]:
        said.append(f"in {len(s['thin'])} of {s['runs']} runs fewer people than planned fit a segment, so it counts "
                    "for less in those scores (metrics.json lists them).")
    return " ".join([*said, "predictions.jsonl names the segments, and each run's report.md says what to do about "
                     "them."])


def _unusable_replies(s: dict) -> str:
    """One swarm's line of the summary, from _replies_short."""
    if not s["unusable"]:
        return f"all {s['asked']} persona replies could be used."
    said = [f"{i} ({n['unusable']} of {n['asked']}{', so it is a failed prediction' if i in s['failed'] else ''})"
            for i, n in s["by_prediction"].items()]
    return f"{s['unusable']} of {s['asked']} persona replies could not be used: {', '.join(said)}."


def render_md(m: dict) -> str:
    L = [f"# Backtest: {m['set']['name']} ({m['split']} split)", ""]
    if m["set"]["synthetic"]:
        L += ["**SYNTHETIC SET. These numbers test the harness, not the simulator; they say nothing about real "
              "ventures.**", ""]
    if m["sealed"] and m["sealed"]["forced"]:
        L += [f"**SEALED TEST RE-SCORED (forced, attempt {m['sealed']['attempt']}). Reason logged: "
              f"{m['sealed']['reason']}. This is not a sealed-test result.**", ""]
    if m["in_sample"]:
        L += ["**In-sample: the dev split, on which calibration and the base rate were fitted.**", ""]
    if m["sealed"]:
        sl = m["sealed"]
        L += [f"Sealed-test scoring: attempt {sl['attempt']}, ledger head `{sl['ledger_head'][:16]}` after it opened"
              + (f"; earlier attempt(s) {', '.join(map(str, sl['aborted_before']))} aborted before any output and do "
                 "not count" if sl["aborted_before"] else "")
              + ". Keep a copy of SEALED_LEDGER.jsonl with the set: cutting lines off its end is not detectable from "
              "the set alone, and this head hash is the record of what it held.", ""]
    it = m["items"]
    L += [m["gate"]["words"], "",
          f"Set fingerprint `{m['set']['fingerprint'][:16]}`, {it['scored']} items scored ({it['n_pos']} reached the "
          f"outcome, {it['n_neg']} did not), {it['dev']} dev items for calibration, {len(it['dropped_leakage'])} "
          f"dropped by the leakage probe. Seed {m['seed']}, {m['n_boot']} bootstrap resamples.", "",
          f"Panel: {m['panel']['source']}. {m['panel']['rows']} rows, {m['panel']['fidelity']}." if m["panel"] else
          "Panel: none asked, since no swarm was scored.", "",
          f"Backend: {m['backend']}." + (" A scripted stand-in answered, not a model, so these numbers test the "
                                         "harness only." if m["backend"] == "mock" else ""), "",
          "## Metrics (95% CIs)", "",
          f"AUROC: stratified BCa bootstrap. Brier: studentized bootstrap. Spearman against {m['spearman_target']}: "
          "BCa bootstrap. * marks an interval at the metric's limit (unreliable at this size).", "",
          "| Predictor | AUROC | Brier | Spearman | Failures | $/run | Tokens/run |", "|---|---|---|---|---|---|---|"]
    for name in PREDICTORS:
        if name in m["predictors"]:
            p, c = m["predictors"][name], m["cost"][name]
            L.append(f"| {name} | {_ci(p['auroc'])} | {_ci(p['brier'], 3)} | {_ci(p['spearman'])} | {p['failures']} "
                     f"| {c['usd_per_run']:.4f} | {c['tokens_per_run']:.0f} |")
    for name, c in m["calibration"].items():
        if c["slope"] < 0:
            L += ["", f"{name}: on the dev split higher swarm scores went with failure, so the fitted calibration "
                  "turns the swarm's order round. AUROC and Spearman rank by the swarm's own order (one minus the "
                  "calibrated probability); Brier uses the calibrated probability itself."]
    if m["comparisons"]:
        L += ["", "## Hybrid versus each baseline (positive favours the hybrid)", "",
              "AUROC is the pre-registered primary metric, compared with the paired DeLong test with a t reference "
              "on min(positives, negatives) - 1 degrees of freedom (95% t interval). "
              f"'Beats' is the validation rule (p < {m['accept_p']}); the M6 gate needs "
              f"p < {m['gate_p']} against the single call and the base rate. Brier and Spearman are secondary, by "
              "paired bootstrap, and their p-values run above nominal below about 20 items.", "",
              "| Baseline | AUROC diff (95% CI), p | Brier gain (95% CI), p | Spearman diff (95% CI), p | Beats (p < 0.1) |",
              "|---|---|---|---|---|"]
        for name, c in m["comparisons"].items():
            L.append(f"| {name} | {_dci(c['auroc'])} | {_dci(c['brier'])} | {_dci(c['spearman'])} | "
                     f"{'yes' if c['beats'] else 'no'} |")
    L += ["", "## Gate", ""] + [f"- {'pass' if c['passed'] else 'FAIL'}: {c['detail']}" for c in m["gate"]["checks"]]
    if m["split"] == "validation" and m["acceptance"]:
        L += ["", "Validation acceptance (SPEC 5.3, paired p < 0.1 on AUROC, DeLong t test): " + "; ".join(
            f"{k} {'accepted' if v['accepted'] else 'not accepted'} (p {v['p']:.3f})" for k, v in m["acceptance"].items())
            + "."]
    L += ["", "## Cost per run by role (notional, at API list prices)", "",
          "| Predictor | Role | Model | Calls/run | Tokens/run | of which cache read | of which cache write | $/run |",
          "|---|---|---|---|---|---|---|---|"]
    for name in PREDICTORS:
        for role, r in m["cost"].get(name, {}).get("by_role", {}).items():
            L.append(f"| {name} | {role} | {r['model']} | {r['calls_per_run']:.1f} | {r['tokens_per_run']:.0f} | "
                     f"{r.get('cache_read_tokens_per_run', 0):.0f} | {r.get('cache_write_tokens_per_run', 0):.0f} | "
                     f"{r['usd_per_run']:.4f} |")
    ct = m["cost_target"]
    if ct:
        L += ["", f"Cost target (SPEC 5.2): the hybrid costs {ct['ratio']:.3f} of the all-Opus swarm per run (target "
              f"at most 0.333: {'met' if ct['ratio_ok'] else 'not met'}); AUROC within noise of all-Opus: "
              f"{'yes' if ct['auroc_within_noise'] else 'no'}. {ct['note']}"]
    L += ["", "## Controls (swarm runs on the scored split)", ""]
    for name, c in m["control_pass_rate"].items():
        if c.get("status") == "not run":
            L.append(f"- {name}: controls not run.")
        else:
            L.append(f"- {name}: {c['rate']:.2f} of runs passed all controls (95% CI {c['ci'][0]:.2f} to "
                     f"{c['ci'][1]:.2f}, n {c['n']}); by control: "
                     + ", ".join(f"{k} {v:.2f}" for k, v in c["by_control"].items()) + ".")
    L += ["", "## Who was asked (swarm runs, the dev split's too)", ""]
    L += [f"- {name}: {_who_was_asked(s)}" for name, s in m["segments"].items()]
    L += ["", "Persona replies that could not be used (cut off, refused, empty, not JSON or without an "
          "answer to the purchase question). A prediction fails when "
          f"that is more than 1 in {UNUSABLE_ONE_IN}.", ""]
    L += [f"- {name}: {_unusable_replies(s)}" for name, s in m["persona_replies"].items()]
    lk = m["leakage"]
    L += ["", "## Leakage probe", "",
          f"Models probed: {', '.join(lk['models'])}. {lk['n_probed']} items probed, {lk['n_dropped']} dropped "
          f"(outcome 1: {lk['dropped_by_outcome']['1']}, outcome 0: {lk['dropped_by_outcome']['0']}). Claims of "
          f"knowledge: {lk['claims']}, correct {lk['claims_correct']} (95% CI of accuracy "
          f"{lk['claim_accuracy_ci'][0]:.2f} to {lk['claim_accuracy_ci'][1]:.2f}); unparseable replies: "
          f"{lk['unparseable']}. {lk['note']}"]
    if it["dropped_leakage"]:
        L += ["", "Dropped: " + ", ".join(it["dropped_leakage"]) + " (reasons in leakage.jsonl)."]
    if lk.get("items_with_problems"):
        L += ["", f"A probe model reported a problem with {', '.join(lk['items_with_problems'])} (each problem is in "
              "leakage.jsonl, under that model's answer)."]
    L += ["", "## Calibration (fitted on dev only)", ""]
    for name, c in m["calibration"].items():
        L.append(f"- {name}: Platt p = sigmoid({c['slope']:.3f} * score {c['intercept']:+.3f}) on {c['n_dev']} dev "
                 "runs" + (" (slope <= 0: the swarm score was not positively related to success on dev)."
                           if c["slope"] <= 0 else "."))
    L.append(f"- base rate: dev rate {m['base_rate']['global']:.3f}; by category "
             + ", ".join(f"{k} {v:.3f}" for k, v in m["base_rate"]["by_category"].items()) + ".")
    sc = m["selfcheck"]
    L += ["", "## Harness self-check at this size", ""]
    if sc.get("status") == "not run":
        L.append("Not run, so the gate stays closed: its false-open rate at this size is unverified.")
    else:
        g = sc["gate"]
        L.append(f"Simulated at {sc['n_pos']} positives and {sc['n_neg']} negatives (seed {sc['seed']}). AUROC 95% CI "
                 f"coverage over {sc['worlds']} worlds: "
                 + ", ".join(f"{v:.3f} at true AUROC {k}" for k, v in sc["auroc_coverage"].items())
                 + f" (band {sc['coverage_band'][0]:.3f} to {sc['coverage_band'][1]:.3f}). Over {sc['fpr_worlds']} "
                 f"worlds each: the paired test's false-positive rate at p < {m['accept_p']} with continuous scores "
                 f"is {sc['paired_fpr']:.3f}; power at p < {g['p_level']} to detect AUROC "
                 f"{sc['power']['auroc_from']:.2f} -> {sc['power']['auroc_to']:.2f} is {sc['power']['rate']:.2f}.")
        L += ["", f"Gate false-open rate at p < {g['p_level']} when a baseline is exactly as good as the hybrid "
              f"(bound {g['bound']}; flagged only when credibly above it):", "",
              "| Null world | Baseline levels | Hybrid levels | Rate (95% CI) | Above bound |", "|---|---|---|---|---|"]
        for k, v in g["false_open"].items():
            L.append(f"| {k} | {v['baseline_levels']} | {v['hybrid_levels']} | {v['rate']:.3f} ({v['ci'][0]:.3f} to "
                     f"{v['ci'][1]:.3f}) | {'YES' if v['above_bound'] else 'no'} |")
        L += ["", "Within bounds." if sc["ok"] else
              "SELF-CHECK FAILED, so the gate stays closed and the intervals and p-values above are suspect: " +
              "; ".join(selfcheck_problems(sc)) + "."]
    L += ["", "## Caveats", "",
          "- Small sets give wide intervals and low power; a closed gate can mean 'not enough items' as well as "
          "'not better'. The self-check above gives the power at this size.",
          "- Bootstrap intervals for AUROC near 0 or 1 with few items are unreliable (marked *).",
          "- Dollar figures are notional, at API list prices; runs on a Claude subscription are billed by plan.",
          "- The leakage probe only removes outcomes a model admits to knowing; silent memorisation is not ruled out.",
          ""]
    return "\n".join(L)
