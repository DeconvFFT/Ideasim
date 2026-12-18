"""Local ingest: load seed docs (md, txt, pdf), hash them, chunk them. Nothing leaves the machine here."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path


class UnsupportedFile(ValueError):
    pass


@dataclass(frozen=True)
class Doc:
    path: str
    kind: str
    text: str
    sha256: str


@dataclass(frozen=True)
class Chunk:
    index: int
    start: int
    end: int
    text: str


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(path: Path) -> Doc:
    path = Path(path)
    ext = path.suffix.lower().lstrip(".")
    data = path.read_bytes()
    if ext in ("md", "markdown", "txt", "text"):
        text = data.decode("utf-8", errors="replace")
        kind = "md" if ext in ("md", "markdown") else "txt"
    elif ext == "pdf":
        import io
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        text = "\n\n".join((p.extract_text() or "") for p in reader.pages)
        kind = "pdf"
    else:
        raise UnsupportedFile(f"unsupported file type: {path.name}")
    return Doc(path=str(path), kind=kind, text=text, sha256=content_hash(data))


def _cut(text: str, start: int, limit: int) -> int:
    """End offset for a chunk starting at `start`: prefer a paragraph, then line, then space boundary."""
    hard = min(len(text), start + limit)
    if hard == len(text):
        return hard
    window = text[start:hard]
    for sep in ("\n\n", "\n", " "):
        i = window.rfind(sep)
        if i > 0 and i + len(sep) > limit // 4:
            return start + i + len(sep)
    return hard


def chunk(text: str, max_chars: int = 1200, overlap: int = 150) -> list[Chunk]:
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    overlap = max(0, min(overlap, max_chars // 2))
    out: list[Chunk] = []
    start = 0
    while start < len(text):
        end = _cut(text, start, max_chars)
        out.append(Chunk(len(out), start, end, text[start:end]))
        if end >= len(text):
            break
        nxt = end - overlap
        start = nxt if nxt > start else end
    return out


def reconstruct(chunks: list[Chunk]) -> str:
    parts, pos = [], 0
    for c in chunks:
        parts.append(c.text[pos - c.start:] if pos > c.start else c.text)
        pos = c.end
    return "".join(parts)
