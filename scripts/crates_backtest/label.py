"""The label (frame section 5): organic downloads S over the dates D0+3 to D0+59, per version, exact for every item.

S sums, over every version created by D0+59 (yanked ones included) and every UTC date t in [D0+3, D0+59], that
version's daily downloads, leaving out the version's own publish date and the two dates after it. y = 1 if S >= 500.
The raw count sums every version's downloads over D0 to D0+59. Both are exact integers, for failures too.

Where each day comes from, for a build run on UTC date X:
- dates at or after X - 89 from `/api/v1/crates/<name>/downloads`, which itemises the 5 newest versions, and
  `/api/v1/crates/<name>/<num>/downloads` for every other version in the horizon. `extra_downloads` is never read.
  X is taken from each answer's own retrieval time, so a stored answer keeps the dates it covered when fetched.
- dates before that from `https://static.crates.io/archive/version-downloads/<date>.csv`, which appears at
  <date> + 91 days, 23:30 UTC. A file is never asked for before then, and a file that is due but missing is not kept.
- the dates in between (X - 91 and X - 90) are in neither source: the label waits, at most 2 days. Never imputed.
  If only the raw count needs such a date, the label comes back with raw None and `raw_wait`. If S needs one, y can
  still be proven without it: S over the readable days already 500 or more proves y = 1, and all-time downloads
  under 500 (read once the horizon settled) prove y = 0, the frame's own shortcut. Then the label comes back with y, its
  `y_proof`, S None and `S_wait`. Otherwise LabelWait is raised, naming the crate, the dates and when to run again.
  The `labels` build stage fills every S and raw count that waited, from the answers already stored, so selection is
  never held up by a count it does not need.
"""
from __future__ import annotations

import bisect
import collections
import datetime as dt
from array import array
from dataclasses import dataclass
from urllib.parse import quote

from . import rules_v2 as R
from .checks import DETAIL_URL

OUTCOME_DEFINITION = (
    "y = 1 if organic downloads S >= 500, where S = sum over versions v and UTC dates t in [D0+3, D0+59] of crates.io "
    "daily downloads(v, t), leaving out each version's own publish date and the two following dates; D0 = UTC date "
    "of the crate's first publish. Fixed 2026-12-15 before any eligible label was read.")
THRESHOLD = 500
SENSITIVITY_S = 1650                 # the first-registered threshold, kept as a sensitivity label
SENSITIVITY_RAW = 1000               # raw downloads over D0..D0+59, kept as a sensitivity label
HORIZON_DAYS = 59                    # outcome_date = D0 + 59
FIRST_DAY = 3                        # S starts at D0 + 3
SPIKE_DAYS = 2                       # a version's publish date and the next two are left out
API_DAYS = 89                        # the downloads endpoints hold dates from X - 89 on (frame section 5)
ARCHIVE_DAYS = 91                    # the archive file for date t appears at t + 91 days, 23:30 UTC
ARCHIVE_TIME = dt.time(23, 30)
ARCHIVE_MARGIN = dt.timedelta(minutes=15)
MIDNIGHT_MARGIN = dt.timedelta(minutes=10)   # an answer this close to midnight may come from the next server day
SETTLE_DAYS = 2                      # a horizon is read only once its last day is this many days old
MISSING_RETRY = dt.timedelta(days=1)  # a due archive file that is missing is asked again a day later
ARCHIVE_CACHE = 32                   # parsed archive days kept in memory

CRATE_DL_URL = "https://crates.io/api/v1/crates/{name}/downloads"
VERSION_DL_URL = "https://crates.io/api/v1/crates/{name}/{num}/downloads"
ARCHIVE_URL = "https://static.crates.io/archive/version-downloads/{date}.csv"
ARCHIVE_HEADER = b"version_id,downloads"
UTC = dt.timezone.utc
DAY = dt.timedelta(days=1)


class LabelError(RuntimeError):
    pass


@dataclass(frozen=True)
class Wait:
    name: str
    part: str            # "S" (holds up y) or "raw" (the sensitivity count only)
    dates: tuple         # ISO dates that are in neither source yet
    until: str           # ISO UTC time from which a re-run can read them

    def line(self) -> str:
        return f"{self.name}: {self.part} needs {', '.join(self.dates)}; run again from {self.until}"


class LabelWait(RuntimeError):
    def __init__(self, waits):
        self.waits = list(waits)
        super().__init__("labels wait for archive files: " + "; ".join(w.line() for w in self.waits))


def iso(t: dt.datetime) -> str:
    return t.astimezone(UTC).isoformat().replace("+00:00", "Z")


def api_from(retrieved_at: str) -> dt.date:
    """The first date a downloads answer retrieved at this time holds."""
    return (R.parse_time(retrieved_at) + MIDNIGHT_MARGIN).date() - dt.timedelta(days=API_DAYS)


def archive_due(t: dt.date) -> dt.datetime:
    return dt.datetime.combine(t + dt.timedelta(days=ARCHIVE_DAYS), ARCHIVE_TIME, UTC) + ARCHIVE_MARGIN


def horizon(d0: dt.date) -> tuple[dt.date, dt.date]:
    return d0, d0 + dt.timedelta(days=HORIZON_DAYS)


def in_s(t: dt.date, p: dt.date, d0: dt.date) -> bool:
    """Does version v (published on date p) count on date t in S?"""
    return d0 + dt.timedelta(days=FIRST_DAY) <= t <= d0 + dt.timedelta(days=HORIZON_DAYS) \
        and not p <= t <= p + dt.timedelta(days=SPIKE_DAYS)


def organic(series: dict, published: dict, d0: dt.date) -> dict:
    """series {version id: {date: downloads}}, published {version id: publish date} -> S, raw and S's top 3 dates."""
    lo, hi = horizon(d0)
    s = raw = 0
    per_date = collections.Counter()
    for v, rows in series.items():
        for t, n in rows.items():
            if lo <= t <= hi:
                raw += n
                if in_s(t, published[v], d0):
                    s += n
                    per_date[t] += n
    return {"S": s, "raw": raw, "top3_S": sum(n for _, n in per_date.most_common(3))}


def _days(lo: dt.date, hi: dt.date):
    t = lo
    while t <= hi:
        yield t
        t += DAY


class ArchiveDay:
    """One archive file, parsed into sorted version ids and their downloads."""

    def __init__(self, body: bytes, date: str):
        lines = body.split(b"\n")
        if lines[0].strip() != ARCHIVE_HEADER:
            raise LabelError(f"archive {date} does not start with {ARCHIVE_HEADER!r}")
        pairs = sorted(tuple(map(int, ln.split(b","))) for ln in lines[1:] if ln.strip())
        self.ids = array("q", (a for a, _ in pairs))
        self.n = array("q", (b for _, b in pairs))
        if any(self.ids[i] == self.ids[i + 1] for i in range(len(self.ids) - 1)):
            raise LabelError(f"archive {date} lists a version twice")

    def get(self, vid: int) -> int:
        i = bisect.bisect_left(self.ids, vid)
        return self.n[i] if i < len(self.ids) and self.ids[i] == vid else 0


def _source(e, use: str) -> dict:
    return {"url": e.key, "status": e.status, "sha256": e.sha256, "retrieved_at": e.retrieved_at, "use": use}


class Labeler:
    """labeler(check) -> label dict, for selection.run; `label(name)` re-reads everything from the raw store."""

    def __init__(self, client):
        self.client = client
        self._days: collections.OrderedDict = collections.OrderedDict()

    def __call__(self, check) -> dict:
        return self.label(check.name)

    def now(self) -> dt.datetime:
        return self.client.clock.now()

    def _json(self, url: str):
        e = self.client.get(url)
        if e.status != 200:
            raise LabelError(f"GET {url} returned HTTP {e.status}")
        return e, e.json()

    def archive(self, t: dt.date):
        """(entry, ArchiveDay) for a due archive file, or None if it is missing (then nothing is kept)."""
        url = ARCHIVE_URL.format(date=t.isoformat())
        if url in self._days:
            self._days.move_to_end(url)
            return self._days[url]
        e = self.client.get(url)
        if e.status == 404:
            self.client.store.drop(url)
            return None
        if e.status != 200:
            raise LabelError(f"GET {url} returned HTTP {e.status}")
        self._days[url] = (e, ArchiveDay(e.body, t.isoformat()))
        if len(self._days) > ARCHIVE_CACHE:
            self._days.popitem(last=False)
        return self._days[url]

    def label(self, name: str) -> dict:
        e_rec, rec = self._json(DETAIL_URL.format(name=name))
        name = rec["crate"]["name"]
        d0 = R.launch(R.first_version(rec)).date()
        lo, hi = horizon(d0)
        now = self.now()
        settled = dt.datetime.combine(hi + dt.timedelta(days=SETTLE_DAYS), dt.time(), UTC)
        if now < settled:
            raise LabelWait([Wait(name, "S", (hi.isoformat(),), iso(settled))])
        vers = sorted((v for v in rec["versions"] if R.parse_time(v["created_at"]).date() <= hi),
                      key=lambda v: (R.parse_time(v["created_at"]), v["id"]))
        pub = {v["id"]: R.parse_time(v["created_at"]).date() for v in vers}
        series = {v["id"]: {} for v in vers}
        covered = {v["id"]: api_from(iso(now)) for v in vers}   # first date each version's API answer holds
        sources = []
        crate_url = CRATE_DL_URL.format(name=name)
        if self.client.store.get(crate_url) is not None or hi >= api_from(iso(now)):
            e, body = self._json(crate_url)
            sources.append(_source(e, "daily downloads, 5 newest versions"))
            rows = collections.defaultdict(dict)
            for r in body.get("version_downloads") or []:
                rows[r["version"]][dt.date.fromisoformat(r["date"])] = int(r["downloads"])
            listed = {v["id"] for v in rec["versions"]}
            unknown = sorted(vid for vid, rs in rows.items() if vid not in listed and min(rs) <= hi)
            if unknown:
                raise LabelError(f"{name}: horizon downloads for versions its crate record does not list: {unknown}")
            for v in vers:
                vid = v["id"]
                covered[vid] = api_from(e.retrieved_at)
                if vid in rows:
                    series[vid] = rows[vid]
                    continue
                url = VERSION_DL_URL.format(name=name, num=quote(v["num"], safe="+"))
                ev, body_v = self._json(url)
                sources.append(_source(ev, f"daily downloads of version {v['num']}"))
                covered[vid] = api_from(ev.retrieved_at)
                series[vid] = {dt.date.fromisoformat(r["date"]): int(r["downloads"])
                               for r in body_v.get("version_downloads") or [] if r["version"] == vid}
        for vid in series:  # each (version, date) has one source: the API from its first held date on
            series[vid] = {t: n for t, n in series[vid].items() if t >= covered[vid]}

        need = collections.defaultdict(list)  # archive date -> versions that need it
        for v in vers:
            vid = v["id"]
            for t in _days(max(lo, pub[vid]), min(hi, covered[vid] - DAY)):
                need[t].append(vid)
        s_dates = {t for t, vids in need.items() if any(in_s(t, pub[vid], d0) for vid in vids)}
        late = {t: archive_due(t) for t in need if now < archive_due(t)}
        used = []
        for t in sorted(set(need) - set(late)):
            got = self.archive(t)
            if got is None:
                late[t] = max(archive_due(t), now) + MISSING_RETRY
                continue
            e, day = got
            used.append(t.isoformat())
            sources.append(_source(e, f"archive day {t.isoformat()}"))
            for vid in need[t]:
                series[vid][t] = day.get(vid)
        waits = self._waits(name, late, s_dates)
        out = organic(series, pub, d0)  # without the days that wait: a lower bound of S
        y, proof = int(out["S"] >= THRESHOLD), None
        if waits.get("S"):
            all_time = rec["crate"].get("downloads")
            after_horizon = R.parse_time(e_rec.retrieved_at) >= settled  # every horizon day counted by then
            if out["S"] >= THRESHOLD:
                y, proof = 1, "S over the readable days is 500 or more"
            elif after_horizon and isinstance(all_time, int) and all_time < THRESHOLD:
                y, proof = 0, "all-time downloads under 500"
            else:
                raise LabelWait([waits["S"]])
        s = None if proof else out["S"]
        raw = None if waits.get("raw") else out["raw"]

        def wait(part):
            return None if part not in waits else {"dates": list(waits[part].dates), "until": waits[part].until}

        return {
            "y": y, "S": s, "y_proof": proof, "raw": raw, "d0": d0.isoformat(), "outcome_date": hi.isoformat(),
            "versions_in_horizon": len(vers),
            "sensitivity": {"S_ge_1650": None if s is None else s >= SENSITIVITY_S,
                            "raw_ge_1000": None if raw is None else raw >= SENSITIVITY_RAW},
            "spike": None if s is None else {"top3_S": out["top3_S"], "flag": bool(y and 2 * out["top3_S"] > s)},
            "S_wait": wait("S"), "raw_wait": wait("raw"), "archive_dates": used, "sources": sources,
        }

    @staticmethod
    def _waits(name: str, late: dict, s_dates: set) -> dict:
        out = {}
        for part, dates in (("S", sorted(t for t in late if t in s_dates)), ("raw", sorted(late))):
            if dates:
                out[part] = Wait(name, part, tuple(t.isoformat() for t in dates), iso(max(late[t] for t in dates)))
        return out
