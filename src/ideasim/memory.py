"""Local memory store: plain files plus SQLite with FTS5. Replaces a cloud memory service; nothing leaves the machine.

Layout under `root`:
  MEMORY.md                    small top file loaded every run (<= 200 lines and 25 KB)
  notes/<topic>.md             notes written during runs (export of the db)
  wiki/<subject>.md            pages built by the dream pass
  transcripts/<run_id>.jsonl   append-only event log, the source of truth
  ideasim.db                   notes, evidence, chunks, runs, proposals, dream_runs

Every note carries evidence: (run id, event offset, a quote that appears in that event). Notes from seed docs,
tool output or web pages keep their source type and can never be promoted into MEMORY.md. Nor can a run or owner
note that repeats such data: one whose topic, body or any evidence quote shares LAUNDER_SPAN or more characters in a
row with a seed, tool or web chunk, capitals and spacing aside (a persona that obeys an injected seed line repeats it
in run data). A shorter line, or the same thing in other words, passes this check: what stops it is the owner, who
approves every promotion the dream pass proposes.

A change that alters what MEMORY.md lists marks it dirty (meta key MEMORY_DIRTY_KEY) in the change's own transaction;
the render after the commit clears the mark, and opening a store with the mark set renders MEMORY.md again. So a
crash between the commit and the render never leaves MEMORY.md behind the store.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from .gateway import no_lone_surrogates

SOURCE_TYPES = ("owner", "run", "seed", "tool", "web")
PROMOTABLE = ("owner", "run")
MEMORY_MAX_LINES = 200
MEMORY_MAX_BYTES = 25 * 1024
LAUNDER_SPAN = 40                    # characters in a row a promoted note may not share with seed, tool or web data
MEMORY_DIRTY_KEY = "memory_md.dirty"  # meta key: set while MEMORY.md may be behind the store

SCHEMA = """
CREATE TABLE IF NOT EXISTS notes (
  id INTEGER PRIMARY KEY,
  topic TEXT NOT NULL,
  body TEXT NOT NULL,
  source_type TEXT NOT NULL CHECK (source_type IN ('owner','run','seed','tool','web')),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','stale','wrong','merged','deleted')),
  promoted INTEGER NOT NULL DEFAULT 0,
  merged_into INTEGER REFERENCES notes(id),
  expires_at TEXT,
  updated_seq INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS evidence (
  id INTEGER PRIMARY KEY,
  note_id INTEGER NOT NULL REFERENCES notes(id),
  run_id TEXT NOT NULL,
  offset INTEGER NOT NULL,
  quote TEXT NOT NULL CHECK (length(trim(quote)) > 0),
  UNIQUE (note_id, run_id, offset, quote)
);
CREATE INDEX IF NOT EXISTS evidence_note ON evidence(note_id);
CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(topic, body);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY,
  doc_sha256 TEXT NOT NULL,
  doc_path TEXT NOT NULL,
  idx INTEGER NOT NULL,
  text TEXT NOT NULL,
  source_type TEXT NOT NULL,
  UNIQUE (doc_sha256, idx)
);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(text);
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, idea_sha256 TEXT, seed INTEGER, report_sha256 TEXT,
  usd REAL, tokens INTEGER, flagged TEXT);
CREATE TABLE IF NOT EXISTS personas (run_id TEXT, persona_id TEXT, segment TEXT, spec TEXT,
  PRIMARY KEY (run_id, persona_id));
CREATE TABLE IF NOT EXISTS answers (run_id TEXT, persona_id TEXT, arm TEXT, question_id TEXT, text TEXT,
  score REAL, PRIMARY KEY (run_id, persona_id, arm, question_id));
CREATE TABLE IF NOT EXISTS proposals (id TEXT PRIMARY KEY, dream_run TEXT, kind TEXT, payload TEXT,
  evidence TEXT, status TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting','applied','rejected','stale')),
  reason TEXT);
CREATE TABLE IF NOT EXISTS dream_runs (id TEXT PRIMARY KEY, notes_checked INTEGER, changes INTEGER,
  tokens INTEGER, usd REAL, summary TEXT);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


class NoEvidence(ValueError):
    pass


class NotPromotable(PermissionError):
    pass


class Evidence(NamedTuple):
    run_id: str
    offset: int
    quote: str


def _event_text(event: dict) -> str:
    t = event.get("text")
    return t if isinstance(t, str) else json.dumps(event, sort_keys=True)


_STOP_WORDS = frozenset(
    "a an and are as at be by for from in is it of on or our that the this to with you your "
    "we us they them their he she him his her its me my "
    # what an apostrophe leaves behind ("Founder's", "don't", "we've"): the tokenizer splits there too
    "ll re ve don doesn didn isn aren wasn weren won wouldn couldn shouldn hasn haven hadn can".split())


def _fts_query(q: str, any_word: bool = False) -> str:
    """An FTS5 query for the words of q, each quoted: all of them must match, or (any_word) any one that is a word of
    the idea: not a stop word, not a single character and not a bare number. No words left: '""', which matches
    nothing."""
    words = re.findall(r"\w+", q)
    if any_word:
        keep = (w.lower() for w in words if len(w) > 1 and not w.isdigit() and w.lower() not in _STOP_WORDS)
        return " OR ".join(f'"{w}"' for w in dict.fromkeys(keep)) or '""'
    return " ".join(f'"{w}"' for w in words) or '""'


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "misc"


def _grams(text: str) -> set[str]:
    """Every LAUNDER_SPAN-character run of a text without its capitals, with its spacing as written and with runs of
    whitespace folded to one space. Two texts share LAUNDER_SPAN or more characters in a row (in either form) exactly
    when their sets meet."""
    low = text.casefold()
    return {t[i:i + LAUNDER_SPAN] for t in (low, " ".join(low.split())) for i in range(len(t) - LAUNDER_SPAN + 1)}


class MemoryStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        for d in ("notes", "wiki", "transcripts"):
            (self.root / d).mkdir(parents=True, exist_ok=True)
        if not (self.root / "MEMORY.md").exists():
            (self.root / "MEMORY.md").write_text("# Memory\n")
        self.db = sqlite3.connect(self.root / "ideasim.db")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()
        self.repair_memory_md()

    # --- transcripts (source of truth) ---
    def _tpath(self, run_id: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", run_id):
            raise ValueError(f"bad run id {run_id!r}")
        return self.root / "transcripts" / f"{run_id}.jsonl"

    def append_event(self, run_id: str, event: dict) -> int:
        p = self._tpath(run_id)
        n = sum(1 for _ in p.open()) if p.exists() else 0
        with p.open("a") as f:
            f.write(json.dumps(event, sort_keys=True) + "\n")
        return n

    def read_event(self, run_id: str, offset: int) -> dict | None:
        """The event at offset, or None when there is none or its line nests deeper than json reads (a hand edit),
        as the dream pass reads such a line. Other damage raises ValueError, which evidence_ok reads as "does not
        check"."""
        p = self._tpath(run_id)
        if not p.exists() or offset < 0:
            return None
        with p.open() as f:
            for i, line in enumerate(f):
                if i == offset:
                    try:
                        return no_lone_surrogates(json.loads(line))
                    except RecursionError:
                        return None
        return None

    def events(self, run_id: str) -> list[dict]:
        p = self._tpath(run_id)
        return [no_lone_surrogates(json.loads(l)) for l in p.read_text().splitlines()] if p.exists() else []

    def check_evidence(self, ev: Evidence) -> bool:
        if not isinstance(ev.quote, str) or not ev.quote.strip():
            return False
        e = self.read_event(ev.run_id, ev.offset)
        return e is not None and ev.quote in _event_text(e)

    # --- notes ---
    def _seq(self) -> int:
        row = self.db.execute("SELECT v FROM meta WHERE k='seq'").fetchone()
        n = int(row[0]) + 1 if row else 1
        self.db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('seq', ?)", (str(n),))
        return n

    def add_note(self, topic: str, body: str, evidence: list[Evidence], source_type: str,
                 expires_at: str | None = None) -> int:
        if source_type not in SOURCE_TYPES:
            raise ValueError(f"unknown source type {source_type!r}")
        evidence = [Evidence(*e) for e in evidence]
        if not evidence or not all(self.check_evidence(e) for e in evidence):
            raise NoEvidence("a note needs at least one quote that appears in the cited transcript event")
        with self.db:
            cur = self.db.execute(
                "INSERT INTO notes(topic, body, source_type, expires_at, updated_seq) VALUES (?,?,?,?,?)",
                (topic, body, source_type, expires_at, self._seq()))
            nid = cur.lastrowid
            self._add_evidence(nid, evidence)
            self.db.execute("INSERT INTO notes_fts(rowid, topic, body) VALUES (?,?,?)", (nid, topic, body))
        return nid

    def _add_evidence(self, nid: int, evidence: list[Evidence]) -> None:
        for e in evidence:
            self.db.execute("INSERT OR IGNORE INTO evidence(note_id, run_id, offset, quote) VALUES (?,?,?,?)",
                            (nid, e.run_id, e.offset, e.quote))

    def get_note(self, nid: int) -> dict:
        r = self.db.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
        if r is None:
            raise KeyError(nid)
        d = dict(r)
        d["evidence"] = [dict(e) for e in self.db.execute(
            "SELECT run_id, offset, quote FROM evidence WHERE note_id=? ORDER BY run_id, offset, quote", (nid,))]
        return d

    def all_notes(self, status: str | None = None) -> list[dict]:
        q = "SELECT id FROM notes" + (" WHERE status=?" if status else "") + " ORDER BY id"
        return [self.get_note(r[0]) for r in self.db.execute(q, (status,) if status else ())]

    def search(self, query: str, limit: int = 20) -> list[int]:
        rows = self.db.execute(
            "SELECT f.rowid FROM notes_fts f JOIN notes n ON n.id=f.rowid "
            "WHERE notes_fts MATCH ? AND n.status='active' ORDER BY bm25(notes_fts), f.rowid LIMIT ?",
            (_fts_query(query), limit))
        return [r[0] for r in rows]

    def promote(self, nid: int) -> None:
        n = self.get_note(nid)
        if n["source_type"] not in PROMOTABLE:
            raise NotPromotable(f"note {nid} comes from {n['source_type']!r} data and is never promoted")
        self._refuse_data(f"note {nid}", n["topic"], n["body"], [e["quote"] for e in n["evidence"]])
        with self.db:
            self.db.execute("UPDATE notes SET promoted=1, updated_seq=? WHERE id=?", (self._seq(), nid))

    def set_status(self, nid: int, status: str, merged_into: int | None = None) -> None:
        with self.db:
            self.db.execute("UPDATE notes SET status=?, merged_into=?, updated_seq=? WHERE id=?",
                            (status, merged_into, self._seq(), nid))

    def update_body(self, nid: int, body: str, evidence: list[Evidence]) -> None:
        evidence = [Evidence(*e) for e in evidence]
        if not evidence or not all(self.check_evidence(e) for e in evidence):
            raise NoEvidence("an edit needs evidence")
        with self.db:
            self.db.execute("UPDATE notes SET body=?, updated_seq=? WHERE id=?", (body, self._seq(), nid))
            self._add_evidence(nid, evidence)
            self.db.execute("DELETE FROM notes_fts WHERE rowid=?", (nid,))
            topic = self.get_note(nid)["topic"]
            self.db.execute("INSERT INTO notes_fts(rowid, topic, body) VALUES (?,?,?)", (nid, topic, body))

    def merge(self, keep: int, drop: int) -> None:
        """Merge `drop` into `keep`: keep gains all of drop's evidence; drop is marked merged. Never loses evidence."""
        if keep == drop:
            return
        ev = [Evidence(e["run_id"], e["offset"], e["quote"]) for e in self.get_note(drop)["evidence"]]
        with self.db:
            self._add_evidence(keep, ev)
            self.db.execute("UPDATE notes SET status='merged', merged_into=?, updated_seq=? WHERE id=?",
                            (keep, self._seq(), drop))

    # --- seed chunks (data, never instructions) ---
    def ingest_seed(self, doc, max_chars: int = 1200, source_type: str = "seed") -> int:
        from .ingest import chunk
        n = 0
        with self.db:
            for c in chunk(doc.text, max_chars=max_chars):
                cur = self.db.execute(
                    "INSERT OR IGNORE INTO chunks(doc_sha256, doc_path, idx, text, source_type) VALUES (?,?,?,?,?)",
                    (doc.sha256, Path(doc.path).name, c.index, c.text, source_type))
                if cur.rowcount:
                    self.db.execute("INSERT INTO chunks_fts(rowid, text) VALUES (?,?)", (cur.lastrowid, c.text))
                    n += 1
        return n

    def search_chunks(self, query: str, limit: int = 8, any_word: bool = False) -> list[dict]:
        """Chunks that hold every word of query (any_word: any word but stop words), best bm25 match first."""
        rows = self.db.execute(
            "SELECT c.* FROM chunks_fts f JOIN chunks c ON c.id=f.rowid WHERE chunks_fts MATCH ? "
            "ORDER BY bm25(chunks_fts), c.id LIMIT ?", (_fts_query(query, any_word), limit))
        return [dict(r) for r in rows]

    def data_overlap(self, texts) -> dict | None:
        """The first chunk of seed, tool or web data (any chunk not ingested as run or owner data) that shares
        LAUNDER_SPAN or more characters in a row with one of `texts`, as {source_type, doc_path, idx}; None when no
        chunk does. On both sides capitals do not count and a run of whitespace is one space: a persona repeating a
        seed line may shout it, and rarely keeps its line breaks. Read only."""
        rows = self.db.execute(
            f"SELECT source_type, doc_path, idx, text FROM chunks WHERE source_type NOT IN "
            f"({','.join('?' * len(PROMOTABLE))}) ORDER BY id", PROMOTABLE).fetchall()
        if not rows:
            return None
        grams = set().union(*(_grams(t) for t in texts if isinstance(t, str)))
        if not grams:
            return None
        for r in rows:
            if not grams.isdisjoint(_grams(r["text"])):
                return {"source_type": r["source_type"], "doc_path": r["doc_path"], "idx": r["idx"]}
        return None

    def promotion_refusal(self, topic: str, body: str, quotes: list[str]) -> str | None:
        """Why a promoted note with this topic, body and these evidence quotes would launder seed, tool or web data
        into MEMORY.md (None: it would not). It names the chunk, never the shared text."""
        hit = self.data_overlap([topic, body, *quotes])
        if hit is None:
            return None
        return (f"shares {LAUNDER_SPAN} or more characters in a row, capitals and spacing aside, with "
                f"{hit['source_type']} data ({hit['doc_path']}, chunk {hit['idx']})")

    def _refuse_data(self, what: str, topic: str, body: str, quotes: list[str]) -> None:
        why = self.promotion_refusal(topic, body, quotes)
        if why:
            raise NotPromotable(f"{what} {why}, so it is never promoted")

    # --- MEMORY.md ---
    def render_memory_md(self, now: str) -> str:
        rows = self.db.execute(
            "SELECT id, topic, body FROM notes WHERE promoted=1 AND status='active' "
            f"AND source_type IN ({','.join('?' * len(PROMOTABLE))}) "
            "AND (expires_at IS NULL OR expires_at > ?) ORDER BY topic, id", (*PROMOTABLE, now)).fetchall()
        lines = ["# Memory", ""]
        size = sum(len(l.encode()) + 1 for l in lines)
        for r in rows:
            topic = " ".join(r["topic"].split())[:60]
            body = " ".join(r["body"].split())[:300]
            line = f"- [{topic}] {body} (note {r['id']})"
            b = len(line.encode()) + 1
            if len(lines) + 1 > MEMORY_MAX_LINES or size + b > MEMORY_MAX_BYTES:
                break
            lines.append(line)
            size += b
        md = "\n".join(lines) + "\n"
        (self.root / "MEMORY.md").write_text(md)
        return md

    def memory_md_dirty(self) -> str | None:
        """The mark a change left for MEMORY.md (a JSON object with the change's `now`), or None when it is in step."""
        row = self.db.execute("SELECT v FROM meta WHERE k=?", (MEMORY_DIRTY_KEY,)).fetchone()
        return row[0] if row else None

    def tx_mark_memory_md_dirty(self, now: str) -> None:
        """Inside the transaction of a change to what MEMORY.md may list: MEMORY.md is behind until a render clears the
        mark, and a store that opens with the mark set renders it again, as of `now`."""
        self._in_tx()
        self.db.execute("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)",
                        (MEMORY_DIRTY_KEY, json.dumps({"now": now, "seq": self.current_seq()}, sort_keys=True)))

    def clear_memory_md_dirty(self, seen: str | None) -> None:
        """After a render that began with the mark at `seen`: clear it, unless another writer set it again since."""
        if seen is None:
            return
        if self.db.in_transaction:
            raise RuntimeError("the mark is cleared after the render, outside any transaction")
        with self.db:
            self.db.execute("DELETE FROM meta WHERE k=? AND v=?", (MEMORY_DIRTY_KEY, seen))

    def repair_memory_md(self) -> bool:
        """Render MEMORY.md again when a change committed but the process died before the render that follows it (the
        mark is set). The dream pass owns MEMORY.md's layout (its wiki pointer), so it renders; the render clears the
        mark. Returns whether it rendered."""
        if self.memory_md_dirty() is None:
            return False
        from .dream import rerender_memory_md  # imported here: dream imports this module
        rerender_memory_md(self)
        return True

    def export_topic_files(self) -> None:
        by_topic: dict[str, list[dict]] = {}
        for n in self.all_notes("active"):
            by_topic.setdefault(_slug(n["topic"]), []).append(n)
        for slug, notes in by_topic.items():
            out = [f"# {notes[0]['topic']}", ""]
            for n in notes:
                cites = "; ".join(f"{e['run_id']}#{e['offset']}: \"{e['quote']}\"" for e in n["evidence"])
                out.append(f"- {n['body']} [{n['source_type']}] ({cites})")
            (self.root / "notes" / f"{slug}.md").write_text("\n".join(out) + "\n")

    # --- dream pass primitives (src/ideasim/dream.py) ---------------------------------------------------------
    # The dream pass and approve() hold one IMMEDIATE transaction around a change and its ledger row, so a crash
    # leaves both or neither. The tx_* methods never commit and refuse to run outside atomic().

    @contextmanager
    def atomic(self):
        """BEGIN IMMEDIATE ... COMMIT, rolled back on any exception. IMMEDIATE takes the write lock before the first
        read, so a precondition and the write it guards see the same state even with a second process."""
        if self.db.in_transaction:
            raise RuntimeError("atomic() does not nest")
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            self.db.rollback()
            raise
        self.db.commit()

    def _in_tx(self) -> None:
        if not self.db.in_transaction:
            raise RuntimeError("tx_* methods run inside store.atomic()")

    def current_seq(self) -> int:
        row = self.db.execute("SELECT v FROM meta WHERE k='seq'").fetchone()
        return int(row[0]) if row else 0

    def evidence_ok(self, ev: Evidence) -> bool:
        """check_evidence that reads a damaged transcript line or a malformed run id as "does not check"."""
        try:
            return self.check_evidence(Evidence(*ev))
        except (ValueError, TypeError, AttributeError, OSError):
            return False

    def _checked(self, evidence: list[Evidence], what: str) -> list[Evidence]:
        evidence = [Evidence(*e) for e in evidence]
        if not evidence or not all(self.evidence_ok(e) for e in evidence):
            raise NoEvidence(f"{what} needs quotes that appear in their cited transcript events")
        return evidence

    def tx_add_evidence(self, nid: int, evidence: list[Evidence]) -> int:
        """Adds checked evidence rows to a note; returns how many were new. Evidence rows are never removed."""
        self._in_tx()
        evidence = self._checked(evidence, "evidence")
        before = self.db.execute("SELECT count(*) FROM evidence WHERE note_id=?", (nid,)).fetchone()[0]
        self._add_evidence(nid, evidence)
        added = self.db.execute("SELECT count(*) FROM evidence WHERE note_id=?", (nid,)).fetchone()[0] - before
        if added:
            self.db.execute("UPDATE notes SET updated_seq=? WHERE id=?", (self._seq(), nid))
        return added

    def tx_set_status(self, nid: int, status: str, merged_into: int | None = None) -> None:
        self._in_tx()
        self.db.execute("UPDATE notes SET status=?, merged_into=?, updated_seq=? WHERE id=?",
                        (status, merged_into, self._seq(), nid))

    def tx_set_body(self, nid: int, body: str, evidence: list[Evidence], status: str | None = None) -> None:
        """An approved edit: new body, its evidence added (old rows kept), optional status, full-text row refreshed. A
        promoted note's new text (its topic, the body, old and new quotes) may not repeat seed, tool or web data."""
        self._in_tx()
        evidence = self._checked(evidence, "an edit")
        cur = self.db.execute("SELECT topic, promoted FROM notes WHERE id=?", (nid,)).fetchone()
        if cur is not None and cur["promoted"]:
            quotes = [r[0] for r in self.db.execute("SELECT quote FROM evidence WHERE note_id=?", (nid,))]
            self._refuse_data(f"promoted note {nid}, edited,", cur["topic"], body, quotes + [e.quote for e in evidence])
        if status is None:
            self.db.execute("UPDATE notes SET body=?, updated_seq=? WHERE id=?", (body, self._seq(), nid))
        else:
            self.db.execute("UPDATE notes SET body=?, status=?, merged_into=NULL, updated_seq=? WHERE id=?",
                            (body, status, self._seq(), nid))
        self._add_evidence(nid, evidence)
        self.tx_reindex(nid)

    def tx_promote(self, nid: int) -> None:
        self._in_tx()
        n = self.get_note(nid)
        if n["source_type"] not in PROMOTABLE:
            raise NotPromotable(f"note {nid} comes from {n['source_type']!r} data and is never promoted")
        self._refuse_data(f"note {nid}", n["topic"], n["body"], [e["quote"] for e in n["evidence"]])
        self.db.execute("UPDATE notes SET promoted=1, updated_seq=? WHERE id=?", (self._seq(), nid))

    def tx_merge(self, keep: int, drop: int) -> None:
        """merge() inside the caller's transaction: keep gains a copy of every evidence row of drop."""
        self._in_tx()
        if keep == drop:
            raise ValueError("a note cannot merge into itself")
        rows = self.db.execute("SELECT run_id, offset, quote FROM evidence WHERE note_id=?", (drop,)).fetchall()
        self._add_evidence(keep, [Evidence(*r) for r in rows])
        self.db.execute("UPDATE notes SET updated_seq=? WHERE id=?", (self._seq(), keep))
        self.db.execute("UPDATE notes SET status='merged', merged_into=?, updated_seq=? WHERE id=?",
                        (keep, self._seq(), drop))

    def tx_add_note(self, topic: str, body: str, evidence: list[Evidence], source_type: str,
                    promoted: bool = False) -> int:
        self._in_tx()
        if source_type not in SOURCE_TYPES:
            raise ValueError(f"unknown source type {source_type!r}")
        if promoted and source_type not in PROMOTABLE:
            raise NotPromotable(f"{source_type!r} data is never promoted")
        evidence = self._checked(evidence, "a note")
        if promoted:
            self._refuse_data("a new promoted note", topic, body, [e.quote for e in evidence])
        nid = self.db.execute(
            "INSERT INTO notes(topic, body, source_type, promoted, updated_seq) VALUES (?,?,?,?,?)",
            (topic, body, source_type, int(promoted), self._seq())).lastrowid
        self._add_evidence(nid, evidence)
        self.db.execute("INSERT INTO notes_fts(rowid, topic, body) VALUES (?,?,?)", (nid, topic, body))
        return nid

    def tx_reindex(self, nid: int) -> None:
        """Make the note's full-text row match the note (one row, same topic and body)."""
        self._in_tx()
        r = self.db.execute("SELECT topic, body FROM notes WHERE id=?", (nid,)).fetchone()
        self.db.execute("DELETE FROM notes_fts WHERE rowid=?", (nid,))
        if r is not None:
            self.db.execute("INSERT INTO notes_fts(rowid, topic, body) VALUES (?,?,?)", (nid, r[0], r[1]))

    def fts_drift(self) -> list[int]:
        """Notes whose full-text row is missing, duplicated or out of step with the note (read only)."""
        rows: dict[int, list[tuple]] = {}
        for rowid, topic, body in self.db.execute("SELECT rowid, topic, body FROM notes_fts"):
            rows.setdefault(rowid, []).append((topic, body))
        out = []
        for nid, topic, body in self.db.execute("SELECT id, topic, body FROM notes ORDER BY id"):
            if rows.get(nid) != [(topic, body)]:
                out.append(nid)
        return out

    def transcript_runs(self) -> list[str]:
        return sorted(p.stem for p in (self.root / "transcripts").glob("*.jsonl")
                      if re.fullmatch(r"[A-Za-z0-9_.-]+", p.stem))

    def transcript_digest(self, run_id: str) -> tuple[int, str, int]:
        """(events, sha256, bytes) of a run's transcript; (0, "", 0) when it is missing."""
        p = self._tpath(run_id)
        if not p.exists():
            return 0, "", 0
        data = p.read_bytes()
        with p.open() as f:
            n = sum(1 for _ in f)
        return n, hashlib.sha256(data).hexdigest(), len(data)
