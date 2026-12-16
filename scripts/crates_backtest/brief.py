"""The brief as it stood at launch (frame section 6), ported from the pilot's reg/bin/brief.py with its rules unchanged.

Input: the first version's README as crates.io rendered it at publish (static.crates.io), which cannot be edited later.
HTML becomes markdown (rules_v2.html_to_md, the pilot's html_to_md, the same form rule I4b reads); code blocks are cut
to 12 lines; images and badges are removed (shields.io badges are live counters), as are URLs. Sentences matching
TRACTION (the pilot's reg/bin/rules.py list) are dropped and returned, so the build can log them. The text is capped
at 6,000 characters at a line boundary, ending "[README truncated]". The brief starts with front matter, then
`## Arm: main`, then "**<name> <num>** (Rust crate, first release on crates.io). <first-version description>".

The one change from the pilot: make_brief returns the dropped sentences, not only their count. Its sha256 is recorded
in every item's provenance, next to rules_v2's.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .rules_v2 import html_to_md

MAX_CHARS = 6000
TRACTION = [  # sentences dropped from the brief, and logged, because they report reception (reg/bin/rules.py)
    r"\bgithub stars?\b", r"\bstargazers?\b", r"\bstar (us|this|the repo)", r"⭐", r"\btrending\b",
    r"\bused (by|in production (at|by))\s+(\d|many|thousands|hundreds|companies|teams)",
    r"\b\d[\d,.]*\s*[km]?\+?\s*(users|downloads|installs|stars|customers|companies)\b",
    r"hacker ?news|product ?hunt|\bfeatured (on|in)\b",
]


@dataclass(frozen=True)
class Brief:
    text: str
    dropped: list = field(default_factory=list)


def drop_traction(md: str) -> tuple[str, list]:
    out, dropped = [], []
    in_code = False
    for line in md.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        sents = re.split(r"(?<=[.!?])\s+", line)
        keep = [s for s in sents if not any(re.search(p, s, re.I) for p in TRACTION)]
        dropped += [s for s in sents if s not in keep]
        if keep or not line.strip():
            out.append(" ".join(keep))
    return "\n".join(out), dropped


def make_brief(name: str, version: str, description: str, kind: str, readme_html: str) -> Brief:
    md = html_to_md(readme_html)
    md, dropped = drop_traction(md)
    if len(md) > MAX_CHARS:
        md = md[:MAX_CHARS].rsplit("\n", 1)[0] + "\n\n[README truncated]"
    fm = f"---\ntitle: {name}\ncategory: {kind}\n---\n"
    first = f"**{name} {version}** (Rust crate, first release on crates.io). {description.strip()}"
    body = f"## Arm: main\n\n{first}\n\n{md}\n"
    return Brief(fm + "\n" + body, dropped)
