"""Items in the harness schema (src/ideasim/backtest.py parse_item), built from the build's outputs (frame section 6).

One item per crate: id "crates-<name>", title <name>, category the kind, the brief of brief.py, the outcome
definition of label.py, outcome_date D0+59, outcome y, outcome_value S (exact for failures too), sources, licence,
provenance (a JSON object written as a string, as the harness wants a string) and synthetic false.

Sources: the first release's crates.io page, the README as rendered at first publish, every downloads answer and
archive file the label used (with retrieval time and sha256), and the repository with the creation date GitHub
search returned. Provenance: stage and Stage B rank, seed and page time, the rules_v2, frame and brief hashes,
every retrieval's time and sha256, the scrub log, the I6 result, the I8 count, kind and weight, the launch-time
features of section 6 (README prose length, first version number, the publisher's crates before launch, GitHub owner
type) and the secondary-analysis flags of section 8 (spike, self-use, user-owned, README of 3,000 characters or
more, the two sensitivity labels). Everything is read from the raw store, so building the items makes no request,
except the reverse-dependency lookups for successes and the package fetches of the licence check.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

from . import brief as brief_mod
from . import final
from . import label as label_mod
from . import rules_v2 as R
from .checks import API, DETAIL_URL, README_URL, USER_URL

ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")   # the harness's id rule
ID_PREFIX = "crates-"
LICENCE_DIR = "licences"
PENDING_LICENCE = "licence check pending (frame section 6); this probe set is not for release"
RDEP_URL = API + "/{name}/reverse_dependencies?per_page=100&page={page}"
HARD_CUT_CHARS = 3000     # section 8: README prose of 3,000 characters or more
MODULE_DIR = Path(__file__).resolve().parent


class ItemError(RuntimeError):
    pass


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list:
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".tmp-{path.name}-{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def jsonl(rows) -> str:
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows)


def item_id(name: str) -> str:
    i = ID_PREFIX + name
    if not ID_RE.fullmatch(i):
        raise ItemError(f"crate name {name!r} does not make a valid item id ({i!r} is over 64 characters)")
    return i


def check_brief(text: str) -> None:
    heads = re.findall(r"^##\s+(Arm|Degraded):", text, flags=re.M)
    if heads != ["Arm"]:
        raise ItemError("the README adds an arm or degraded heading, so the brief would not parse as one offer")


class Build:
    """The select and labels outputs of one build folder, read once."""

    def __init__(self, out: Path):
        self.out = Path(out)
        need = ("selection.json", "candidates.jsonl", "pages.jsonl", "labels_complete.jsonl")
        missing = [f for f in need if not (self.out / f).exists()]
        if missing:
            raise ItemError(f"{', '.join(missing)} missing in {self.out}: run the select and labels stages first")
        self.sel = json.loads((self.out / "selection.json").read_text(encoding="utf-8"))
        self.cands = {r["name"]: r for r in read_jsonl(self.out / "candidates.jsonl")}
        self.pages = {p["draw"]: p for p in read_jsonl(self.out / "pages.jsonl")}
        self.labels = {r["name"]: r["label"] for r in read_jsonl(self.out / "labels_complete.jsonl")}
        rows = [{"kind": c["kind"], "eligible": c["eligible"], "y": self.labels.get(n, {}).get("y")}
                for n, c in self.cands.items() if c["in_stage_b"]]
        self.weights = final.weights(rows)

    def names(self) -> dict:
        """{kind: {"cases": [...], "controls": [...]}} as selection chose them."""
        return {k: {"cases": list(self.sel["cases"].get(k, [])), "controls": list(self.sel["controls"].get(k, []))}
                for k in final.KINDS}


def _note(src: dict, what: str) -> str:
    return f"{what}; retrieved {src['retrieved_at']}, sha256 {src['sha256']}"


def readme(client, name: str, num: str):
    e = client.get(README_URL.format(name=name, num=num))
    if e.status != 200:
        raise ItemError(f"{name}: README static file returned HTTP {e.status}")
    return e, e.body.decode("utf-8", "replace")


def publisher_crates_before(client, name: str, uid, at) -> int | None:
    """Crates the publisher owned with created_at before launch: the listing's total less those created from launch
    on. The I8 check already walked these pages back past launch - 30 days, so they come from the raw store."""
    if not uid:
        return None
    url, lo, total, later = USER_URL.format(uid=uid), at - dt.timedelta(days=R.BULK_DAYS), None, 0
    while True:
        body = client.get(url).json()
        page = body.get("crates") or []
        meta = body.get("meta") or {}
        total = meta.get("total") if total is None else total
        later += sum(1 for c in page if R.parse_time(c["created_at"]) >= at or R.canon(c["name"]) == R.canon(name))
        nxt = meta.get("next_page")
        if len(page) < 100 or not nxt or min(R.parse_time(c["created_at"]) for c in page) < lo:
            break
        url = API + nxt
    return None if total is None else max(0, total - later)


def self_use(client, name: str, publishers: set) -> dict:
    """Section 8: does any crate published by someone other than this crate's publishers depend on it?"""
    deps, vers, page, used = [], {}, 1, []
    while True:
        e = client.get(RDEP_URL.format(name=name, page=page))
        if e.status != 200:
            raise ItemError(f"{name}: reverse dependencies returned HTTP {e.status}")
        used.append({"url": e.key, "sha256": e.sha256, "retrieved_at": e.retrieved_at})
        body = e.json()
        deps += body.get("dependencies") or []
        vers.update({v["id"]: v for v in body.get("versions") or []})
        if not body.get("dependencies") or len(deps) >= ((body.get("meta") or {}).get("total") or 0):
            break
        page += 1
    others = {vers.get(d["version_id"], {}).get("crate") or f"version {d['version_id']}" for d in deps
              if ((vers.get(d["version_id"]) or {}).get("published_by") or {}).get("id") not in publishers}
    return {"dependents": len(deps), "from_other_publishers": len(others), "retrievals": used}


def make_item(b: Build, client, name: str, licence: dict | None = None, secondary_lookups: bool = False) -> dict:
    c, lab = b.cands[name], b.labels[name]
    v0 = c["first_version"]
    num, kind = v0["num"], c["kind"]
    e_readme, html = readme(client, name, num)
    br = brief_mod.make_brief(name, num, v0["description"] or "", kind, html)
    check_brief(br.text)
    rules = c["rules"]
    i6 = rules["I6"]
    rec = client.get(DETAIL_URL.format(name=name)).json()
    at = R.launch(R.first_version(rec))
    publishers = {(v.get("published_by") or {}).get("id") for v in rec["versions"]} - {None}
    owner_type = i6.get("owner_type")
    prose = rules["I4"]["prose_chars"]
    w = b.weights[kind]["w_case" if lab["y"] else "w_control"]
    secondary = {"S": lab["S"], "raw": lab["raw"], "sensitivity": lab["sensitivity"],
                 "spike_flag": lab["spike"]["flag"], "spike_top3_S": lab["spike"]["top3_S"],
                 "self_use_flag": None, "user_owned": None if owner_type is None else owner_type == "User",
                 "readme_3000": prose >= HARD_CUT_CHARS}
    retrievals = [{k: s[k] for k in ("url", "sha256", "retrieved_at")} for s in c["sources"] + lab["sources"]]
    if secondary_lookups and lab["y"] == 1:
        su = self_use(client, name, publishers)
        secondary.update({"self_use_flag": su["from_other_publishers"] == 0, "dependents": su["dependents"],
                          "dependents_from_other_publishers": su["from_other_publishers"]})
        retrievals += su["retrievals"]
    prov = {
        "frame": "crates.io first releases, D0 2026-09-17 to 2026-10-14, organic downloads at day 60",
        "stage": "A" if c["stage_a"] else "B", "in_stage_a": c["stage_a"], "in_stage_b": c["in_stage_b"],
        "stage_b_rank": c["stage_b_rank"], "seed": b.sel["seed"], "page": c["page"],
        "page_time": b.pages[c["page"]]["T"], "window": c["window"],
        "rules_v2_sha256": b.sel["rules_v2_sha256"], "seen_sha256": b.sel["seen_sha256"],
        "frame_sha256": b.sel["frame_sha256"], "brief_sha256": file_sha256(MODULE_DIR / "brief.py"),
        "label_sha256": file_sha256(MODULE_DIR / "label.py"),
        "retrievals": retrievals, "scrub_log": br.dropped, "i6": i6, "i8_count": rules["I8"]["count"],
        "kind": kind, "weight": w,
        "features": {"readme_prose_chars": prose, "first_version": num,
                     "publisher_crates_before_launch": publisher_crates_before(
                         client, name, (v0.get("published_by") or {}).get("id"), at),
                     "github_owner_type": owner_type},
        "label": {"d0": lab["d0"], "versions_in_horizon": lab["versions_in_horizon"],
                  "archive_dates": lab["archive_dates"]},
        "secondary": secondary,
    }
    if licence is not None:
        prov["licence"] = {"text_source": licence["licence_text_source"], "check": licence["check"],
                           "detected": licence["detected"], "holder_from": licence["holder_from"],
                           "skipped": licence["skipped"], "path": licence["path"],
                           "text_sha256": licence["text_sha256"], "package": licence["package"]}
        prov["retrievals"].append({k: licence["package"][k] for k in ("url", "sha256", "retrieved_at")})
    repo_note = (f"repository; GitHub search: created {i6['repo_created_at']}" if i6.get("repo_created_at")
                 else "repository; not found by GitHub search (repo_unverified)")
    sources = [
        {"url": f"https://crates.io/crates/{name}/{num}",
         "note": f"first release {num}, published {v0['created_at']} by {(v0.get('published_by') or {}).get('login')}"},
        {"url": e_readme.key, "note": _note({"retrieved_at": e_readme.retrieved_at, "sha256": e_readme.sha256},
                                            "README as rendered at first publish")},
        *[{"url": s["url"], "note": _note(s, s["use"])} for s in lab["sources"]],
        {"url": v0["repository"], "note": repo_note},
    ]
    return {"id": item_id(name), "title": name, "brief": br.text, "category": kind,
            "outcome_definition": label_mod.OUTCOME_DEFINITION, "outcome_date": lab["outcome_date"],
            "outcome": lab["y"], "outcome_value": lab["S"], "sources": sources,
            "licence": licence["licence"] if licence is not None else PENDING_LICENCE,
            "provenance": json.dumps(prov, sort_keys=True, ensure_ascii=False), "synthetic": False}


def licence_problems(set_dir: Path) -> list[str]:
    """The licence files next to items.jsonl against the sha256 each item's provenance holds (the harness manifest
    covers items.jsonl and split.json only, so this is what pins the licence texts)."""
    d = Path(set_dir)
    want = {}
    for row in read_jsonl(d / "items.jsonl"):
        lic = json.loads(row["provenance"]).get("licence") or {}
        if lic.get("path"):
            want[lic["path"]] = lic["text_sha256"]
    out = []
    for rel, sha in sorted(want.items()):
        p = d / rel
        if not p.is_file():
            out.append(f"{rel} is missing")
        elif file_sha256(p) != sha:
            out.append(f"{rel} changed since the build")
    have = {f"{LICENCE_DIR}/{p.name}" for p in (d / LICENCE_DIR).glob("*")} if (d / LICENCE_DIR).is_dir() else set()
    out += [f"{rel} is not named by any item" for rel in sorted(have - set(want))]
    return out
