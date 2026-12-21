"""Build the crates.io backtest set, one stage at a time (frame sections 4 to 9).

    python scripts/crates_backtest/build.py <stage> --out DIR [--dry-run] [stage options]

Stages, in build order. Each reads the raw store first, so a stopped stage resumes by running it again.
  select     Stage A, Stage B and the label of every eligible crate checked (frame sections 3 to 5).
             Needs --expect-rules-sha256, the rules_v2.py hash the frame records.
  labels     Completes every label: fills raw counts that waited for an archive file. Lists every crate that still
             waits, and until when, and exits 75; run it again from then.
  blind      Writes blind/read.md and blind/read.json: 20 eligible candidates with stage and downloads hidden
             (section 7.6). A person reads them and fills in read.json; briefs refuses to start until they have.
  briefs     Writes split_seed.json first (--split-seed, fixed before labels are joined), then probe/items.jsonl:
             every case and control as a harness item, for `ideasim backtest probe DIR/probe`.
  final      Reads the probe's leakage.jsonl (--leakage), drops what a model named, makes the final draw within kind,
             runs the licence check on the drawn items (--spdx-texts for packages without a licence file), redraws
             if a licence text does not match, and writes set/items.jsonl, set/licences/ and final.json.
             Refuses a set under 75 cases or 75 controls (owner's answer 3) unless --min-per-class says less.
             Then: ideasim backtest freeze DIR/set --seed <split seed> --fractions DEV,VALIDATION,TEST, with the three
             shares the owner approved: a freeze cannot be undone, so no share is filled in here.
  recompute  After 2027-03-14: every label again from the archive alone; writes recompute.json.
--dry-run prints the planned requests of every stage from what the folder already holds, and makes none.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

if __package__ in (None, ""):  # run as a script: import the package from scripts/, not from this folder
    sys.path[0] = str(Path(__file__).resolve().parent.parent)

from crates_backtest import blind as blind_mod  # noqa: E402
from crates_backtest import final, frame  # noqa: E402
from crates_backtest import items as items_mod  # noqa: E402
from crates_backtest import licence as licence_mod  # noqa: E402
from crates_backtest import recompute as recompute_mod  # noqa: E402
from crates_backtest import selection  # noqa: E402
from crates_backtest.client import Client, ClientError, SystemClock  # noqa: E402
from crates_backtest.github import GitHubError, GitHubSearch  # noqa: E402
from crates_backtest.label import ARCHIVE_URL, Labeler, LabelWait, Wait, archive_due, iso  # noqa: E402
from crates_backtest.store import RawStore  # noqa: E402

STAGES = ("select", "labels", "blind", "briefs", "final", "recompute")
EXIT_WAIT = 75   # EX_TEMPFAIL: run the same stage again later
MIN_PER_CLASS = 75  # owner's answer 3: 75 to 90 cases, and as many controls; final_draw caps at 90


class BuildError(RuntimeError):
    pass


def stage_select(out, client, gh, *, expect_rules_sha256, seen=None, **params) -> dict:
    return selection.run(Path(out), client, gh, Labeler(client), seen=seen, expect_rules_sha256=expect_rules_sha256,
                         **params)


def stage_labels(out, client) -> dict:
    out = Path(out)
    lab, done, waits = Labeler(client), [], []
    for r in items_mod.read_jsonl(out / "labels.jsonl"):
        try:
            new = lab.label(r["name"])
        except LabelWait as e:
            waits += e.waits
            continue
        old = r["label"]
        if new["y"] != old["y"] or old["S"] is not None and new["S"] != old["S"]:
            raise BuildError(f"{r['name']}: the label changed since selection (y {old['y']}, S {old['S']} -> "
                             f"y {new['y']}, S {new['S']})")
        part = "S" if new["S"] is None else "raw" if new["raw"] is None else None
        if part:
            w = new[f"{part}_wait"]
            waits.append(Wait(r["name"], part, tuple(w["dates"]), w["until"]))
        done.append({"name": r["name"], "label": new})
    if waits:
        raise LabelWait(sorted(waits, key=lambda w: (w.name, w.part)))
    items_mod.write_text(out / "labels_complete.jsonl", items_mod.jsonl(done))
    return {"complete": len(done)}


def stage_blind(out, client) -> list:
    return blind_mod.write_blind(Path(out), client)


def blind_read_done(out: Path) -> dict:
    """Section 7.6: the blind read is recorded (every real_offer true or false) before labels are joined."""
    path = out / "blind" / "read.json"
    form = json.loads(path.read_text()) if path.exists() else []
    if not form or any(not isinstance(f.get("real_offer"), bool) for f in form):
        raise BuildError(f"record the blind read first: run the blind stage, then fill in every real_offer in {path}")
    return {"read": len(form), "real_offer": sum(f["real_offer"] for f in form)}


def stage_briefs(out, client, split_seed: int) -> dict:
    out = Path(out)
    blind = blind_read_done(out)
    seed_file = out / "split_seed.json"
    if seed_file.exists():
        old = json.loads(seed_file.read_text())["split_seed"]
        if old != split_seed:
            raise BuildError(f"the split seed was written down as {old} before labels were joined; it cannot "
                             f"change to {split_seed}")
    else:
        items_mod.write_text(seed_file, json.dumps({"split_seed": split_seed, "written_at": iso(client.clock.now())})
                             + "\n")
    b = items_mod.Build(out)
    names = sorted({n for k in b.names().values() for n in k["cases"] + k["controls"]})
    rows = sorted((items_mod.make_item(b, client, n) for n in names), key=lambda r: r["id"])
    items_mod.write_text(out / "probe" / "items.jsonl", items_mod.jsonl(rows))
    summary = {"items": len(rows), "probe_items_sha256": items_mod.file_sha256(out / "probe" / "items.jsonl"),
               "blind_read": blind, "blind_read_sha256": items_mod.file_sha256(out / "blind" / "read.json"),
               "scrubbed_sentences": sum(len(json.loads(r["provenance"])["scrub_log"]) for r in rows)}
    items_mod.write_text(out / "briefs.json", json.dumps(summary, indent=1, sort_keys=True) + "\n")
    return summary


def _leakage(out: Path, path: Path) -> list[str]:
    probe = {r["id"]: r for r in items_mod.read_jsonl(out / "probe" / "items.jsonl")}
    rows = items_mod.read_jsonl(path)
    by_id = {}
    for r in rows:
        if r["id"] not in probe:
            raise BuildError(f"{path} names {r['id']}, which is not in the probe set")
        if r["id"] in by_id:
            raise BuildError(f"{path} names {r['id']} twice")
        if r["outcome"] != probe[r["id"]]["outcome"]:
            raise BuildError(f"{path} gives {r['id']} another outcome than the probe set")
        by_id[r["id"]] = r
    missing = sorted(set(probe) - set(by_id))
    if missing:
        raise BuildError(f"{len(missing)} item(s) of the probe set was not probed, e.g. {missing[0]}")
    return sorted(i for i, r in by_id.items() if r["dropped"])


def stage_final(out, client, leakage, spdx_dir=None, min_per_class: int = MIN_PER_CLASS) -> dict:
    out = Path(out)
    set_dir = out / "set"
    if (set_dir / "MANIFEST.sha256").exists():
        raise BuildError(f"{set_dir} is frozen; a frozen set never changes")
    b = items_mod.Build(out)
    split_seed = json.loads((out / "split_seed.json").read_text())["split_seed"]
    probe = {r["id"]: r for r in items_mod.read_jsonl(out / "probe" / "items.jsonl")}
    by_probe = _leakage(out, Path(leakage))
    drop = {i.removeprefix(items_mod.ID_PREFIX) for i in by_probe}
    chosen, checks, by_licence = b.names(), {}, []
    while True:
        draw = final.final_draw({k: [n for n in v["cases"] if n not in drop] for k, v in chosen.items()},
                                {k: [n for n in v["controls"] if n not in drop] for k, v in chosen.items()})
        n_cases = sum(len(v["cases"]) for v in draw.values())
        if n_cases < min_per_class:
            raise BuildError(f"the final draw has {n_cases} cases and as many controls, under {min_per_class} per "
                             f"class (owner's answer 3); dropped by the probe {len(by_probe)}, by the licence check "
                             f"{len(by_licence)}. Extend the selection, or pass --min-per-class if the frame allows")
        bad = []
        for n in sorted({n for v in draw.values() for n in v["cases"] + v["controls"]}):
            if n not in checks:
                v0 = b.cands[n]["first_version"]
                checks[n] = licence_mod.check_licence(client, n, v0["num"], v0["license"],
                                                      v0["published_by"]["login"], work=out / "work",
                                                      spdx_dir=spdx_dir)
            if checks[n]["check"] == "mismatch":
                bad.append(n)
        if not bad:
            break
        drop |= set(bad)
        by_licence += [items_mod.item_id(n) for n in bad]
    names = sorted({n for v in draw.values() for n in v["cases"] + v["controls"]})
    rows = []
    for n in names:
        row = items_mod.make_item(b, client, n, licence=checks[n], secondary_lookups=True)
        seen = probe[row["id"]]
        for k in ("title", "brief", "category", "outcome_definition", "outcome_date", "outcome"):
            if row[k] != seen[k]:
                raise BuildError(f"{row['id']}: {k} differs from the probed item; re-run the briefs stage and probe")
        rows.append(row)
    tmp = out / f".set-{dt.datetime.now().strftime('%H%M%S%f')}"
    for n in names:
        items_mod.write_text(tmp / checks[n]["path"], checks[n]["text"])
    items_mod.write_text(tmp / "items.jsonl", items_mod.jsonl(sorted(rows, key=lambda r: r["id"])))
    if set_dir.exists():
        shutil.rmtree(set_dir)
    tmp.rename(set_dir)
    report = {"split_seed": split_seed, "probe_items_sha256": items_mod.file_sha256(out / "probe" / "items.jsonl"),
              "leakage": str(leakage), "leakage_sha256": items_mod.file_sha256(Path(leakage)),
              "dropped_by_probe": by_probe, "dropped_by_licence": by_licence, "draw": draw, "weights": b.weights,
              "per_class": {"cases": n_cases, "controls": n_cases, "floor": min_per_class},
              "items": len(rows), "items_sha256": items_mod.file_sha256(set_dir / "items.jsonl"),
              "licence_text_source_spdx": sorted(items_mod.item_id(n) for n in names
                                                 if checks[n]["licence_text_source"] == "spdx"),
              "licence_unrecognised": sorted(items_mod.item_id(n) for n in names
                                             if checks[n]["check"] == "unrecognised"),
              "freeze": f"ideasim backtest freeze {set_dir} --seed {split_seed} --fractions DEV,VALIDATION,TEST"}
    items_mod.write_text(out / "final.json", json.dumps(report, indent=1, sort_keys=True) + "\n")
    return report


def stage_recompute(out, client) -> dict:
    try:
        return recompute_mod.recompute(Path(out), client)
    except recompute_mod.RecomputeError as e:
        raise BuildError(str(e)) from e


# ---- dry run


def plan(out, now: dt.datetime) -> dict:
    """Planned requests per stage, from what the folder holds. None where the count is not known yet."""
    out = Path(out)
    store = RawStore(out) if (out / "raw").exists() else None

    def missing(urls) -> int:
        return sum(1 for u in set(urls) if store is None or store.get(u) is None)

    p = {s: {"requests": None, "note": ""} for s in STAGES}
    if (out / "selection.json").exists():
        p["select"] = {"requests": 0, "note": "done; running it again reads the raw store"}
    else:
        stored = len(list(store.keys())) if store else 0
        p["select"] = {"requests": None, "note": (
            "about 1,500 crates.io requests at 1 a second (about 30 minutes) and about 60 GitHub searches (frame "
            f"section 9); at most {frame.CORE_PAGES} + {frame.EXTENSION_PAGES} listing pages; each label is 1 call "
            "plus 1 per version the crate endpoint lumps. Run it by 2026-12-18 UTC and no S in the core window "
            f"needs a day the API and the archive both lack. {stored} answers already stored")}
    if (out / "labels.jsonl").exists():
        dates = sorted({d for r in items_mod.read_jsonl(out / "labels.jsonl") for part in ("S_wait", "raw_wait")
                        for d in ((r["label"].get(part) or {}).get("dates") or [])})
        due = [d for d in dates if archive_due(dt.date.fromisoformat(d)) <= now]
        p["labels"] = {"requests": missing(ARCHIVE_URL.format(date=d) for d in due),
                       "note": f"archive files for counts that waited; {len(dates) - len(due)} not due yet"}
    p["blind"] = {"requests": 0, "note": "READMEs come from the raw store"}
    p["briefs"] = {"requests": 0, "note": "READMEs and publisher listings come from the raw store"}
    if (out / "selection.json").exists():
        sel = json.loads((out / "selection.json").read_text())
        cands = {r["name"]: r for r in items_mod.read_jsonl(out / "candidates.jsonl")}
        names = {n for k in sel["cases"] for n in sel["cases"][k] + sel["controls"].get(k, [])}
        pkgs = [licence_mod.PACKAGE_URL.format(name=n, file=licence_mod.quote(
            f"{n}-{cands[n]['first_version']['num']}.crate", safe="")) for n in names]
        rdeps = [items_mod.RDEP_URL.format(name=n, page=1) for k in sel["cases"] for n in sel["cases"][k]]
        p["final"] = {"requests": missing(pkgs) + missing(rdeps),
                      "note": "at most: one package per case and control and one reverse-dependency page per case; "
                              "the final draw (about 180 items) needs fewer"}
    rows_path = out / "labels_complete.jsonl"
    if rows_path.exists():
        lab = items_mod.read_jsonl(rows_path)
        days = set()
        for r in lab:
            d0 = dt.date.fromisoformat(r["label"]["d0"])
            days |= {d0 + dt.timedelta(days=k) for k in range(60)}
        when = max((archive_due(d) for d in days), default=now)
        p["recompute"] = {"requests": missing(ARCHIVE_URL.format(date=d.isoformat()) for d in days),
                          "note": f"archive files, one per horizon date; can run from {iso(when)}"}
    return p


def print_plan(out, now, stage) -> None:
    print(f"planned requests for {out} (no request made):")
    for s, v in plan(out, now).items():
        n = "unknown" if v["requests"] is None else f"{v['requests']:,}"
        print(f"{'>' if s == stage else ' '} {s:<10} {n:>8}  {v['note']}")


# ---- command line


def main(argv=None, client=None) -> int:
    ap = argparse.ArgumentParser(prog="build.py", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    ap.add_argument("stage", choices=STAGES)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--dry-run", action="store_true", help="print planned requests per stage; make none")
    ap.add_argument("--expect-rules-sha256", help="select: the rules_v2.py sha256 the frame records")
    ap.add_argument("--split-seed", type=int, help="briefs: the split seed, written down before labels are joined")
    ap.add_argument("--leakage", type=Path, help="final: leakage.jsonl from `ideasim backtest probe DIR/probe`")
    ap.add_argument("--spdx-texts", type=Path, help="final: folder of SPDX standard texts, <id>.txt")
    ap.add_argument("--min-per-class", type=int, default=MIN_PER_CLASS,
                    help=f"final: fewest cases (and controls) the set may hold; default {MIN_PER_CLASS}")
    a = ap.parse_args(argv)
    if a.dry_run:
        print_plan(a.out, (client.clock if client else SystemClock).now(), a.stage)
        return 0
    client = client or Client(a.out)
    try:
        if a.stage == "select":
            if not a.expect_rules_sha256:
                raise BuildError("select needs --expect-rules-sha256 (the hash the frame records)")
            res = stage_select(a.out, client, GitHubSearch(a.out), expect_rules_sha256=a.expect_rules_sha256)
            res = {k: res[k] for k in ("pages_processed", "stop_reason", "cases", "controls", "stage_b")}
        elif a.stage == "labels":
            res = stage_labels(a.out, client)
        elif a.stage == "blind":
            res = {"written": [r["name"] for r in stage_blind(a.out, client)]}
        elif a.stage == "briefs":
            if a.split_seed is None:
                raise BuildError("briefs needs --split-seed")
            res = stage_briefs(a.out, client, a.split_seed)
        elif a.stage == "final":
            if a.leakage is None:
                raise BuildError("final needs --leakage (the probe's leakage.jsonl)")
            res = stage_final(a.out, client, a.leakage, a.spdx_texts, a.min_per_class)
        else:
            res = stage_recompute(a.out, client)
    except LabelWait as e:
        print(f"{a.stage}: {len(e.waits)} crate(s) wait for archive files:")
        for w in e.waits:
            print(f"  {w.line()}")
        return EXIT_WAIT
    except (BuildError, items_mod.ItemError, licence_mod.LicenceError, selection.SelectionError, ClientError,
            GitHubError) as e:
        print(f"{a.stage} stopped: {e}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=1, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
