"""Review-gate model check for the dream pass (SPEC 4.3 step 7, section 7 "formal (light)"; PLAN T5.2).

Two checkers of one design:

1. explore(): breadth-first search of every reachable state of specs/dream_gate.tla, transliterated action by action
   (TLC needs tla2tools.jar, which is not on this machine; the .tla and .cfg are ready for it). Every mutation switch
   of the spec must yield a counterexample to the property it names, so the checker is shown to bite.
2. GateMachine: a Hypothesis RuleBasedStateMachine that drives the real code (MemoryStore, dream, approve, reject;
   real SQLite and files; only the model is scripted) and checks the same properties on the real store after every
   step.

Properties, each tied to the failure it prevents:
- NoApplyWithoutApproval: a dream pass (or the model) changes a note's body, deletes it or promotes it on its own.
- ApplyAtMostOnce: a double approval applies a change twice.
- NoStaleApply: an approval applies a change drafted against a note that has since changed (lost update).
- GatedChangesApproved: an auto step (dedupe, link repair, marks) quietly edits a gated field.
- TerminalStable: an applied, rejected or stale proposal is reopened or flipped, so a decision does not stick.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter, deque
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from hypothesis import settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule

from ideasim import dream
from ideasim.gateway import Budget, Gateway, Reply, ScriptedBackend
from ideasim.memory import MEMORY_MAX_BYTES, MEMORY_MAX_LINES, PROMOTABLE, Evidence, MemoryStore

SPEC = Path(__file__).resolve().parent.parent / "specs"

# --- 1. the abstract model, as in specs/dream_gate.tla ---------------------------------------------------------

FLAGS = ("DreamAppliesGated", "ApproveIgnoresPrecondition", "ApproveTwice", "RejectAfterApply", "AutoTouchesGated",
         "ReopenStale")
TERMINAL = frozenset({"applied", "rejected", "stale"})
ACTIONS = ("Draft", "Apply", "Approve", "Reject", "DreamAuto", "OwnerEdit", "Revalidate", "DreamApply", "Reopen",
           "QuietPass")


@dataclass(frozen=True)
class S:
    ver: tuple        # content version per note
    status: tuple     # per proposal: none | waiting | applied | rejected | stale
    target: tuple     # per proposal: note index
    base: tuple       # per proposal: the target's version when drafted (its precondition)
    approved: frozenset
    applies: tuple    # per proposal: times its change was applied (capped at 2)
    hist: frozenset   # (note, proposal) for every gated change the dream machinery made
    bad_apply: bool   # some apply happened while the target's version differed from the proposal's base
    rogue: bool       # an auto step changed a gated field


def _set(t: tuple, i: int, v) -> tuple:
    return t[:i] + (v,) + t[i + 1:]


def init(n: int, p: int) -> S:
    return S((0,) * n, ("none",) * p, (0,) * p, (0,) * p, frozenset(), (0,) * p, frozenset(), False, False)


def _apply(s: S, p: int, max_ver: int) -> S | None:
    n = s.target[p]
    if s.ver[n] >= max_ver:
        return None
    return replace(s, ver=_set(s.ver, n, s.ver[n] + 1), applies=_set(s.applies, p, min(2, s.applies[p] + 1)),
                   status=_set(s.status, p, "applied"), hist=s.hist | {(n, p)},
                   bad_apply=s.bad_apply or s.ver[n] != s.base[p])


def successors(s: S, flags: frozenset, max_ver: int) -> list[tuple[str, S]]:
    out = [("QuietPass", s)]
    for p in range(len(s.status)):
        st_ = s.status[p]
        if st_ == "none":
            for n in range(len(s.ver)):
                out.append((f"Draft(p{p},n{n})", replace(s, status=_set(s.status, p, "waiting"),
                                                           target=_set(s.target, p, n), base=_set(s.base, p, s.ver[n]))))
        if st_ == "waiting" or ("ApproveTwice" in flags and st_ == "applied"):
            a = replace(s, approved=s.approved | {p})
            if s.ver[s.target[p]] == s.base[p] or "ApproveIgnoresPrecondition" in flags:
                t = _apply(a, p, max_ver)
                if t is not None:
                    out.append((f"Approve(p{p})", t))
            else:
                out.append((f"Approve(p{p})", replace(a, status=_set(s.status, p, "stale"))))
        if st_ == "waiting" or ("RejectAfterApply" in flags and st_ == "applied"):
            out.append((f"Reject(p{p})", replace(s, status=_set(s.status, p, "rejected"))))
        if st_ == "waiting" and s.ver[s.target[p]] != s.base[p]:
            out.append((f"Revalidate(p{p})", replace(s, status=_set(s.status, p, "stale"))))
        if "DreamAppliesGated" in flags and st_ == "waiting":
            t = _apply(s, p, max_ver)
            if t is not None:
                out.append((f"DreamApply(p{p})", t))
        if "ReopenStale" in flags and st_ == "stale":
            out.append((f"Reopen(p{p})", replace(s, status=_set(s.status, p, "waiting"))))
    for n in range(len(s.ver)):
        if s.ver[n] < max_ver:
            bumped = _set(s.ver, n, s.ver[n] + 1)
            out.append((f"DreamAuto(n{n})", replace(s, ver=bumped, rogue=s.rogue or "AutoTouchesGated" in flags)))
            out.append((f"OwnerEdit(n{n})", replace(s, ver=bumped)))
    return out


INVARIANTS = {
    "TypeOK": lambda s: all(st_ in ("none", "waiting", "applied", "rejected", "stale") for st_ in s.status)
                        and all(0 <= a <= 2 for a in s.applies),
    "NoApplyWithoutApproval": lambda s: all(a == 0 or p in s.approved for p, a in enumerate(s.applies)),
    "ApplyAtMostOnce": lambda s: all(a <= 1 for a in s.applies),
    "NoStaleApply": lambda s: not s.bad_apply,
    "GatedChangesApproved": lambda s: all(p in s.approved for _, p in s.hist) and not s.rogue,
    "AppliedWasApproved": lambda s: all(st_ != "applied" or p in s.approved for p, st_ in enumerate(s.status)),
}
ACTION_PROPERTIES = {
    "TerminalStable": lambda s, t: all(a not in TERMINAL or b == a for a, b in zip(s.status, t.status)),
}


@dataclass
class Explored:
    states: int
    transitions: int
    violations: dict  # property -> shortest trace (list of action names)


def explore(flags=frozenset(), notes: int = 2, props: int = 3, max_ver: int = 2) -> Explored:
    """Every reachable state, breadth first, so each counterexample found is a shortest one."""
    s0 = init(notes, props)
    parent: dict[S, tuple[S | None, str]] = {s0: (None, "Init")}
    queue, transitions, violations = deque([s0]), 0, {}

    def trace(s: S, last: str | None = None) -> list[str]:
        out = [last] if last else []
        while s is not None:
            s, a = parent[s]
            out.append(a)
        return out[::-1]

    while queue:
        s = queue.popleft()
        for name, ok in INVARIANTS.items():
            if name not in violations and not ok(s):
                violations[name] = trace(s)
        for action, t in successors(s, frozenset(flags), max_ver):
            transitions += 1
            for name, ok in ACTION_PROPERTIES.items():
                if name not in violations and not ok(s, t):
                    violations[name] = trace(s, action)
            if t not in parent:
                parent[t] = (s, action)
                queue.append(t)
    return Explored(len(parent), transitions, violations)


def test_gate_model_holds_in_every_reachable_state():
    r = explore()
    assert r.violations == {}
    assert r.states > 10_000  # the bound is not trivially small (2 notes, 3 proposals, 3 versions)


@pytest.mark.parametrize("flags,prop", [
    ({"DreamAppliesGated"}, "NoApplyWithoutApproval"),
    ({"ApproveIgnoresPrecondition"}, "NoStaleApply"),
    # A second approval of an applied proposal finds its version moved, so it goes stale instead of re-applying:
    # the precondition is a second guard. Alone the switch breaks TerminalStable; with the precondition also off,
    # the change applies twice.
    ({"ApproveTwice"}, "TerminalStable"),
    ({"ApproveTwice", "ApproveIgnoresPrecondition"}, "ApplyAtMostOnce"),
    ({"RejectAfterApply"}, "TerminalStable"),
    ({"AutoTouchesGated"}, "GatedChangesApproved"),
    ({"ReopenStale"}, "TerminalStable"),
])
def test_each_mutation_switch_is_caught(flags, prop):
    r = explore(frozenset(flags))
    assert prop in r.violations, (flags, sorted(r.violations))
    assert 2 <= len(r.violations[prop]) <= 6  # BFS gives a short counterexample


def test_spec_and_checker_stay_in_step():
    tla = (SPEC / "dream_gate.tla").read_text()
    cfg = (SPEC / "dream_gate.cfg").read_text()
    defined = set(re.findall(r"^(\w+)(?:\([^)]*\))?\s*==", tla, re.M))
    for a in ACTIONS:
        assert a in defined, f"action {a} is not in the spec"
    words = re.sub(r"\\\*.*", "", cfg).split()
    inv = words[words.index("INVARIANTS") + 1: words.index("PROPERTIES")]
    props = words[words.index("PROPERTIES") + 1:]
    assert set(inv) == set(INVARIANTS) and set(props) == set(ACTION_PROPERTIES)
    assert set(inv) | set(props) <= defined
    for f in FLAGS:
        assert re.search(rf"\b{f}\s*=\s*FALSE\b", cfg), f"{f} must be FALSE in the checked config"
        assert f in tla


# --- 2. the real code against the same properties -------------------------------------------------------------

POOL = ["Consumers object to the price.", "consumers object to THE price", "Consumers do not object to the price.",
        "Engineers love offline maps.", "Travellers pay $20.", "Engineers want an API."]
SAYINGS = ["the price is too high for me", "I would pay for this today", "offline maps matter on trains",
           "not worth it", "I want an API first", "too expensive, sorry"]


def scripted_model(machine: "GateMachine") -> Gateway:
    def h(*parts) -> int:
        return int(hashlib.sha256(json.dumps([machine.seed, *parts]).encode()).hexdigest(), 16)

    def between(text: str, tag: str) -> str:
        return re.search(rf"<{tag}>\n(.*?)\n</{tag}>", text, re.S).group(1)

    def fn(req):
        if req.role == "dream":
            notes = json.loads(between(req.prompt, "notes"))
            props = []
            for n in notes:
                good = [{"run_id": e["run_id"], "offset": e["offset"], "quote": e["quote"]}
                        for e in n["evidence"] if e["checks"]]
                good += [{"run_id": c["run_id"], "offset": c["offset"], "quote": c["event"][:10]}
                         for c in n.get("context", []) if c["event"][:10].strip()]
                k = h(n["id"], n["body"]) % 6
                if k == 0 and good:
                    props.append({"kind": "edit", "note": n["id"], "body": n["body"] + " Checked.", "evidence": good[:1]})
                elif k == 1 and good:
                    props.append({"kind": "delete", "note": n["id"], "evidence": good[:1]})
                elif k == 2:
                    props.append({"kind": "promote", "note": n["id"]})
                elif k == 3 and len(notes) > 1:  # mostly a merge the script checks pass, sometimes any shown note
                    peers = [m for m in notes if m["id"] != n["id"] and m["source_type"] == n["source_type"]
                             and m["status"] == "active"]
                    pool = peers if peers and h("peer", n["id"]) % 4 else notes
                    props.append({"kind": "merge", "note": n["id"], "into": pool[h("into", n["id"]) % len(pool)]["id"]})
            return Reply(json.dumps({"proposals": props}), 80, 40)
        ps = json.loads(between(req.prompt, "proposals"))
        return Reply(json.dumps({"decisions": [{"id": p["id"], "accept": h("j", p["id"]) % 4 != 0, "reason": "m"}
                                               for p in ps]}), 40, 20)
    return Gateway(backend=ScriptedBackend(fn), budget=Budget(usd=1e9))


class GateMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.dir = Path(tempfile.mkdtemp(prefix="dream-gate-"))
        self.store = MemoryStore(self.dir / "memory")
        self.gw = scripted_model(self)
        self.seed = 0
        self.day = 0
        self.events: list[tuple[str, int, str]] = []
        self.bodies: dict[int, str] = {}      # a note's body changes only by owner edit or an approved edit/pattern
        self.may_delete: set[int] = set()     # notes the owner deleted through approve
        self.may_promote: set[int] = set()    # owner promotions, approved promotes and patterns
        self.approved: set[str] = set()       # proposals approve() applied
        self.closed: dict[str, str] = {}      # terminal statuses seen
        self.seen_evidence: set = set()
        self.redacted: set[tuple[str, int]] = set()  # events the owner redacted (and has not put back)

    def teardown(self):
        self.store.db.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    @property
    def now(self) -> str:
        return f"2026-12-{8 + self.day:02d}T00:00:00Z"

    def _notes(self) -> list[dict]:
        return self.store.all_notes()

    def _live(self, e: int) -> tuple[str, int, str] | None:
        """An event that still says what it said (quotes from it check), or None when every event is redacted."""
        live = [x for x in self.events if (x[0], x[1]) not in self.redacted]
        return live[e % len(live)] if live else None

    # --- the world: runs, notes and the owner's own edits ---
    @initialize(notes=st.lists(st.tuples(st.integers(0, 11), st.sampled_from(POOL), st.sampled_from(["run", "owner"])),
                               min_size=2, max_size=6))
    def two_runs_and_some_notes(self, notes):
        """Start from a store with material, so most steps exercise the gate rather than build up to it: two runs
        where every persona answered (segment scores differ, so patterns can be mined) and a few cited notes."""
        for run in (0, 1):
            for i, said in enumerate(SAYINGS):
                seg = ("Consumers", "Engineers")[i % 2]
                self.persona_answers(run, seg, i, 1.5 if seg == "Consumers" else 4.0)
        for e, body, source in notes:
            self.note(e, body, source, None)

    @rule(run=st.integers(0, 1), seg=st.sampled_from(["Consumers", "Engineers"]), i=st.integers(0, 5),
          score=st.floats(1, 5).map(lambda x: round(x, 1)))
    def persona_answers(self, run, seg, i, score):
        rid = f"run-{run}"
        off = self.store.append_event(rid, {"type": "answer", "variant": "base", "offer": "Solo", "persona": f"p{i}",
                                            "segment": seg, "question": "q_intent", "text": SAYINGS[i], "score": score})
        self.events.append((rid, off, SAYINGS[i]))

    @precondition(lambda self: self.events)
    @rule(e=st.integers(0, 10**6), body=st.sampled_from(POOL), source=st.sampled_from(["run", "owner", "seed"]),
          expires=st.sampled_from([None, None, "2026-12-10T00:00:00Z"]))
    def note(self, e, body, source, expires):
        if self._live(e) is None:
            return
        rid, off, text = self._live(e)
        nid = self.store.add_note("pricing", body, [Evidence(rid, off, text[:9])], source, expires_at=expires)
        self.bodies[nid] = body

    @precondition(lambda self: self.events)
    @rule(e=st.integers(0, 10**6), body=st.sampled_from(POOL), shifted=st.booleans())
    def legacy_note(self, e, body, shifted):
        rid, off, text = self.events[e % len(self.events)]
        quote = text[:9] if shifted else "never said"
        with self.store.db:
            nid = self.store.db.execute("INSERT INTO notes(topic, body, source_type, updated_seq) VALUES (?,?,?,?)",
                                        ("pricing", body, "run", self.store._seq())).lastrowid
            self.store.db.execute("INSERT INTO evidence(note_id, run_id, offset, quote) VALUES (?,?,?,?)",
                                  (nid, rid, off + 1, quote))
            self.store.db.execute("INSERT INTO notes_fts(rowid, topic, body) VALUES (?,?,?)", (nid, "pricing", body))
        self.bodies[nid] = body

    @precondition(lambda self: self.bodies)
    @rule(i=st.integers(0, 10**6))
    def owner_promotes(self, i):
        n = self._notes()[i % len(self._notes())]
        if n["source_type"] in PROMOTABLE and n["status"] == "active":
            self.store.promote(n["id"])
            self.may_promote.add(n["id"])

    @precondition(lambda self: self.bodies and self.events)
    @rule(i=st.integers(0, 10**6), e=st.integers(0, 10**6))
    def owner_edits(self, i, e):
        n = self._notes()[i % len(self._notes())]
        if self._live(e) is None:
            return
        rid, off, text = self._live(e)
        body = f"Owner rewrote note {n['id']} on day {self.day}."
        self.store.update_body(n["id"], body, [Evidence(rid, off, text[-6:])])
        self.bodies[n["id"]] = body

    @precondition(lambda self: self.events)
    @rule(e=st.integers(0, 10**6), restore=st.booleans())
    def owner_redacts_an_event(self, e, restore):
        """The owner redacts a transcript line, or puts it back word for word. Quotes citing it stop (or start again)
        checking: a waiting change resting on them must not apply, and a stale one must stay stale."""
        rid, off, text = self.events[e % len(self.events)]
        self._set_text(rid, off, text if restore else "[redacted]")

    @rule(i=st.integers(0, 10**6))
    def owner_redacts_a_quote_approves_then_puts_it_back(self, i):
        """Redact the event a waiting change quotes and approve the change: nothing applies, it goes stale. Then put
        the event back word for word: the decision must stick through later passes (decisions_stick). A separate rule
        because independent rules rarely line up in this order."""
        waiting = [p for p in dream.proposals(self.store, "waiting") if p["evidence"]
                   and (p["evidence"][0]["run_id"], p["evidence"][0]["offset"]) not in self.redacted
                   and p["evidence"][0]["quote"] not in "[redacted]"]
        if not waiting:  # (a change drafted or mined while its event was redacted quotes "[redacted]" itself, and
            return       # redacting that event again makes the quote check again, put back or not)
        p = waiting[i % len(waiting)]
        key = (p["evidence"][0]["run_id"], p["evidence"][0]["offset"])
        original = next(text for rid, off, text in self.events if (rid, off) == key)
        self._set_text(*key, "[redacted]")
        assert not self._precondition_holds(p)
        assert dream.approve(self.store, p["id"], now=self.now) == "stale"
        self._set_text(*key, original)

    def _set_text(self, rid: str, off: int, text: str) -> None:
        p = self.store.root / "transcripts" / f"{rid}.jsonl"
        lines = p.read_text().splitlines()
        ev = json.loads(lines[off])
        ev["text"] = text
        lines[off] = json.dumps(ev, sort_keys=True)  # as MemoryStore.append_event writes it
        p.write_text("\n".join(lines) + "\n")
        live = any(text == t for r, o, t in self.events if (r, o) == (rid, off))
        (self.redacted.discard if live else self.redacted.add)((rid, off))

    @rule()
    def a_day_passes(self):
        self.day = min(self.day + 1, 20)

    # --- the dream pass and the owner's review ---
    @rule(force=st.booleans(), seed=st.integers(0, 2**16))
    def dream_pass(self, force, seed):
        self.seed = seed
        res = dream.dream(self.store, self.gw, now=self.now, force=force)
        assert res.status in ("quiet", "done")
        if res.status == "done":  # a pass that ran revalidated the ledger: nothing left waiting that cannot apply
            for p in dream.proposals(self.store, "waiting"):
                assert self._precondition_holds(p), f"{p['id']} still waits though its precondition fails"

    @rule(i=st.integers(0, 10**6))
    def owner_approves(self, i):
        waiting = dream.proposals(self.store, "waiting")
        if not waiting:
            return
        p = waiting[i % len(waiting)]
        expect = self._precondition_holds(p)
        out = dream.approve(self.store, p["id"], now=self.now)
        assert out == ("applied" if expect else "stale"), (p["kind"], p["payload"], out)
        if out != "applied":
            return
        self.approved.add(p["id"])
        pl = p["payload"]
        if p["kind"] == "edit":
            self.bodies[pl["note"]] = pl["body"]
        elif p["kind"] == "delete":
            self.may_delete.add(pl["note"])
        elif p["kind"] == "promote":
            self.may_promote.add(pl["note"])
        elif p["kind"] == "pattern":
            target = pl["replaces"]["note"] if pl["replaces"] else max(n["id"] for n in self._notes())
            self.bodies[target] = pl["body"]
            self.may_promote.add(target)

    @precondition(lambda self: self.events)
    @rule(i=st.integers(0, 10**6), e=st.integers(0, 10**6))
    def owner_edits_a_waiting_target_then_approves(self, i, e):
        """The owner edits a note while a change to it waits, then approves the change: nothing applies, it goes stale.
        A separate rule because three independent rules rarely line up in this order."""
        waiting = [p for p in dream.proposals(self.store, "waiting") if "note" in p["payload"]]
        if not waiting:
            return
        p = waiting[i % len(waiting)]
        nid = p["payload"]["note"]
        if self._live(e) is None:
            return
        rid, off, text = self._live(e)
        body = f"Owner rewrote note {nid} while {p['id']} waited."
        self.store.update_body(nid, body, [Evidence(rid, off, text[-6:])])
        self.bodies[nid] = body
        assert not self._precondition_holds(p)
        assert dream.approve(self.store, p["id"], now=self.now) == "stale"

    @precondition(lambda self: self.events)
    @rule(i=st.integers(0, 10**6), e=st.integers(0, 10**6))
    def owner_edits_a_merge_target_then_approves(self, i, e):
        """The owner edits the note a waiting merge would go into, then approves the merge: nothing merges, it goes
        stale. The rule above edits the merged note; the target is the other half of a merge's precondition."""
        waiting = [p for p in dream.proposals(self.store, "waiting") if p["kind"] == "merge"]
        if not waiting or self._live(e) is None:
            return
        p = waiting[i % len(waiting)]
        into = p["payload"]["into"]
        rid, off, text = self._live(e)
        body = f"Owner rewrote note {into} while {p['id']} waited."
        self.store.update_body(into, body, [Evidence(rid, off, text[-6:])])
        self.bodies[into] = body
        assert not self._precondition_holds(p)
        assert dream.approve(self.store, p["id"], now=self.now) == "stale"

    @precondition(lambda self: self.events)
    @rule(i=st.integers(0, 10**6), e=st.integers(0, 10**6))
    def owner_touches_a_waiting_pattern_note_then_approves(self, i, e):
        """The owner edits the note a waiting pattern would refresh, or writes a note under the topic a new pattern
        note would take, then approves the pattern: nothing lands, it goes stale."""
        waiting = [p for p in dream.proposals(self.store, "waiting") if p["kind"] == "pattern"]
        if not waiting or self._live(e) is None:
            return
        p = waiting[i % len(waiting)]
        pl = p["payload"]
        rid, off, text = self._live(e)
        body = f"Owner wrote on {pl['topic']} while {p['id']} waited."
        if pl["replaces"] is None:
            nid = self.store.add_note(pl["topic"], body, [Evidence(rid, off, text[:9])], "owner")
        else:
            nid = pl["replaces"]["note"]
            self.store.update_body(nid, body, [Evidence(rid, off, text[-6:])])
        self.bodies[nid] = body
        assert not self._precondition_holds(p)
        assert dream.approve(self.store, p["id"], now=self.now) == "stale"

    @precondition(lambda self: self.events)
    @rule(i=st.integers(0, 10**6), e=st.integers(0, 10**6), into=st.booleans(), seed=st.integers(0, 2**16))
    def owner_moves_a_waiting_target_then_a_pass_runs(self, i, e, into, seed):
        """The owner changes what a waiting change would land on (its note, either note of a merge, a pattern's note,
        or the topic a new pattern note would take), and a pass runs before any approval: the pass marks the change
        stale, whatever its kind. The rules above approve at once and never let a pass revalidate first; `owner_edits`,
        then `dream_pass`, only rarely hits a note that a waiting change names."""
        waiting = dream.proposals(self.store, "waiting")
        if not waiting or self._live(e) is None:
            return
        p = waiting[i % len(waiting)]
        pl = p["payload"]
        rid, off, text = self._live(e)
        if p["kind"] == "pattern" and pl["replaces"] is None:
            body = f"Owner wrote on {pl['topic']} while {p['id']} waited."
            nid = self.store.add_note(pl["topic"], body, [Evidence(rid, off, text[:9])], "owner")
        else:
            nid = (pl["replaces"]["note"] if p["kind"] == "pattern"
                   else pl["into"] if p["kind"] == "merge" and into else pl["note"])
            body = f"Owner rewrote note {nid} while {p['id']} waited."
            self.store.update_body(nid, body, [Evidence(rid, off, text[-6:])])
        self.bodies[nid] = body
        assert not self._precondition_holds(p)
        self.seed = seed
        res = dream.dream(self.store, self.gw, now=self.now, force=True)
        assert p["id"] in res.staled, f"{p['kind']} {p['id']} still waits after its target moved and a pass ran"
        assert [q["status"] for q in dream.proposals(self.store) if q["id"] == p["id"]] == ["stale"]

    def _precondition_holds(self, p: dict) -> bool:
        """Independent of dream._precondition: the target is exactly as drafted and the quotes still check."""
        pl = p["payload"]
        if not all(self.store.check_evidence(Evidence(e["run_id"], e["offset"], e["quote"])) for e in p["evidence"]):
            return False
        if p["kind"] == "pattern":
            cur = [n for n in self.store.all_notes("active") if n["topic"] == pl["topic"]]
            if pl["replaces"] is None:
                ok = not cur
            else:
                ok = bool(cur) and cur[0]["id"] == pl["replaces"]["note"] and cur[0]["body"] == pl["replaces"]["body"]
            mined = {m["key"]: m["body"] for m in dream.mine_patterns(self.store)}
            return ok and mined.get(pl["key"]) == pl["body"]
        n = self.store.get_note(pl["note"])
        same = {k: n[k] for k in pl["before"]} == pl["before"]
        if p["kind"] == "merge":
            k = self.store.get_note(pl["into"])
            return same and {x: k[x] for x in pl["into_before"]} == pl["into_before"] and n["status"] == "active" \
                and k["status"] == "active" and n["source_type"] == k["source_type"]
        if p["kind"] == "promote":
            return same and n["status"] == "active" and n["source_type"] in PROMOTABLE and not n["promoted"]
        if p["kind"] == "delete":
            return same and n["status"] != "deleted"
        return same

    @rule(i=st.integers(0, 10**6))
    def owner_rejects(self, i):
        waiting = dream.proposals(self.store, "waiting")
        if waiting:
            dream.reject(self.store, waiting[i % len(waiting)]["id"], reason="not convinced")

    @rule(i=st.integers(0, 10**6))
    def approving_a_closed_proposal_fails(self, i):
        closed = [p for p in dream.proposals(self.store) if p["status"] != "waiting"]
        if not closed:
            return
        p = closed[i % len(closed)]
        before = (self._notes(), dream.proposals(self.store))
        with pytest.raises(dream.ProposalError):
            dream.approve(self.store, p["id"], now=self.now)
        with pytest.raises(dream.ProposalError):
            dream.reject(self.store, p["id"], reason="late")
        assert (self._notes(), dream.proposals(self.store)) == before

    # --- the properties, after every step ---
    @invariant()
    def bodies_change_only_through_the_owner(self):
        for n in self._notes():
            assert n["id"] in self.bodies, f"note {n['id']} appeared without an approval"
            assert n["body"] == self.bodies[n["id"]], f"note {n['id']} body changed without approval"

    @invariant()
    def deletes_and_promotions_only_through_approval(self):
        for n in self._notes():
            if n["status"] == "deleted":
                assert n["id"] in self.may_delete
            if n["promoted"]:
                assert n["id"] in self.may_promote
            assert n["status"] in ("active", "merged", "stale", "wrong", "deleted")

    @invariant()
    def merges_and_marks_have_a_cause(self):
        """A note is merged only by an applied dedupe row or an approved model merge, into the note that row names;
        stale only by an applied mark_stale row once it has expired; wrong only by an applied mark_wrong row. A pass
        that lands a gated model merge or delete as a status change breaks this."""
        rows = dream.proposals(self.store)
        merges = {(p["payload"]["note"], p["payload"]["into"]) for p in rows if p["kind"] in ("dedupe", "merge")
                  and (p["status"] == "applied" if p["kind"] == "dedupe" else p["id"] in self.approved)}
        marks = {(p["payload"]["note"], p["payload"]["to"]) for p in rows
                 if p["kind"] in ("mark_stale", "mark_wrong") and p["status"] == "applied"}
        for n in self._notes():
            if n["status"] == "merged":
                assert (n["id"], n["merged_into"]) in merges, f"note {n['id']} merged without a cause"
            elif n["status"] in ("stale", "wrong"):
                assert (n["id"], n["status"]) in marks, f"note {n['id']} went {n['status']} without a cause"
            if n["status"] == "stale":
                assert n["expires_at"] is not None and n["expires_at"] <= self.now, (n["id"], n["expires_at"])

    @invariant()
    def gated_rows_apply_only_after_approval(self):
        for p in dream.proposals(self.store):
            assert p["kind"] in dream.AUTO_KINDS + dream.GATED_KINDS
            if p["kind"] in dream.GATED_KINDS and p["status"] == "applied":
                assert p["id"] in self.approved, f"{p['id']} applied without approval"
            if p["kind"] in dream.AUTO_KINDS:
                assert p["status"] == "applied"

    @invariant()
    def decisions_stick(self):
        for p in dream.proposals(self.store):
            if p["id"] in self.closed:
                assert p["status"] == self.closed[p["id"]], f"{p['id']} left {self.closed[p['id']]}"
            elif p["status"] in TERMINAL:
                self.closed[p["id"]] = p["status"]

    @invariant()
    def each_change_is_filed_once(self):
        """Ids are content hashes: the same gated change (kind, payload, evidence) is in the ledger at most once, so the
        owner is never asked twice about a change already waiting or decided. Per-pass ids break this when a pass
        drafts again a change it filed before."""
        seen = Counter((p["kind"], json.dumps(p["payload"], sort_keys=True), json.dumps(p["evidence"], sort_keys=True))
                       for p in dream.proposals(self.store) if p["kind"] in dream.GATED_KINDS)
        assert all(c == 1 for c in seen.values()), [k[:2] for k, c in seen.items() if c > 1]

    @invariant()
    def evidence_is_append_only(self):
        rows = set(self.store.db.execute("SELECT note_id, run_id, offset, quote FROM evidence").fetchall())
        assert self.seen_evidence <= rows, "an evidence row disappeared"
        self.seen_evidence = rows

    @invariant()
    def memory_md_lists_only_promoted_notes(self):
        md = (self.store.root / "MEMORY.md").read_text()
        for nid in (int(x) for x in re.findall(r"\(note (\d+)\)$", md, re.M)):
            n = self.store.get_note(nid)
            assert n["promoted"] and n["status"] == "active" and nid in self.may_promote, f"note {nid} in MEMORY.md"

    @invariant()
    def memory_md_within_budget(self):
        md = (self.store.root / "MEMORY.md").read_bytes()
        assert md.count(b"\n") <= MEMORY_MAX_LINES and len(md) <= MEMORY_MAX_BYTES


GateMachine.TestCase.settings = settings(max_examples=200, stateful_step_count=40, deadline=None)
TestGateMachine = GateMachine.TestCase
