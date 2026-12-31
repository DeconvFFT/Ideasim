"""Inclusion rules I1 to I8 and the kind rule of the crates.io backtest frame (frame section 2), frozen before Stage A.

Pure functions over records that were already fetched: the first version's record from
`GET /api/v1/crates/<name>`, its README as crates.io rendered it at publish, the GitHub search result for its
repository, and the publisher's crate listing. Nothing measured after launch (downloads, versions, yanks, stars)
is read here. This file imports only the standard library, so its sha256 pins its behaviour; the seen-crates list
it reads is pinned by SEEN_SHA256 below.

Ported from the pilot (reg/bin/rules.py, bin/frame_rules.py is_english, reg/bin/brief.py html_to_md). Changes from
the pilot, each one a direct reading of the frame: I5 gains the six re-upload patterns; I5b fails a version with no
line counts; I6 reads `fork`; I7 is judged over all prefiltered crates; I8 is new; the GitHub host and the licence
operators are matched without regard to case.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import html as _html
import re
from pathlib import Path

RULES_PATH = Path(__file__)
SEEN_PATH = Path(__file__).with_name("seen_crates.txt")
SEEN_SHA256 = "c793b3f97a42a9c490c3fbfe85966d47b8ca2e8102e83025644c461253c9013f"

CORE_WINDOW = (dt.date(2026, 9, 17), dt.date(2026, 10, 14))      # D0 range, inclusive
EXTENDED_WINDOW = (dt.date(2026, 7, 1), dt.date(2026, 10, 14))   # the one pre-declared extension (frame section 1)
MIN_PROSE = 1000                                                 # I4
MIN_CODE_LINES = 100                                             # I5b
REPO_CREATED_FROM = dt.datetime(2026, 7, 1, tzinfo=dt.timezone.utc)  # I6
MAX_REPOS_PER_SEARCH = 8                                         # I6
BULK_DAYS = 30                                                   # I8
BULK_MAX_OTHERS = 9                                              # I8
KIND_TOOL = "Developer tool (Rust CLI/app)"
KIND_LIB = "Developer library (Rust)"
RULE_IDS = ("I1", "I2", "I3", "I4", "I4b", "I5", "I5b", "I6", "I7", "I8")

PERMISSIVE = {"mit", "apache-2.0", "apache-2.0 with llvm-exception", "bsd-2-clause", "bsd-3-clause", "isc", "zlib",
              "0bsd", "unlicense", "cc0-1.0", "mit-0", "bsl-1.0", "blueoak-1.0.0"}
SUBCRATE_SUFFIX = re.compile(r"[-_](core|macros?|derive|sys|impl|internals?|proc[-_]?macros?|types|common|shared|"
                             r"utils?|codegen|build|ffi|bindings|xtask|test[-_]?utils|testing|cli[-_]core|"
                             r"api[-_]types)$")
EXCLUDE = [  # I5, from reg/bin/rules.py, then the six re-upload patterns the frame adds
    r"\bplaceholder\b", r"\breserved?\b", r"\bname[- ]?squat", r"\bsquatting\b", r"\bcoming soon\b",
    r"\bdo not use\b", r"\bnot (yet )?(ready|intended) for (use|production|public)\b", r"\binternal (crate|use|only)\b",
    r"\bimplementation detail\b", r"\bnot meant to be used directly\b", r"\bused internally by\b",
    r"\bhomework\b", r"\b(homework|course|class|school|university|uni) (assignment|project)\b", r"\bcoursework\b",
    r"\btutorial\b", r"\bexercises?\b", r"\bmy first\b",
    r"\bfor learning\b", r"\blearning (project|rust|purposes?)\b", r"\bpractice project\b", r"\bhello[- ]?world\b",
    r"\b(project|repo|repository|starter) template\b", r"\btemplate (repo|repository|project)\b", r"\bboilerplate\b",
    r"\bstarter (kit|template|project)\b", r"\btest(ing)? crate\b", r"\bdummy\b",
    r"\bfork of\b", r"\bforked from\b", r"\bmirror of\b", r"\bre-?upload\b",
    r"\b(formerly|previously) (known as|called|published as)\b", r"\brenamed from\b",
]
STOP_WORDS = {"the", "and", "to", "of", "a", "is", "for", "with", "you", "your", "in", "it", "that", "on"}


class RulesError(ValueError):
    pass


def _ok(why: str = "", **data) -> dict:
    return {"ok": True, "why": why, **data}


def _fail(why: str, **data) -> dict:
    return {"ok": False, "why": why, **data}


def parse_time(s: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def canon(name: str) -> str:
    """crates.io treats names alike regardless of case and of "-" against "_"."""
    return name.strip().lower().replace("_", "-")


def load_seen(path: Path = SEEN_PATH) -> frozenset:
    raw = Path(path).read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != SEEN_SHA256:
        raise RulesError(f"seen-crates list {path} has sha256 {got}, expected {SEEN_SHA256}")
    return frozenset(canon(n) for n in raw.decode("utf-8").splitlines() if n.strip())


def first_version(detail: dict) -> dict:
    """The first version: the entry of versions[] with the earliest created_at, yanked or not."""
    vs = detail.get("versions") or []
    crate = detail.get("crate") or {}
    ids = set(crate.get("versions") or [])
    if not vs or len(vs) < (crate.get("num_versions") or 0) or not ids <= {v.get("id") for v in vs}:
        raise RulesError(f"crate record for {crate.get('name')!r} does not list all its versions")
    return min(vs, key=lambda v: (parse_time(v["created_at"]), v.get("id") or 0))


def launch(v0: dict) -> dt.datetime:
    return parse_time(v0["created_at"])


# ---- I1


def i1(name: str, v0: dict, seen: frozenset, window=CORE_WINDOW) -> dict:
    d0 = launch(v0).astimezone(dt.timezone.utc).date()
    if canon(name) in seen:
        return _fail("seen during design", d0=d0.isoformat())
    if not window[0] <= d0 <= window[1]:
        return _fail("first publish outside the window", d0=d0.isoformat())
    return _ok(d0=d0.isoformat())


# ---- I2


def spdx_ids(lic) -> list:
    parts = re.split(r"\s+(?:or|and)\s+|/|\(|\)", lic or "", flags=re.I)
    return [" ".join(p.split()).lower() for p in parts if p.strip()]


def i2(v0: dict) -> dict:
    ids = spdx_ids(v0.get("license"))
    bad = [i for i in ids if i not in PERMISSIVE]
    if not ids or bad:
        return _fail("licence not on the permissive list", license=v0.get("license"), bad=bad)
    return _ok(license=v0.get("license"))


# ---- I3 (and the prefilter)


def norm(name: str) -> str:
    n = name.lower().replace("_", "-")
    n = re.sub(r"^(rust-|rs-)", "", n)
    return re.sub(r"(-rs|\.rs|-rust)$", "", n)


def repo_of(url):
    m = re.match(r"https?://(?:www\.)?github\.com/([^/\s#?]+)/([^/\s#?]+)", (url or "").strip(), flags=re.I)
    if not m:
        return None
    return m.group(1), re.sub(r"\.git$", "", m.group(2))


def main_crate(name: str, repo_url) -> bool:
    r = repo_of(repo_url)
    return bool(r) and norm(r[1]) == norm(name) and not SUBCRATE_SUFFIX.search(name.lower())


def i3(name: str, v0: dict) -> dict:
    if not main_crate(name, v0.get("repository")):
        return _fail("not the main crate of its own GitHub repository", repository=v0.get("repository"))
    return _ok(repository=v0.get("repository"))


def prefilter(listed: dict) -> bool:
    """I3 on the listing's name and current repository; used only to choose which crates get a detail call."""
    return main_crate(listed["name"], listed.get("repository"))


# ---- README text


def html_to_text(h: str) -> str:
    """README prose: code blocks, scripts, images, tags and URLs removed (pilot rules.html_to_text)."""
    h = re.sub(r"<pre.*?</pre>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<img[^>]*>", " ", h, flags=re.I)
    h = re.sub(r"<[^>]+>", " ", h)
    t = _html.unescape(h)
    t = re.sub(r"https?://\S+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def prose_chars(h: str) -> int:
    return len(html_to_text(h or ""))


def html_to_md(h: str) -> str:
    """README as markdown (pilot brief.html_to_md); I4b reads this form, as the pilot's 5-of-47 count did."""
    h = re.sub(r"<(script|style).*?</\1>", " ", h, flags=re.S | re.I)

    def pre(m):
        body = _html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))
        lines = body.strip("\n").split("\n")
        if len(lines) > 12:
            lines = lines[:12] + ["..."]
        return "\n```\n" + "\n".join(lines) + "\n```\n"

    h = re.sub(r"<pre[^>]*>(.*?)</pre>", pre, h, flags=re.S | re.I)
    h = re.sub(r"<img[^>]*>", "", h, flags=re.I)
    for i in range(1, 7):
        h = re.sub(rf"<h{i}[^>]*>(.*?)</h{i}>", lambda m: "\n\n" + "#" * min(i + 1, 4) + " " + m.group(1) + "\n\n",
                   h, flags=re.S | re.I)
    h = re.sub(r"<li[^>]*>", "\n- ", h, flags=re.I)
    h = re.sub(r"</?(p|div|ul|ol|table|tr|br|blockquote)[^>]*>", "\n", h, flags=re.I)
    h = re.sub(r"<code[^>]*>(.*?)</code>", r"`\1`", h, flags=re.S | re.I)
    h = re.sub(r"<(strong|b)>(.*?)</\1>", r"**\2**", h, flags=re.S | re.I)
    h = re.sub(r"<[^>]+>", "", h)
    t = _html.unescape(h)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n\s*\n+", "\n\n", t)
    return t.strip()


def strip_markup(md: str) -> str:
    t = re.sub(r"```.*?```", " ", md, flags=re.S)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    return re.sub(r"https?://\S+", " ", t)


def is_english(md: str) -> bool:
    """Pilot bin/frame_rules.is_english: 300 letters or more, 90 percent ASCII, stop-word share 0.12 or more."""
    t = strip_markup(md)
    letters = [c for c in t if c.isalpha()]
    if len(letters) < 300:
        return False
    if sum(1 for c in letters if c.isascii()) / len(letters) < 0.9:
        return False
    words = re.findall(r"[a-z']+", t.lower())
    return len(words) > 0 and sum(w in STOP_WORDS for w in words) / len(words) >= 0.12


# ---- I4, I4b, I5, I5b


def i4(v0: dict, readme_status, readme_html) -> dict:
    if not (v0.get("description") or "").strip():
        return _fail("first version has no description")
    if not v0.get("readme_path"):
        return _fail("first version has no README")
    if readme_status != 200:
        return _fail("README static file not found", status=readme_status)
    n = prose_chars(readme_html)
    if n < MIN_PROSE:
        return _fail("README prose under 1,000 characters", prose_chars=n)
    return _ok(prose_chars=n)


def i4b(readme_html) -> dict:
    if not is_english(html_to_md(readme_html or "")):
        return _fail("README prose is not English")
    return _ok()


def exclude_hits(name: str, desc, prose) -> list:
    hay = " ".join([name, desc or "", (prose or "")[:600]]).lower()
    return [p for p in EXCLUDE if re.search(p, hay)]


def i5(name: str, v0: dict, readme_html) -> dict:
    """Not a non-offer. With readme_html None only the name and description are checked (an early, sound check)."""
    hits = exclude_hits(name, v0.get("description"), html_to_text(readme_html) if readme_html else "")
    if hits:
        return _fail("non-offer wording", hits=hits)
    return _ok(hits=[])


def i5b(v0: dict) -> dict:
    if (v0.get("num") or "").startswith("0.0.0"):
        return _fail("version 0.0.0 (name reservation)")
    loc = (v0.get("linecounts") or {}).get("total_code_lines")
    if loc is None:
        return _fail("no line counts on the first version")
    if loc < MIN_CODE_LINES:
        return _fail("under 100 lines of code", code_lines=loc)
    return _ok(code_lines=loc)


# ---- I6


def i6_query(repos) -> str:
    repos = list(repos)
    if not 1 <= len(repos) <= MAX_REPOS_PER_SEARCH:
        raise RulesError(f"I6 search takes 1 to {MAX_REPOS_PER_SEARCH} repositories, got {len(repos)}")
    return " ".join(f"repo:{o}/{r}" for o, r in repos) + " fork:true"


def i6(gh_item) -> dict:
    """gh_item is the search result for the repository, or None when search did not find it."""
    if gh_item is None:
        return _ok("not found by search; kept", flag="repo_unverified")
    created = parse_time(gh_item["created_at"])
    if gh_item.get("fork"):
        return _fail("repository is a fork", repo_created_at=gh_item["created_at"])
    if created < REPO_CREATED_FROM:
        return _fail("repository created before 2026-07-01", repo_created_at=gh_item["created_at"])
    return _ok(repo_created_at=gh_item["created_at"],
               owner_type=(gh_item.get("owner") or {}).get("type"))


# ---- I7


def owner_of(listed: dict):
    r = repo_of(listed.get("repository"))
    return r[0].lower() if r else None


def i7_winners(prefiltered) -> set:
    """Among all prefiltered crates on the processed pages, the earliest created per repository owner."""
    best = {}
    for c in prefiltered:
        o = owner_of(c)
        if o is None:
            continue
        key = (parse_time(c["created_at"]), canon(c["name"]))
        if o not in best or key < best[o][0]:
            best[o] = (key, c["name"])
    return {name for _, name in best.values()}


def i7(is_winner: bool) -> dict:
    return _ok() if is_winner else _fail("not the earliest prefiltered crate of its repository owner")


# ---- I8


def i8(name: str, v0: dict, at: dt.datetime, user_crates) -> dict:
    """The publisher owns at most 9 other crates created in [L - 30 days, L)."""
    if not (v0.get("published_by") or {}).get("id"):
        return _fail("no publisher on the first version")
    lo = at - dt.timedelta(days=BULK_DAYS)
    n = sum(1 for c in user_crates
            if canon(c["name"]) != canon(name) and lo <= parse_time(c["created_at"]) < at)
    if n > BULK_MAX_OTHERS:
        return _fail("bulk publisher", count=n)
    return _ok(count=n)


def kind(v0: dict) -> str:
    return KIND_TOOL if v0.get("bin_names") else KIND_LIB


def evaluate(rec: dict, seen: frozenset, window=CORE_WINDOW) -> dict:
    """Every rule on one complete record: name, detail, readme_status, readme_html, github, user_crates, i7_winner."""
    name, v0 = rec["name"], first_version(rec["detail"])
    rules = {
        "I1": i1(name, v0, seen, window), "I2": i2(v0), "I3": i3(name, v0),
        "I4": i4(v0, rec["readme_status"], rec["readme_html"]), "I4b": i4b(rec["readme_html"]),
        "I5": i5(name, v0, rec["readme_html"] or ""), "I5b": i5b(v0), "I6": i6(rec["github"]),
        "I7": i7(rec["i7_winner"]), "I8": i8(name, v0, launch(v0), rec["user_crates"]),
    }
    return {"rules": rules, "eligible": all(r["ok"] for r in rules.values()), "kind": kind(v0)}
