"""Local memory store: plain files plus SQLite with FTS5. Replaces a cloud memory service; nothing leaves the machine.

Layout under `root`:
  MEMORY.md                    small top file loaded every run (<= 200 lines and 25 KB)
  notes/<topic>.md             notes written during runs (export of the db)
  wiki/<subject>.md            pages built by the dream pass
  transcripts/<run_id>.jsonl   append-only event log, the source of truth
  ideasim.db                   notes, evidence, chunks, runs, proposals, dream_runs

Every note carries evidence: (run id, event offset, a quote that appears in that event). Notes from seed docs,
tool output or web pages keep their source type and can never be promoted into MEMORY.md.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import NamedTuple

SOURCE_TYPES = ("owner", "run", "seed", "tool", "web")
PROMOTABLE = ("owner", "run")
MEMORY_MAX_LINES = 200
MEMORY_MAX_BYTES = 25 * 1024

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


def _fts_query(q: str) -> str:
    words = re.findall(r"\w+", q)
    return " ".join(f'"{w}"' for w in words) or '""'


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "misc"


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
        p = self._tpath(run_id)
        if not p.exists() or offset < 0:
            return None
        with p.open() as f:
            for i, line in enumerate(f):
                if i == offset:
                    return json.loads(line)
        return None

    def events(self, run_id: str) -> list[dict]:
        p = self._tpath(run_id)
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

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

    def search_chunks(self, query: str, limit: int = 8) -> list[dict]:
        rows = self.db.execute(
            "SELECT c.* FROM chunks_fts f JOIN chunks c ON c.id=f.rowid WHERE chunks_fts MATCH ? "
            "ORDER BY bm25(chunks_fts), c.id LIMIT ?", (_fts_query(query), limit))
        return [dict(r) for r in rows]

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
