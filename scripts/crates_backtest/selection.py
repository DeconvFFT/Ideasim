"""Case-control selection (frame sections 1, 3 and 4): Stage A, Stage B, the stop rules and the extension.

Stage A. Pages are read in draw order. Every prefiltered crate on them with listing all-time downloads >= 500 gets
the full check and, if eligible, a label. After each page, I7 is judged again over all prefiltered crates read so far
(a later page can only take a crate's place, never give one back). Stop after the page on which the eligible y = 1
crates reach TARGET_CASES, or after CORE_PAGES pages. Then, if they are fewer than EXTEND_BELOW, extend the window
back to 2026-07-01: I1 uses the extended window for every crate, and up to EXTENSION_PAGES more pages are drawn from
the same stream over the extended window, with the same target.

Stage B. Every prefiltered crate on the processed pages, in sha256("20261216:" + name) order, is checked and, if
eligible, labelled. An eligible y = 0 crate becomes a control of its kind until each kind has 1.2 times as many
controls as cases. Stage B is the shortest prefix of that order that fills every quota; all of it is kept for the
prevalence estimate.

GitHub search answers (I6) are settled lazily, 8 repositories a call. In Stage A a page leaves its waiting crates
unsettled unless 8 have gathered or the count could reach the target; in Stage B the next waiting crates in sha256
order fill the call. Neither changes any decision: a decision is made only once every crate it depends on is settled.
Labels (frame section 5) come from the `labeler` callable: labeler(check) -> dict with "y" in {0, 1}.

Outputs in the output folder: pages.jsonl, prefiltered.jsonl, candidates.jsonl (no labels, no downloads),
labels.jsonl and selection.json, all a function of the raw store, so a re-run writes the same bytes. What differs
between runs (requests made, the running count after each page) is appended to runs.jsonl.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from . import frame
from . import rules_v2 as R
from .checks import Checker, window_name
from .listing import Draws, Pages, fetch_page

OUTPUTS = ("pages.jsonl", "prefiltered.jsonl", "candidates.jsonl", "labels.jsonl", "selection.json")
KINDS = (R.KIND_LIB, R.KIND_TOOL)


class SelectionError(RuntimeError):
    pass


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stage_b_key(name: str, salt: str = frame.STAGE_B_SALT) -> str:
    return hashlib.sha256((salt + name).encode("utf-8")).hexdigest()


def _write(path: Path, text: str) -> None:
    tmp = path.with_name(f".tmp-{path.name}-{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _jsonl(rows) -> str:
    return "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)


class _Run:
    def __init__(self, client, gh, labeler, seen, draws, min_downloads):
        self.client, self.gh, self.labeler = client, gh, labeler
        self.checker = Checker(client, gh, seen)
        self.pages, self.draws = Pages(), draws
        self.window = R.CORE_WINDOW
        self.min_downloads = min_downloads
        self.memo, self.labels, self.stage_a, self.page_rows, self.progress = {}, {}, [], [], []

    def winners(self) -> set:
        return {R.canon(n) for n in R.i7_winners([c.as_rule_input() for c in self.pages.prefiltered()])}

    def check(self, key: str, winners: set):
        mk = (key, window_name(self.window), key in winners)
        if mk not in self.memo:
            self.memo[mk] = self.checker.pre(self.pages.crates[key], key in winners, self.window)
        return self.memo[mk]

    def settle(self, checks, everything: bool = False) -> None:
        """Ask GitHub about waiting crates (whole batches of 8 only, unless `everything`), then finish and label."""
        unknown = []
        for c in checks:
            if c.awaiting_i6 and not self.gh.is_known(c.repo) and c.repo not in unknown:
                unknown.append(c.repo)
        n = len(unknown) if everything else len(unknown) - len(unknown) % R.MAX_REPOS_PER_SEARCH
        if n:
            self.gh.lookup(unknown[:n])
        for c in checks:
            if c.awaiting_i6 and self.gh.is_known(c.repo):
                self.checker.finish(c)
            self.label(c)

    def label(self, c) -> None:
        key = R.canon(c.name)
        if c.eligible and key not in self.labels:
            lab = self.labeler(c)
            if not isinstance(lab, dict) or lab.get("y") not in (0, 1) or isinstance(lab.get("y"), bool):
                raise SelectionError(f"labeler returned {lab!r} for {c.name}: a label needs y = 0 or 1")
            self.labels[key] = lab

    def y(self, c) -> int | None:
        return self.labels[R.canon(c.name)]["y"] if c.eligible else None

    def count(self, checks) -> tuple[int, int]:
        return sum(1 for c in checks if self.y(c) == 1), sum(1 for c in checks if c.eligible is None)

    def stage_a_checks(self, winners):
        return [self.check(k, winners) for k in self.stage_a]

    def read_page(self, k: int) -> None:
        d = self.draws.get(k)
        new = self.pages.add(k, fetch_page(self.client, d))
        fresh = [c for c in new if c.prefiltered and c.downloads >= self.min_downloads]
        self.stage_a += [R.canon(c.name) for c in fresh]
        self.page_rows.append({"draw": k, "phase": d.phase, "t": d.t, "T": d.iso, "seek": d.token, "url": d.url,
                               "new_crates": len(new), "new_prefiltered": sum(c.prefiltered for c in new),
                               "new_stage_a": len(fresh)})


def run(out, client, gh, labeler, *, seen=None, target=frame.TARGET_CASES, core_pages=frame.CORE_PAGES,
        extend_below=frame.EXTEND_BELOW, extension_pages=frame.EXTENSION_PAGES, ratio=frame.CONTROL_RATIO,
        min_downloads=frame.STAGE_A_MIN_DOWNLOADS, seed=frame.SEED, expect_rules_sha256=None, draws=None) -> dict:
    """Run both stages into `out`. `draws` replaces the seeded page times in tests only."""
    out = Path(out)
    rules_sha = file_sha256(R.RULES_PATH)
    if expect_rules_sha256 is not None and expect_rules_sha256 != rules_sha:
        raise SelectionError(f"rules_v2.py has sha256 {rules_sha}, the frame records {expect_rules_sha256}")
    seen = R.load_seen() if seen is None else frozenset(R.canon(n) for n in seen)
    s = _Run(client, gh, labeler, seen, draws if draws is not None else Draws(seed, core_pages), min_downloads)
    calls0, gh0 = client.network_calls, gh.calls

    # ---- Stage A
    k, extended, reason = 0, False, None
    while reason is None:
        k += 1
        s.read_page(k)
        w = s.winners()
        checks = s.stage_a_checks(w)
        s.settle(checks)
        n, waiting = s.count(checks)
        if n + waiting >= target:
            s.settle(checks, everything=True)
            n, waiting = s.count(checks)
        s.progress.append({"draw": k, "cases": n, "waiting": waiting})
        if n >= target:
            reason = "target reached"
        elif not extended and k == core_pages:
            s.settle(checks, everything=True)
            if s.count(checks)[0] >= extend_below:
                reason = "core page cap"
            else:
                extended, s.window = True, R.EXTENDED_WINDOW
                checks = s.stage_a_checks(w)
                s.settle(checks, everything=True)
                if s.count(checks)[0] >= target:
                    reason = "target reached"
        elif extended and k == core_pages + extension_pages:
            reason = "extension page cap"
    w = s.winners()
    checks = s.stage_a_checks(w)
    s.settle(checks, everything=True)
    cases = {kind: [] for kind in KINDS}
    for c in checks:
        if s.y(c) == 1:
            cases[c.kind].append(c.name)
    stage_a_calls, stage_a_gh = client.network_calls - calls0, gh.calls - gh0

    # ---- Stage B
    order = sorted(s.pages.prefiltered(), key=lambda c: stage_b_key(c.name))
    quota = {kind: -(-len(cases[kind]) * ratio[0] // ratio[1]) for kind in KINDS}
    controls = {kind: [] for kind in KINDS}
    in_b = []

    def filled():
        return all(len(controls[kind]) >= quota[kind] for kind in KINDS)

    for i, item in enumerate(order):
        if filled():
            break
        c = s.check(R.canon(item.name), w)
        if c.awaiting_i6 and not s.gh.is_known(c.repo):
            batch, j = [c.repo], i + 1
            while len(batch) < R.MAX_REPOS_PER_SEARCH and j < len(order):
                cj = s.check(R.canon(order[j].name), w)
                if cj.awaiting_i6 and not s.gh.is_known(cj.repo) and cj.repo not in batch:
                    batch.append(cj.repo)
                j += 1
            s.gh.lookup(batch)
        s.settle([c])
        in_b.append(R.canon(item.name))
        if s.y(c) == 0 and len(controls[c.kind]) < quota[c.kind]:
            controls[c.kind].append(c.name)

    # ---- outputs
    rank = {R.canon(c.name): i for i, c in enumerate(order)}
    in_a, in_b_set = set(s.stage_a), set(in_b)
    pref_rows = [{"name": c.name, "page": c.page, "created_at": c.created_at, "repository": c.repository,
                  "owner": R.owner_of(c.as_rule_input()), "i7_winner": R.canon(c.name) in w,
                  "stage_b_rank": rank[R.canon(c.name)], "stage_b_key": stage_b_key(c.name)} for c in order]
    cand_rows, label_rows = [], []
    for c in order:
        key = R.canon(c.name)
        if key not in in_a and key not in in_b_set:
            continue
        row = s.check(key, w).row()
        row.update({"stage_a": key in in_a, "in_stage_b": key in in_b_set, "stage_b_rank": rank[key]})
        cand_rows.append(row)
        if key in s.labels:
            label_rows.append({"name": c.name, "label": s.labels[key]})
    b_checks = [s.check(key, w) for key in in_b]
    summary = {
        "seed": seed, "rules_v2_sha256": rules_sha, "seen_sha256": R.SEEN_SHA256,
        "frame_sha256": file_sha256(Path(frame.__file__)),
        "params": {"target": target, "core_pages": core_pages, "extend_below": extend_below,
                   "extension_pages": extension_pages, "control_ratio": list(ratio), "min_downloads": min_downloads},
        "pages_processed": k, "stop_reason": reason, "extended": extended, "window": window_name(s.window),
        "stage_a": {"checked": len(s.stage_a), "eligible": sum(1 for c in checks if c.eligible)},
        "cases": {kind: sorted(v, key=stage_b_key) for kind, v in cases.items()},
        "controls": controls, "quota": quota,
        "stage_b": {"checked": len(in_b), "of": len(order), "complete": filled(),
                    "eligible": {kind: sum(1 for c in b_checks if c.eligible and c.kind == kind) for kind in KINDS},
                    "successes": {kind: sum(1 for c in b_checks if s.y(c) == 1 and c.kind == kind)
                                  for kind in KINDS}},
    }
    out.mkdir(parents=True, exist_ok=True)
    _write(out / "pages.jsonl", _jsonl(s.page_rows))
    _write(out / "prefiltered.jsonl", _jsonl(pref_rows))
    _write(out / "candidates.jsonl", _jsonl(cand_rows))
    _write(out / "labels.jsonl", _jsonl(label_rows))
    _write(out / "selection.json", json.dumps(summary, indent=1, sort_keys=True) + "\n")
    with open(out / "runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"crates_io_calls": client.network_calls - calls0, "github_calls": gh.calls - gh0,
                            "stage_a_crates_io_calls": stage_a_calls, "stage_a_github_calls": stage_a_gh,
                            "stop_reason": reason, "progress": s.progress}, sort_keys=True) + "\n")
    return json.loads(json.dumps(summary))
