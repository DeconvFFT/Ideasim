"""The blind read of frame section 7.6: 20 randomly chosen eligible candidates, written for a person to read.

Before labels are joined to briefs, a reader looks at each brief and records whether it is a real offer. The page
shows only what was known at launch: name, kind, first version, first publish date, description and the brief text.
It hides the stage (Stage A means 500 all-time downloads or more), the Stage B rank, downloads and labels, and it reads
neither labels.jsonl nor any download count. The 20 are the first eligible candidates in sha256("20261216:blind:" +
name) order, a fixed order unrelated to Stage B's. Writes blind/read.md (to read) and blind/read.json (to fill in:
real_offer true or false, and a note), which the orchestrator compares against the rules before labels are joined.
"""
from __future__ import annotations

import hashlib
import json

from . import brief as brief_mod
from . import frame
from .items import read_jsonl, readme, write_text

N_READ = 20
SALT = f"{frame.SEED}:blind:"


def blind_key(name: str) -> str:
    return hashlib.sha256((SALT + name).encode("utf-8")).hexdigest()


def body_of(brief_text: str) -> str:
    """The brief without its front matter and arm heading: the first line and the README text."""
    return brief_text.split("## Arm: main\n\n", 1)[1].strip()


def write_blind(out, client, n: int = N_READ) -> list[dict]:
    rows = [r for r in read_jsonl(out / "candidates.jsonl") if r["eligible"]]
    pick = sorted(rows, key=lambda r: blind_key(r["name"]))[:n]
    parts = ["# Blind read (frame section 7.6)\n\n",
             f"{len(pick)} eligible candidates, chosen at random. For each, decide from the brief alone whether it is "
             "a real offer to developers (not a placeholder, a course exercise, a fork or a re-upload), and write "
             "true or false in read.json with a short note. Change no rule after labels are joined.\n"]
    form = []
    for k, r in enumerate(pick, 1):
        v0 = r["first_version"]
        _, html = readme(client, r["name"], v0["num"])
        text = brief_mod.make_brief(r["name"], v0["num"], v0["description"] or "", r["kind"], html).text
        parts.append(f"\n---\n\n## {k}. {r['name']}\n\nKind: {r['kind']}. First version {v0['num']}, first published "
                     f"{v0['created_at'][:10]}.\n\n{body_of(text)}\n\nReal offer (true or false): ____  Note: ____\n")
        form.append({"n": k, "name": r["name"], "real_offer": None, "note": ""})
    write_text(out / "blind" / "read.md", "".join(parts))
    write_text(out / "blind" / "read.json", json.dumps(form, indent=1) + "\n")
    return form
