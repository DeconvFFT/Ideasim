"""Idea brief format: optional front matter, a free-text brief, then `## Arm: <name>` sections (one offer each)
and optional `## Degraded: <arm>` sections (the same offer made worse, for the degraded-variant control)."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Arm:
    name: str
    text: str


@dataclass
class Idea:
    title: str
    category: str
    brief: str
    arms: list[Arm]
    degraded: dict[str, str] = field(default_factory=dict)
    sha256: str = ""
    path: str = ""


_HEAD = re.compile(r"^##\s+(Arm|Degraded):\s*(.+?)\s*$", re.M)


def parse(text: str, path: str = "") -> Idea:
    meta: dict[str, str] = {}
    body = text
    m = re.match(r"^---\n(.*?)\n---\n?", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = text[m.end():]
    heads = list(_HEAD.finditer(body))
    brief = (body[:heads[0].start()] if heads else body).strip()
    arms, degraded = [], {}
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
        content = body[h.end():end].strip()
        if h.group(1) == "Arm":
            arms.append(Arm(h.group(2), content))
        else:
            degraded[h.group(2)] = content
    if not arms:
        arms = [Arm("main", brief)]
    names = [a.name for a in arms]
    if len(set(names)) != len(names):
        raise ValueError("duplicate arm names")
    unknown = set(degraded) - set(names)
    if unknown:
        raise ValueError(f"degraded variant for unknown arm(s): {sorted(unknown)}")
    return Idea(title=meta.get("title", Path(path).stem if path else "idea"), category=meta.get("category", ""),
                brief=brief, arms=arms, degraded=degraded,
                sha256=hashlib.sha256(text.encode()).hexdigest(), path=str(path))


def load(path: Path) -> Idea:
    return parse(Path(path).read_text(), str(path))
