"""The reproducibility check of frame section 5: recompute every label from the archive alone, once it covers them.

Run it after the archive file of every horizon date exists: for the core window that is after 2027-03-14 (the last
horizon date, 2026-12-12, plus 91 days, 23:30 UTC). It refuses to start earlier and says from when it can run. It reads
each labelled crate's versions from the stored crate record, fetches each needed archive day once (kept in the raw
store with its sha256), and reports every crate whose S or raw count differs from its label.
"""
from __future__ import annotations

import collections
import datetime as dt
import json

from . import label as L
from . import rules_v2 as R
from .checks import DETAIL_URL
from .items import read_jsonl, write_text


class RecomputeError(RuntimeError):
    pass


def recompute(out, client) -> dict:
    rows = read_jsonl(out / "labels_complete.jsonl")
    crates, need = {}, collections.defaultdict(list)
    for r in rows:
        rec = client.get(DETAIL_URL.format(name=r["name"])).json()
        d0 = R.launch(R.first_version(rec)).date()
        lo, hi = L.horizon(d0)
        pub = {v["id"]: R.parse_time(v["created_at"]).date() for v in rec["versions"]
               if R.parse_time(v["created_at"]).date() <= hi}
        crates[r["name"]] = (d0, pub, {vid: {} for vid in pub})
        for vid, p in pub.items():
            t = max(lo, p)
            while t <= hi:
                need[t].append((r["name"], vid))
                t += L.DAY
    now = client.clock.now()
    due = max((L.archive_due(t) for t in need), default=now)
    if now < due:
        raise RecomputeError(f"the archive does not yet hold every horizon date; run the recompute from {L.iso(due)}")
    used = []
    for t in sorted(need):
        e = client.get(L.ARCHIVE_URL.format(date=t.isoformat()))
        if e.status != 200:
            raise RecomputeError(f"archive day {t} returned HTTP {e.status}")
        used.append({"date": t.isoformat(), "sha256": e.sha256, "retrieved_at": e.retrieved_at})
        day = L.ArchiveDay(e.body, t.isoformat())
        for name, vid in need[t]:
            crates[name][2][vid][t] = day.get(vid)
    disagree = []
    for r in rows:
        d0, pub, series = crates[r["name"]]
        got = L.organic(series, pub, d0)
        lab = r["label"]
        if (got["S"], got["raw"]) != (lab["S"], lab["raw"]):
            disagree.append({"name": r["name"], "S_label": lab["S"], "S_archive": got["S"], "raw_label": lab["raw"],
                             "raw_archive": got["raw"], "y_changes": int(got["S"] >= L.THRESHOLD) != lab["y"]})
    report = {"ran_at": L.iso(now), "checked": len(rows), "agree": len(rows) - len(disagree), "disagree": disagree,
              "archive_days": used}
    write_text(out / "recompute.json", json.dumps(report, indent=1, sort_keys=True) + "\n")
    return report
