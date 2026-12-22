"""Raw responses kept as fetched: gzip body plus a JSON note of key, status, sha256 and retrieval time.

One pair of files per request key under <out>/raw/<2 hex>/<sha256 of key>. The note is written after the body, each
by an atomic rename, so a stopped build never leaves a half entry that a re-run would trust. On read the body's
sha256 is checked against the note.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path


class StoreError(RuntimeError):
    pass


@dataclass(frozen=True)
class Entry:
    key: str
    status: int
    body: bytes
    sha256: str
    retrieved_at: str

    def json(self):
        return json.loads(self.body)


def _atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(f".tmp-{path.name}-{os.getpid()}")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class RawStore:
    def __init__(self, out: Path):
        self.root = Path(out) / "raw"
        self.root.mkdir(parents=True, exist_ok=True)

    def _paths(self, key: str) -> tuple[Path, Path]:
        h = hashlib.sha256(key.encode("utf-8")).hexdigest()
        d = self.root / h[:2]
        return d / f"{h}.gz", d / f"{h}.json"

    def get(self, key: str) -> Entry | None:
        gz, note = self._paths(key)
        if not note.exists():
            return None
        meta = json.loads(note.read_text(encoding="utf-8"))
        if meta["key"] != key:
            raise StoreError(f"store entry {note} holds key {meta['key']!r}, not {key!r}")
        body = gzip.decompress(gz.read_bytes())
        got = hashlib.sha256(body).hexdigest()
        if got != meta["sha256"]:
            raise StoreError(f"stored body for {key!r} has sha256 {got}, note says {meta['sha256']}")
        return Entry(key, meta["status"], body, got, meta["retrieved_at"])

    def put(self, key: str, status: int, body: bytes, retrieved_at: str) -> Entry:
        gz, note = self._paths(key)
        gz.parent.mkdir(parents=True, exist_ok=True)
        sha = hashlib.sha256(body).hexdigest()
        _atomic_write(gz, gzip.compress(body, mtime=0))
        meta = {"key": key, "status": status, "sha256": sha, "bytes": len(body), "retrieved_at": retrieved_at}
        _atomic_write(note, json.dumps(meta, sort_keys=True).encode("utf-8"))
        return Entry(key, status, body, sha, retrieved_at)

    def drop(self, key: str) -> None:
        for f in self._paths(key)[::-1]:
            f.unlink(missing_ok=True)

    def keys(self, prefix: str = ""):
        for note in sorted(self.root.glob("*/*.json")):
            k = json.loads(note.read_text(encoding="utf-8"))["key"]
            if k.startswith(prefix):
                yield k
