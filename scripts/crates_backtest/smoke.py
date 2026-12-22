"""A small real-network check of the pipeline that cannot touch the build's sample.

It reads one short listing page (10 crates) at one of the pilot's own page times, then one crate's record, its
README and its GitHub search answer, and applies the rules. Guards, all checked before the first request where
possible: the page time must be one the pilot already read (taken from its request log, never a draw with the build
seed), the crate must be in seen_crates.txt, and if the page holds any crate outside that list the stored page is
deleted unread and the smoke stops. I8 is skipped: a publisher's crate list carries other crates' download counts.
Nothing in the report is a download count.

    python -m crates_backtest.smoke --out DIR --time 2026-09-26T23:29:35Z --crate <name in seen_crates.txt>
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import rules_v2 as R
from .checks import DETAIL_URL, README_URL
from .listing import seek_token

# The seven listing pages of the designer's pilot (reg/requests.log, 2026-12-15). Their crates are all barred by I1.
PILOT_PAGE_TIMES = ("2026-09-20T12:00:00Z", "2026-09-26T23:29:35Z", "2026-09-30T14:00:18Z", "2026-10-01T08:46:05Z",
                    "2026-10-01T22:10:05Z", "2026-10-04T19:27:28Z", "2026-10-12T19:40:15Z")
SMOKE_URL = "https://crates.io/api/v1/crates?sort=new&per_page=10&seek={token}"


class SmokeError(RuntimeError):
    pass


def run(client, gh, page_time: str, crate: str) -> dict:
    if page_time not in PILOT_PAGE_TIMES:
        raise SmokeError(f"{page_time} is not one of the pilot's page times; the smoke reads only those")
    seen = R.load_seen()
    if R.canon(crate) not in seen:
        raise SmokeError(f"{crate!r} is not in seen_crates.txt; the smoke reads only seen crates")
    t = dt.datetime.fromisoformat(page_time.replace("Z", "+00:00")).timestamp()
    url = SMOKE_URL.format(token=seek_token(t))
    page = client.get(url)
    names = [c["name"] for c in page.json().get("crates", [])]
    if any(R.canon(n) not in seen for n in names):
        client.store.drop(url)
        raise SmokeError("the page holds a crate not in seen_crates.txt; its stored copy was deleted unread")
    e = client.get(DETAIL_URL.format(name=crate))
    if e.status != 200:
        raise SmokeError(f"crate record for {crate} returned HTTP {e.status}")
    rec = e.json()
    name, v0 = rec["crate"]["name"], R.first_version(rec)
    r = client.get(README_URL.format(name=name, num=v0["num"]))
    html = r.body.decode("utf-8", "replace") if r.status == 200 else None
    rules = {"I1": R.i1(name, v0, seen), "I2": R.i2(v0), "I3": R.i3(name, v0), "I4": R.i4(v0, r.status, html),
             "I5b": R.i5b(v0)}
    if html is not None:
        rules.update({"I4b": R.i4b(html), "I5": R.i5(name, v0, html)})
    repo = R.repo_of(v0.get("repository"))
    if repo:
        rules["I6"] = R.i6(gh.lookup([repo])[repo])
    return {"page": {"time": page_time, "url": url, "crates": len(names), "all_seen": True, "sha256": page.sha256,
                     "retrieved_at": page.retrieved_at},
            "crate": name, "first_version": v0["num"], "first_publish": v0["created_at"], "kind": R.kind(v0),
            "readme_status": r.status, "rules": rules,
            "sources": [{"url": x.key, "status": x.status, "sha256": x.sha256, "retrieved_at": x.retrieved_at}
                        for x in (e, r)]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--time", required=True, choices=PILOT_PAGE_TIMES)
    ap.add_argument("--crate", required=True)
    a = ap.parse_args(argv)
    from .client import Client
    from .github import GitHubSearch
    rep = run(Client(a.out), GitHubSearch(a.out), a.time, a.crate)
    json.dump(rep, sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
