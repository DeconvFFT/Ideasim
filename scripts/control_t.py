"""O22 shipped: what the t interval does, set against the percentile bootstrap it replaced (O21), on the mock and on
the three saved real seeds of the model check's task. No model is called: mock runs, saved answers and recordings.
notes/control_rules.md, "The t interval on the mock and the real seeds", gives the commands in full and the results.

    S=<a directory outside git>; P="env OPENBLAS_NUM_THREADS=1 PYTHONPATH=$PWD/src:$PWD/scripts .venv/bin/python"
    $P scripts/control_t.py collect [--fresh-cache] --out $S/t_honest_2000.jsonl.gz
    $P scripts/control_t.py equiv $S/t_honest_2000.jsonl.gz $S/o22_honest.jsonl.gz [--part A_fresh] \
        --out notes/control_rules_t.json
    $P scripts/control_t.py compare $S/o22_honest.jsonl.gz $S/o22_honest_b56.jsonl.gz $S/o22_biased.jsonl.gz \
        --check notes/control_rules_o22.json --out notes/control_rules_t.json
    $P scripts/control_t.py real <runs>/solo-real-2026-12-16-s0/seed-0 <runs>/solo-real-2026-12-15b/seed-1 \
        <runs>/solo-real-2026-12-16-s2/seed-2 --old notes/control_rules_margins_real.json \
        --out notes/control_rules_t.json
    $P scripts/control_t.py probe <new folder> --recording <file> --seed N --budget-usd B
    $P scripts/control_t.py replay <replay seed folder>=<recording>[=<original seed folder>] ... \
        [--probe "<probe folder>=<recording>=<original seed folder>=<which code ran it>" ...] \
        --out notes/control_rules_t.json
    $P scripts/control_t.py render notes/control_rules_t.json

A. collect: each honest mock job (seeds 2000-2199, the three ideas of the O22 measurement, 15, 45 and 81 personas)
   runs once through control_power.run_report, the path the controls ship on, with this checkout's code. Each run is
   scripts/control_o22.py's collect_one, which keeps the per-persona shifts of every framing and order test. (That
   script's own `collect` command could not run then: a second `_ideas` replaced the one it calls; fixed as C25.) With
   --fresh-cache the scorer's embedding cache is emptied before each run, so a run's scores depend on that run alone.
   equiv sets each run against the record of the same seed, idea and size: identical shifts (or the same signs, and
   how far apart), and the report's verdict and bounds against the t interval control_o22 computes from the recorded
   shifts and from the run's own.
B. compare: the O22 raw runs under the old rule (control_o22.shipped_interval with the run's bootstrap seed; it must
   give the verdict in the run's report, or the command stops) and the shipped t rule (stats.t_interval; it must give
   control_o22.t_interval's verdict, or the command stops).
C. real: every framing and order test of each saved seed, old and new. Old: the report.json of a run made since O21,
   else the record of what scripts/controls_offline.py printed before O22 (the margins-real file). New:
   scripts/controls_offline.py as it is, which calls controls.shift_test. Then O23's rule M1 on the t intervals.
D. replay: how far a strict replay through the real path (model_check.py run --backend recorded:<file>) got. probe:
   the same replay in this process, keeping what the run hands the writer, so a replay that stops at the writer
   still shows its controls; replay --probe sets that against the original run and part C, and two probes of one
   seed against each other.

Each command but collect, probe and render writes its own part of the --out file and keeps the others.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import textwrap
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import control_o22 as o22  # noqa: E402
import control_rules_experiment as cre  # noqa: E402

SEEDS_A = (2000, 200)  # first seed and count of the end-to-end check
PER_SEGMENT = (5, 15, 27)  # 15, 45 and 81 personas
CONTROLS = o22.CONTROLS  # control -> its checks
BIAS = o22.BIAS  # control -> the bias it is built to catch
IDEA_ORDER = o22.IDEA_ORDER
SHORT = o22.SHORT
OTHER_CONTROLS = ("known_bad_reference", "degraded_variant")
SECTION = "## The t interval on the mock and the real seeds (O22 shipped, 2026-12-16)"


# --- A: collect with the shipped code, then set each run against the O22 record ---


def ideas() -> tuple:
    """The three ideas of the O22 measurement, as its collect named them."""
    import control_power as cp
    return (*cp.IDEAS, cre.MID_SCALE)


def empty_scorer_cache() -> int:
    """Empty the embedding cache of every scorer this process has loaded; return how many entries it held. The
    scorer is loaded once per process and keeps every text it has embedded, so which texts of a run share a padded
    batch, and so their last bits, depend on the runs the process made before."""
    from ideasim import ssr
    held = 0
    for s in ssr._LOADED.values():
        cache = getattr(getattr(s, "embedder", None), "_cache", None)
        if cache is not None:
            held += len(cache)
            cache.clear()
    return held


def collect_fresh(job) -> dict:
    """collect_one on an empty scorer cache: the run's scores then depend on the run alone."""
    empty_scorer_cache()
    return o22.collect_one(job)


def collect_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_t.py collect")
    ap.add_argument("--first-seed", type=int, default=SEEDS_A[0])
    ap.add_argument("--seeds", type=int, default=SEEDS_A[1])
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--fresh-cache", action="store_true", help="empty the scorer's cache before each run")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    jobs = o22.jobs_for([("honest", 0.0)], [a.first_seed], a.seeds, list(PER_SEGMENT), ideas())
    fn = collect_fresh if a.fresh_cache else o22.collect_one
    with gzip.open(a.out, "wt") as f, ProcessPoolExecutor(a.procs) as ex:
        for i, r in enumerate(ex.map(fn, jobs, chunksize=8)):
            f.write(json.dumps(r) + "\n")
            if (i + 1) % max(1, len(jobs) // 10) == 0:
                print(f"{i + 1}/{len(jobs)}", flush=True)


def run_key(r: dict) -> tuple:
    return (r["cond"], float(r["strength"]), int(r["seed"]), r["idea"], int(r["n_personas"]))


def t_of(t: dict) -> tuple[float, float]:
    """control_o22's t interval of a recorded test's shifts at its alpha."""
    return o22.t_interval(o22.shifts(t), t["alpha"])


COUNTS = ("tests", "same_test", "shifts_identical", "signs_same", "alpha_equal", "verdict_equal", "bounds_equal",
          "own_verdict_equal", "own_bounds_equal", "controls", "controls_equal", "old_fail", "t_fail", "old_only",
          "t_only")


def compare_run(new: dict, old: dict) -> dict:
    """A run collected with the shipped code (new) against the record of the same job (old). Per test: the same check
    and target; identical shifts, or else the same personas moved the same way (signs_same) and by how much they
    differ (max_diff); the same alpha; the report's verdict equal to the t verdict of the recorded shifts, and its
    bounds equal to that interval's rounded to 4 decimals; the same two against the run's own kept shifts (own_).
    Per control, the report's outcome equal to the t verdicts of its tests on the recorded shifts. Also counts the
    old record's failures against t's on the same tests."""
    c = dict.fromkeys(COUNTS, 0)
    c["max_diff"] = 0.0
    miss, t_pass = [], {}
    where = {"seed": old["seed"], "idea": old["idea"], "n": old["n_personas"]}
    if len(new["tests"]) != len(old["tests"]):
        return {**c, "mismatches": [{**where, "what": f"{len(new['tests'])} tests, recorded {len(old['tests'])}"}]}
    for a, b in zip(new["tests"], old["tests"]):
        lo, hi = t_of(b)
        own_lo, own_hi = t_of(a)
        ok = o22.holds_zero(lo, hi)
        t_pass[(a["check"], a["target"])] = ok
        da, db = o22.shifts(a), o22.shifts(b)
        checks = {"same_test": (a["check"], a["target"]) == (b["check"], b["target"]),
                  "shifts_identical": a["n"] == b["n"] and a["nz"] == b["nz"],
                  "signs_same": a["n"] == b["n"] and bool(np.array_equal(np.sign(da), np.sign(db))),
                  "alpha_equal": a["alpha"] == b["alpha"], "verdict_equal": a["passed"] == ok,
                  "bounds_equal": (a["lo"], a["hi"]) == (round(lo, 4), round(hi, 4)),
                  "own_verdict_equal": a["passed"] == o22.holds_zero(own_lo, own_hi),
                  "own_bounds_equal": (a["lo"], a["hi"]) == (round(own_lo, 4), round(own_hi, 4))}
        c["tests"] += 1
        for k, v in checks.items():
            c[k] += v
            if not v and k not in ("shifts_identical", "bounds_equal"):
                miss.append({**where, "check": a["check"], "target": a["target"], "what": k})
        if a["n"] == b["n"]:
            c["max_diff"] = max(c["max_diff"], float(np.max(np.abs(da - db))))
        c["old_fail"] += not b["passed"]
        c["t_fail"] += not ok
        c["old_only"] += (not b["passed"]) and ok
        c["t_only"] += b["passed"] and not ok
    for control, checks in CONTROLS.items():
        want = all(v for (check, _), v in t_pass.items() if check in checks)
        c["controls"] += 1
        c["controls_equal"] += new["control_passed"][control] == want
        if new["control_passed"][control] != want:
            miss.append({**where, "check": control, "target": "", "what": "control outcome"})
    return {**c, "mismatches": miss}


def _add(cell: dict, res: dict) -> None:
    for k, v in res.items():
        cell[k] = max(cell[k], v) if k == "max_diff" else cell[k] + v


def equivalence(new_rows: list[dict], old_rows: list[dict]) -> dict:
    """compare_run for every new run, summed per idea and persona count and over all (max_diff: the largest).
    Every new run must have a record. Shifts that differ, and so bounds, are counted, not listed; every other
    disagreement is listed."""
    old = {run_key(r): r for r in old_rows}
    cells: dict = {}
    mismatches = []
    for r in new_rows:
        rec = old.get(run_key(r))
        if rec is None:
            raise ValueError(f"no record of {run_key(r)}")
        res = compare_run(r, rec)
        mismatches += res.pop("mismatches")
        cell = cells.setdefault(f"{r['idea']}|{r['n_personas']}", {"runs": 0, **dict.fromkeys(res, 0)})
        cell["runs"] += 1
        _add(cell, res)
    total = dict.fromkeys(next(iter(cells.values())), 0)
    for cell in cells.values():
        _add(total, cell)
    seeds = sorted({r["seed"] for r in new_rows})
    return {"seeds": [seeds[0], seeds[-1]], "runs": len(new_rows), "cells": cells, "total": total,
            "mismatches": mismatches}


def equiv_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_t.py equiv")
    ap.add_argument("new", help="raw runs from `collect`")
    ap.add_argument("recorded", help="the O22 honest raw file that holds the same seeds")
    ap.add_argument("--part", default="A", help="where in --out to write (A, or A_fresh for runs on an empty cache)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    new = o22.load([a.new])
    keys = {run_key(r) for r in new}
    old = [r for r in o22.load([a.recorded]) if run_key(r) in keys]
    res = equivalence(new, old)
    res["raw"] = [Path(a.new).name, Path(a.recorded).name]
    write_part(Path(a.out), a.part, res)
    print("\n".join(render_a(res, a.part)))


# --- B: old rule against t on the O22 raw runs ---


def judge_run(r: dict) -> list[tuple[bool, bool]]:
    """(old passed, t passed) per test: O21's percentile bootstrap with the run's bootstrap seed (control_o22), and
    the shipped t interval (stats.t_interval, as controls.shift_test judges). The old verdict must be the one the
    run's report gave, and the t verdict the one control_o22's t rule gives, or the command stops."""
    from ideasim import stats
    out = []
    for t in r["tests"]:
        d = o22.shifts(t)
        old = o22.holds_zero(*o22.shipped_interval(d, t["alpha"], t["bseed"]))
        if old != t["passed"]:
            raise RuntimeError(f"recomputed old verdict differs from the report: {run_key(r)} {t['check']}")
        iv = stats.t_interval(d, t["alpha"])
        new = o22.holds_zero(iv.lo, iv.hi)
        if new != o22.holds_zero(*o22.t_interval(d, t["alpha"])):
            raise RuntimeError(f"the shipped t verdict differs from control_o22's: {run_key(r)} {t['check']}")
        out.append((old, new))
    return out


def control_fails(r: dict, verdicts: list[tuple[bool, bool]], control: str) -> tuple[bool, bool]:
    """(failed under the old rule, failed under t) for one control of one run."""
    vs = [v for t, v in zip(r["tests"], verdicts) if t["check"] in CONTROLS[control]]
    return (not all(o for o, _ in vs), not all(n for _, n in vs))


def paired(fails: list[tuple[bool, bool]]) -> dict:
    """Runs failed under each rule, runs only one rule fails, and the exact McNemar p of that split."""
    old_only = sum(o and not n for o, n in fails)
    t_only = sum(n and not o for o, n in fails)
    return {"n": len(fails), "old": sum(o for o, _ in fails), "t": sum(n for _, n in fails), "old_only": old_only,
            "t_only": t_only, "p": o22.mcnemar_p(old_only, t_only)}


def compare_rules(rows: list[dict], verdicts: list[list[tuple[bool, bool]]]) -> dict:
    """Per condition, control, idea and persona count, and pooled over ideas: paired counts of runs failed."""
    groups: dict = {}
    for r, v in zip(rows, verdicts):
        cond = f"{r['cond']}|{float(r['strength'])}"
        for c in CONTROLS:
            f = control_fails(r, v, c)
            groups.setdefault(f"{cond}|{c}|{r['idea']}|{r['n_personas']}", []).append(f)
            groups.setdefault(f"{cond}|{c}|all|{r['n_personas']}", []).append(f)
    return {k: paired(v) for k, v in sorted(groups.items())}


def check_against(cells: dict, rec: dict) -> dict:
    """Set the counts against control_rules_o22.json (control_o22 analyse on the same raw runs): per idea, its
    "pooled" (honest) and "alternatives" (biased) counts of the shipped and t rules; over ideas, its "power" counts
    and paired split. Returns how many numbers were compared and which differ."""
    compared, differ = 0, []
    for key, e in cells.items():
        cond, strength, c, idea, n = key.split("|")
        if idea == "all":
            p = rec["power"][f"{cond}|{strength}|{n}"][c]
            got = {"old": p["nominal"]["shipped"]["k"], "t": p["nominal"]["t"]["k"],
                   "t_only": p["paired"]["t-shipped"]["nominal"]["a_only"],
                   "old_only": p["paired"]["t-shipped"]["nominal"]["b_only"]}
        elif cond == "honest":
            p = rec["pooled"][f"{idea}|{n}"][c]
            got = {"old": p["shipped"]["k"], "t": p["t"]["k"]}
        else:
            p = rec["alternatives"][f"{cond}|{strength}|{idea}|{n}"][c]["nominal"]
            got = {"old": p["shipped"]["k"], "t": p["t"]["k"]}
        for k, v in got.items():
            compared += 1
            if e[k] != v:
                differ.append(f"{key} {k}: {e[k]} here, {v} recorded")
    return {"numbers": compared, "differ": differ}


def compare_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_t.py compare")
    ap.add_argument("raw", nargs="+")
    ap.add_argument("--check", help="control_rules_o22.json, to set the counts against")
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    rows = o22.load(a.raw)
    with ProcessPoolExecutor(a.procs) as ex:
        verdicts = list(ex.map(judge_run, rows, chunksize=64))
    cells = compare_rules(rows, verdicts)
    res = {"raw": [Path(p).name for p in a.raw], "runs": len(rows), "tests": sum(len(v) for v in verdicts),
           "seeds": {cond: sorted({r["seed"] // 1000 * 1000 for r in rows if r["cond"] == cond})
                     for cond in sorted({r["cond"] for r in rows})},
           "cells": cells}
    if a.check:
        res["checked_against"] = {"file": Path(a.check).name,
                                  **check_against(cells, json.loads(Path(a.check).read_text()))}
    write_part(Path(a.out), "B", res)
    print("\n".join(render_b(res)))


# --- C: the real seeds ---


def report_tests(rep: dict) -> list[dict]:
    """The framing and order tests of a report.json made since O21, with their level."""
    res = rep["controls"]["results"]
    level = {("framing-" + f, name): info[f]["level"] for name, info in res["framing_flip"]["offers"].items()
             for f in ("own", "competitor")}
    level.update({("order-wording", name): t["level"] for name, t in res["order_wording"]["offers"].items()})
    return [{**t, "level": level[(t["check"], t["target"])]} for t in cre.report_tests(rep)]


def made_since_o21(rep: dict) -> bool:
    """A run made since O21 saved an interval per framing test; one made before saved the SPEC rule's numbers."""
    offers = rep["controls"]["results"]["framing_flip"].get("offers") or {}
    return all(isinstance(info.get("own"), dict) for info in offers.values()) and bool(offers)


def other_problems(folder: Path, rep: dict) -> list[str]:
    """What fails the seed in the model check apart from the framing and order controls: the report's other flags,
    and model_check's problems other than its status line (which lists the flags)."""
    import model_check as mc
    ours = {f"control failed: {c}" for c in CONTROLS}
    flags = [f for f in rep.get("flags", []) if f not in ours]
    return flags + [p for p in mc.check_seed(Path(folder), {})["problems"] if not p.startswith("status ")]


def real_seed(folder: Path, old_record: list[dict]) -> dict:
    """Every framing and order test of a saved seed under the old rule and under t; the target's margin (O23) and
    M1's verdict on the t interval; the controls and whether the seed would pass the model check under each rule."""
    import controls_offline as co
    folder = Path(folder)
    rep = json.loads((co._run_folder(folder) / "report.json").read_text())
    seed = int(rep["seed"])
    if made_since_o21(rep):
        source, old = "report.json", report_tests(rep)
    else:
        rec = next((s for s in old_record if s["seed"] == seed), None)
        if rec is None:
            raise ValueError(f"seed {seed} was made before O21 and the old record does not hold it")
        source, old = "controls_offline.py before O22", rec["tests"]
    old = {(t["check"], t["target"]): t for t in old}
    margins = cre.margins_from_report(rep)
    tests = []
    for t in co.evaluate(co.load_scores(folder), seed):
        o = old[(t["check"], t["target"])]
        m = cre.target_margin(t["target"], margins)
        tests.append({"check": t["check"], "target": t["target"], "n": t["n"], "level": t["level"],
                      "old": {k: o[k] for k in ("shift", "lo", "hi", "passed")},
                      "t": {k: t[k] for k in ("shift", "lo", "hi", "passed")},
                      "width_ratio": round((t["hi"] - t["lo"]) / (o["hi"] - o["lo"]), 3),
                      "margin": round(m, 4), "far_t": cre.far_bound(t["lo"], t["hi"]),
                      "m1_t": cre.margin_verdict(t, m, "far"), "m1_old": cre.margin_verdict(o, m, "far")})
    if len(tests) != len(old):
        raise ValueError(f"seed {seed}: {len(tests)} tests now, {len(old)} in the old record")
    res = rep["controls"]["results"]
    controls = {}
    for c, checks in CONTROLS.items():
        mine = [t for t in tests if t["check"] in checks]
        controls[c] = {"as_run": bool(res[c]["passed"]), "old": all(t["old"]["passed"] for t in mine),
                       "t": all(t["t"]["passed"] for t in mine), "m1_t": cre.outcome([t["m1_t"] for t in mine])}
    controls.update({c: {"as_run": bool(res[c]["passed"])} for c in OTHER_CONTROLS})
    others = other_problems(folder, rep)
    ours = {rule: all(controls[c][rule] for c in CONTROLS) for rule in ("old", "t")}
    ours["m1_t"] = all(controls[c]["m1_t"] != "fail" for c in CONTROLS)
    return {"seed": seed, "folder": str(folder.relative_to(folder.parents[3])), "n_personas": rep["n_personas"],
            "old_source": source, "margins": {k: round(v, 4) for k, v in margins.items()}, "tests": tests,
            "controls": controls, "status_as_run": rep.get("status"), "other_problems": others,
            "controls_pass": ours, "model_check_pass": {k: v and not others for k, v in ours.items()}}


def real_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_t.py real")
    ap.add_argument("seed_folders", type=Path, nargs="+", help="runs/model-check/<label>/seed-<n>")
    ap.add_argument("--old", type=Path, required=True,
                    help="control_rules_margins_real.json: controls_offline.py's tests before O22")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    old = json.loads(a.old.read_text())["seeds"]
    res = {"old_record": a.old.name, "seeds": [real_seed(f, old) for f in a.seed_folders]}
    write_part(Path(a.out), "C", res)
    print("\n".join(render_c(res)))


# --- D: strict replay through the real path ---


MISS = re.compile(r"no recording for role=(\S+) key=([0-9a-f]+)")


SAME_FILES = ("plan.json", "personas.jsonl")


def replay_summary(folder: Path, recording: Path, original: Path | None = None) -> dict:
    """How far a replay written by `model_check.py run --backend recorded:<recording>` got: its exit code, the calls
    per role that the cost log shows (each answered from the recording: a miss raises before the call is logged),
    the rows the recording holds per role, the call it found no recording for, and, if it wrote report.json, its
    tests. Given the original seed folder, also whether the replay's run folder has the original's name and its
    plan and personas are byte-identical to the original's, which recorded writer reply the original report's writer
    request finds, and whether a written report's controls equal the original's."""
    folder, recording = Path(folder), Path(recording)
    rec = json.loads((folder / "model_check.json").read_text())
    log = (folder / "run.log").read_text(errors="replace")
    roles: dict = {}
    for row in [json.loads(x) for x in (folder / "cost.jsonl").read_text().splitlines() if x.strip()] \
            if (folder / "cost.jsonl").is_file() else []:
        e = roles.setdefault(row["role"], {"calls": 0, "replayed": 0})
        e["calls"] += 1
        e["replayed"] += bool(row.get("replayed"))
    rows = [json.loads(line) for line in recording.read_text().splitlines() if line.strip()]
    held: dict = {}
    for row in rows:
        held[row["role"]] = held.get(row["role"], 0) + 1
    m = MISS.search(log)
    runs = sorted(folder.glob("run-*"))
    reports = sorted(folder.glob("run-*/report.json"))
    out = {"seed": rec["seed"], "folder": str(folder.relative_to(folder.parents[3])), "recording": recording.name,
           "exit": rec["exit"], "seconds": rec["seconds"], "calls": dict(sorted(roles.items())),
           "recorded": dict(sorted(held.items())), "missed": {"role": m.group(1), "key": m.group(2)} if m else None,
           "stopped": next((x for x in log.splitlines() if x.startswith("stopped:")), None),
           "report_written": bool(reports), "tests": None, "same_as_original": None, "controls_as_original": None,
           "writer_as_run": None}
    if reports:
        out["tests"] = report_tests(json.loads(reports[0].read_text()))
    if original is not None:
        orig = sorted(Path(original).glob("run-*"))
        same = len(runs) == len(orig) == 1 and runs[0].name == orig[0].name
        same = same and all((runs[0] / f).is_file() and (orig[0] / f).is_file()
                            and (runs[0] / f).read_bytes() == (orig[0] / f).read_bytes() for f in SAME_FILES)
        out["same_as_original"] = bool(same)
        first = sorted(Path(original).glob("run-*/report.json"))
        if first:
            out["writer_as_run"] = writer_as_run(json.loads(first[0].read_text()), rows, rec["seed"])
        if reports and len(orig) == 1:
            mine, theirs = (json.loads((r / "report.json").read_text())["controls"] for r in (runs[0], orig[0]))
            out["controls_as_original"] = mine == theirs
    return out


def writer_as_run(report: dict, recording_rows: list[dict], seed: int) -> str:
    """The key (12 characters) of the recorded writer reply that the writer request built from `report` would replay,
    built as run.py builds it (report.writer_prompt, WRITER_SYSTEM, the recorded model and effort, the run's seed),
    or "" if the recording holds none. A replay asks for the same reply only if its report shows the writer the same
    arms, pairwise results, claims and controls."""
    from ideasim import gateway
    from ideasim import report as report_mod
    for row in recording_rows:
        if row["role"] == "writer":
            req = gateway.Request(role="writer", model=row.get("model", ""), prompt=report_mod.writer_prompt(report),
                                  system=report_mod.WRITER_SYSTEM, effort=row.get("effort"), seed=seed)
            if req.key() == row["key"]:
                return row["key"][:12]
    return ""


def replay_matches(replay: dict, seeds: list[dict]) -> str | None:
    """Which of part C's rules a written report's tests are for the same seed: "t", "old" or "neither" (None if no
    report)."""
    if replay["tests"] is None:
        return None
    seed = next(s for s in seeds if s["seed"] == replay["seed"])
    got = {(t["check"], t["target"]): {k: t[k] for k in ("shift", "lo", "hi", "passed")} for t in replay["tests"]}
    for rule in ("t", "old"):
        if got == {(t["check"], t["target"]): t[rule] for t in seed["tests"]}:
            return rule
    return "neither"


def replay_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_t.py replay")
    ap.add_argument("pairs", nargs="+", help="<replay seed folder>=<recording file>[=<original seed folder>]")
    ap.add_argument("--probe", nargs="*", default=[],
                    help="<probe folder>=<recording file>=<original seed folder>=<which code ran it>, from "
                         "`control_t.py probe`")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    reps = [replay_summary(*map(Path, p.split("="))) for p in a.pairs]
    seeds = (read_parts(Path(a.out)).get("C") or {}).get("seeds", [])
    for r in reps:
        r["matches_c"] = replay_matches(r, seeds) if seeds else None
    probes, raw = [], []
    for p in a.probe:
        folder, rec, orig, code = p.split("=")
        probe = json.loads(gzip.decompress((Path(folder) / PROBE).read_bytes()))
        seed = next(s for s in seeds if s["seed"] == probe["seed"])
        probes.append({"code": code, **probe_summary(probe, Path(orig), _rows(Path(rec)), seed)})
        raw.append((code, probe))
    pairs = [probe_pair(x, y) for i, x in enumerate(raw) for y in raw[i + 1:] if x[1]["seed"] == y[1]["seed"]]
    write_part(Path(a.out), "D", {"replays": reps, "probes": probes, "pairs": pairs})
    print("\n".join(render_d({"replays": reps, "probes": probes, "pairs": pairs})))


# --- D, why a replay stopped: the same replay in this process, keeping what the run asked the writer ---


PROBE = "probe.json.gz"
WRITER_DATA = ("arms", "pairwise", "claims", "controls")


def _rows(recording: Path) -> list[dict]:
    return [json.loads(line) for line in Path(recording).read_text().splitlines() if line.strip()]


def probe_main(argv) -> None:
    """Replay one seed as `model_check.py run` does (the CLI's run of the same idea and grounding, with the seed,
    budget and recorded:<file> backend given), in this process, keeping what the run hands the writer (arms,
    pairwise, claims and controls, before the writer is asked), every scored answer (6 decimals, as answers.jsonl
    keeps them) and each framing and order test's per-persona shifts (control_o22's wrapper). Nothing else changes:
    a call with no recording still raises MissingRecording and stops the run, and no backend but recorded: is used."""
    import contextlib
    import io
    import os

    import model_check as mc
    from ideasim import cli
    from ideasim import report as report_mod
    ap = argparse.ArgumentParser(prog="control_t.py probe")
    ap.add_argument("out", type=Path, help="a new folder")
    ap.add_argument("--recording", type=Path, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--budget-usd", type=float, required=True)
    a = ap.parse_args(argv)
    out, rec = a.out.resolve(), a.recording.resolve()
    out.mkdir(parents=True)  # refuses an existing folder
    o22._install_wrapper()
    o22._KEPT.clear()
    seen: dict = {}
    build = report_mod.build

    def keep(ctx, base, scores, controls):
        rep = build(ctx, base, scores, controls)
        seen["writer_data"] = json.loads(json.dumps({k: rep[k] for k in WRITER_DATA}))
        seen["answers"] = [[r["variant"], r["offer"], r["persona"], r["score"]] for r in ctx.answers
                           if r["score"] is not None]
        return rep

    report_mod.build = keep
    os.chdir(mc.ROOT)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = cli.main(["run", str(mc.IDEA), "--grounding", str(mc.GROUNDING), "--seed", str(a.seed), "--backend",
                         f"recorded:{rec}", "--budget-usd", str(a.budget_usd), "--out", str(out)])
    seen.update(seed=a.seed, exit=code, budget_usd=a.budget_usd, recording=rec.name, stderr=err.getvalue()[-2000:],
                kept=[{"alpha": alpha, "n": int(d.size), "nz": [[int(i), float(d[i])] for i in np.flatnonzero(d)]}
                      for d, alpha, _ in o22._KEPT])
    (out / PROBE).write_bytes(gzip.compress(json.dumps(seen, sort_keys=True).encode()))
    print(json.dumps({k: seen[k] for k in ("seed", "exit", "stderr")}))


def probe_pair(x: tuple[str, dict], y: tuple[str, dict]) -> dict:
    """Two probes of one seed, run by different code: are their scored answers and kept shifts identical, and which
    parts of what they would show the writer differ (arms, pairwise, claims, or a control by name)?"""
    (cx, px), (cy, py) = x, y
    parts = set()
    for p in diff_paths(px.get("writer_data"), py.get("writer_data")):
        head = p.removeprefix(".controls.results.").removeprefix(".").split(".")[0].split("[")[0]
        parts.add(head)
    return {"seed": px["seed"], "codes": [cx, cy], "answers": len(px.get("answers", [])),
            "answers_identical": px.get("answers") == py.get("answers"),
            "tests": len(px.get("kept", [])), "shifts_identical": px.get("kept") == py.get("kept"),
            "differ": sorted(parts)}


def diff_paths(a, b, path: str = "") -> list[str]:
    """The paths at which two JSON values differ (a key only one has, a different leaf or list length)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [p for k in sorted(set(a) | set(b), key=str)
                for p in (diff_paths(a[k], b[k], f"{path}.{k}") if k in a and k in b else [f"{path}.{k}"])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [p for i, (x, y) in enumerate(zip(a, b)) for p in diff_paths(x, y, f"{path}[{i}]")]
    return [] if a == b else [path or "."]


def _writer_key(data: dict, recording_rows: list[dict], seed: int) -> str:
    """The key (12 characters) of the writer request a run makes from `data` (arms, pairwise, claims, controls),
    with the model and effort of the recorded writer reply."""
    from ideasim import gateway
    from ideasim import report as report_mod
    w = next(r for r in recording_rows if r["role"] == "writer")
    return gateway.Request(role="writer", model=w.get("model", ""), prompt=report_mod.writer_prompt(data),
                           system=report_mod.WRITER_SYSTEM, effort=w.get("effort"), seed=seed).key()[:12]


def _saved_answers(folder: Path) -> dict:
    rows = [json.loads(x) for x in next(Path(folder).glob("run-*/answers.jsonl")).read_text().splitlines()
            if x.strip()]
    return {(r["variant"], r["offer"], r["persona"]): r["score"] for r in rows if r.get("score") is not None}


def probe_summary(probe: dict, original: Path, recording_rows: list[dict], c_seed: dict) -> dict:
    """What a probe shows about its replay: where it stopped; whether the writer request built from what it kept is
    the one it had no recording for; its scored answers against the original run's answers.jsonl; what it would have
    shown the writer against the original report.json (the paths that differ) and its framing and order tests
    against part C's t and old tests of the same seed."""
    m = MISS.search(probe["stderr"])
    out = {"seed": probe["seed"], "exit": probe["exit"],
           "missed": {"role": m.group(1), "key": m.group(2)} if m else None}
    data = probe.get("writer_data")
    if data is None:
        return {**out, "writer_data": False}
    mine = {(v, o, p): s for v, o, p, s in probe["answers"]}
    theirs = _saved_answers(original)
    common = sorted(set(mine) & set(theirs))
    rep = json.loads(next(Path(original).glob("run-*/report.json")).read_text())
    orig = {k: rep[k] for k in WRITER_DATA}
    paths = diff_paths(data, orig)
    tests = {(t["check"], t["target"]): {k: t[k] for k in ("shift", "lo", "hi", "passed")}
             for t in report_tests({"controls": data["controls"]})}
    gaps = sorted(abs(mine[k] - theirs[k]) for k in common)
    ct_tests = [(tests[(t["check"], t["target"])], t) for t in c_seed["tests"]]
    return {**out, "writer_data": True, "writer_key": _writer_key(data, recording_rows, probe["seed"]),
            "answers": len(mine), "answers_original": len(theirs), "answers_common": len(common),
            "answers_equal": sum(mine[k] == theirs[k] for k in common),
            "answers_max_diff": gaps[-1] if gaps else 0.0, "answers_median_diff": gaps[len(gaps) // 2] if gaps else 0.0,
            **{f"verdicts_equal_{rule}": sum(mine_t["passed"] == t[rule]["passed"] for mine_t, t in ct_tests)
               for rule in ("t", "old")},
            **{f"bounds_max_diff_{rule}": round(max((abs(mine_t[k] - t[rule][k]) for mine_t, t in ct_tests
                                                     for k in ("lo", "hi")), default=0.0), 4) for rule in ("t", "old")},
            "differ_leaves": len(paths),
            "differ": {k: sorted({re.sub(r"\[\d+\]", "[]", p) for p in paths if p.startswith(f".{k}")})
                       for k in WRITER_DATA},
            "tests_equal_t": sum(tests[(t["check"], t["target"])] == t["t"] for t in c_seed["tests"]),
            "tests_equal_old": sum(tests[(t["check"], t["target"])] == t["old"] for t in c_seed["tests"]),
            "tests": len(c_seed["tests"])}


# --- the results file ---


def read_parts(path: Path) -> dict:
    return json.loads(path.read_text()) if path.is_file() else {}


def write_part(path: Path, part: str, value: dict) -> None:
    """Set one part (A to D) of the results file and keep the others."""
    res = read_parts(path)
    res[part] = value
    path.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")


# --- markdown for notes/control_rules.md ---


def _pct(k: int, n: int) -> str:
    """share % (95% Wilson interval), rounded once from the raw counts."""
    lo, hi = o22.wilson(k, n)
    return f"{100 * k / n:.1f} ({100 * lo:.1f}-{100 * hi:.1f})"


def _idea(idea: str) -> str:
    return SHORT.get(idea, idea)


def _cells_in_order(cells: dict) -> list[tuple[str, int, dict]]:
    out = [(idea, int(n), e) for idea_n, e in cells.items() for idea, n in [idea_n.rsplit("|", 1)]]
    return sorted(out, key=lambda x: (x[1], IDEA_ORDER.index(x[0]) if x[0] in IDEA_ORDER else 9, x[0]))


def _a_rows(res: dict, keys: tuple, fmt=lambda k, v: str(v)) -> list[str]:
    rows = [f"| {n} | {_idea(idea)} | " + " | ".join(fmt(k, e[k]) for k in keys) + " |"
            for idea, n, e in _cells_in_order(res["cells"])]
    return rows + ["| all | all | " + " | ".join(fmt(k, res["total"][k]) for k in keys) + " |"]


def _a_fmt(k: str, v) -> str:
    return f"{v:.2g}" if k == "max_diff" else str(v)


def render_a(res: dict, part: str = "A") -> list[str]:
    first, second = ("A1", "A2") if part == "A" else ("A3", "A4")
    head = (f"{first}. Seeds {res['seeds'][0]}-{res['seeds'][1]}, honest: each framing and order test of a run made "
            "with the shipped code, against")
    what = (["the O22 record: shifts identical, same signs, largest difference; report verdict and bounds equal to "
             "the", "t interval of the recorded shifts; control outcomes."] if part == "A" else
            ["the same run made with the code before O22, each run on an empty scorer cache: shifts identical, same",
             "signs, largest difference; report verdict and bounds equal to the t interval of the old run's shifts;",
             "control outcomes."])
    out = o22._table([head] + what,
                     ["Personas", "Idea", "Runs", "Tests", "Shifts same", "Signs same", "Max diff", "Verdict = t",
                      "Bounds = t", "Controls = t"],
                     _a_rows(res, ("runs", "tests", "shifts_identical", "signs_same", "max_diff", "verdict_equal",
                                   "bounds_equal", "controls_equal"), _a_fmt))
    out += o22._table([f"{second}. The same tests: report verdict and bounds against the t interval of the run's own "
                       "kept shifts;", "failures under the old rule (the "
                       + ("record's" if part == "A" else "old code's") + " report) and under t."],
                      ["Personas", "Idea", "Tests", "Verdict = t, own", "Bounds = t, own", "Old fails", "t fails",
                       "Old only", "t only"],
                      _a_rows(res, ("tests", "own_verdict_equal", "own_bounds_equal", "old_fail", "t_fail",
                                    "old_only", "t_only")))
    return out + [f"Other disagreements: {len(res['mismatches'])}."]


def render_b(res: dict) -> list[str]:
    cells, out = res["cells"], []
    rows = []
    for c in CONTROLS:
        for n in (15, 45, 81):
            for idea in (*IDEA_ORDER, "all"):
                e = cells.get(f"honest|0.0|{c}|{idea}|{n}")
                if e:
                    rows.append(f"| {CONTROLS_SHORT[c]} | {n} | {_idea(idea)} | {e['n']} | {_pct(e['old'], e['n'])} | "
                                f"{_pct(e['t'], e['n'])} | {e['old_only']} : {e['t_only']} | {o22._p(e['p'])} |")
    out += o22._table(["B1. Honest runs failed (false alarms), seeds 2000-2199 to 6000-6199, % (95% Wilson "
                       "interval);", "old only : t only, exact McNemar p."],
                      ["Control", "Personas", "Idea", "Runs", "Old rule", "t", "Old only : t only", "p"], rows)
    rows = []
    for c in CONTROLS:
        for strength in sorted({k.split("|")[1] for k in cells if k.startswith(BIAS[c] + "|")}):
            for n in (15, 45, 81):
                for idea in (*IDEA_ORDER, "all"):
                    e = cells.get(f"{BIAS[c]}|{strength}|{c}|{idea}|{n}")
                    if e:
                        rows.append(f"| {CONTROLS_SHORT[c]} | {BIAS_NAME[c]} {strength} | {n} | {_idea(idea)} | "
                                    f"{e['n']} | {_pct(e['old'], e['n'])} | {_pct(e['t'], e['n'])} | "
                                    f"{e['old_only']} : {e['t_only']} | {o22._p(e['p'])} |")
    out += o22._table(["B2. Biased runs caught, seeds 2000-2199 to 4000-4199, % (95% Wilson interval); old only : t "
                       "only, exact McNemar p."],
                      ["Control", "Bias", "Personas", "Idea", "Runs", "Old rule", "t", "Old only : t only", "p"], rows)
    chk = res.get("checked_against")
    if chk:
        out.append(f"Set against {chk['file']}: {chk['numbers']} numbers, {len(chk['differ'])} differ.")
    return out


CONTROLS_SHORT = {"framing_flip": "framing", "order_wording": "order"}
BIAS_NAME = {"framing_flip": "sycophancy", "order_wording": "order bias"}
WORD = {True: "pass", False: "FAIL", "pass": "pass", "caveat": "caveat", "fail": "FAIL"}


def _iv(t: dict) -> str:
    return f"{t['lo']:+.3f} to {t['hi']:+.3f}"


def _shift(t: dict) -> str:
    """The shift, once if both rules saw the same one (to 4 decimals), else old / t."""
    old, new = t["old"]["shift"], t["t"]["shift"]
    return f"{new:+.3f}" if old == new else f"{old:+.3f} / {new:+.3f}"


def render_c(res: dict) -> list[str]:
    rows = []
    for s in res["seeds"]:
        for t in s["tests"]:
            rows.append(f"| {s['seed']} | {t['check']} | {t['target']} | {_shift(t)} | {_iv(t['old'])} | "
                        f"{WORD[t['old']['passed']]} | {_iv(t['t'])} | {WORD[t['t']['passed']]} | "
                        f"{t['width_ratio']:.2f} |")
    levels = sorted({f"{100 * t['level']:.4g}% for {t['check'].split('-')[0]}" for s in res["seeds"]
                     for t in s["tests"]}, reverse=True)
    out = o22._table(["C1. Real seeds: each framing and order test's shift, its old interval and verdict, its t "
                      "interval and verdict,", f"and the t interval's width over the old one's. Levels: "
                      f"{', '.join(levels)}.", "Old: report.json for seeds 0 and 2, controls_offline.py before O22 "
                      "for seed 1."],
                     ["Seed", "Check", "Target", "Shift", "Old interval", "Old", "t interval", "t", "Width"], rows)
    rows = []
    for s in res["seeds"]:
        c = s["controls"]
        cells = [f"{WORD[c[k]['as_run']]} / {WORD[c[k]['old']]} / {WORD[c[k]['t']]}" for k in CONTROLS]
        cells += [WORD[c[k]["as_run"]] for k in OTHER_CONTROLS]
        rows.append(f"| {s['seed']} | {s['n_personas']} | " + " | ".join(cells) + " | "
                    + ("; ".join(s["other_problems"]) or "none") + " |")
    out += o22._table(["C2. Controls per seed: framing and order as run / old / t (seed 1 ran before O21, under the "
                       "SPEC rules);", "the other two as run (O22 does not change them); what else fails the seed."],
                      ["Seed", "Personas", "framing_flip", "order_wording", "known_bad_reference", "degraded_variant",
                       "Other problems"], rows)
    rows = []
    for s in res["seeds"]:
        for t in s["tests"]:
            if not t["t"]["passed"]:
                rows.append(f"| {s['seed']} | {t['check']} | {t['target']} | {t['t']['shift']:+.3f} | "
                            f"{t['far_t']:+.3f} | {t['margin']:.3f} | {'yes' if t['m1_t'] == 'fail' else 'no'} | "
                            f"{WORD[t['m1_t']]} |")
    out += o22._table(["C3. O23 on top of t: each test that fails under t, the far bound of its t interval, the "
                       "target's margin", "(control_rules_experiment.py), and M1's verdict."],
                      ["Seed", "Check", "Target", "Shift", "Far bound", "Margin", "Reaches margin", "M1 on t"], rows)
    rows = []
    for s in res["seeds"]:
        rows.append(f"| {s['seed']} | " + " | ".join(
            f"{WORD[s['controls_pass'][r]]} / {WORD[s['model_check_pass'][r]]}" for r in ("old", "t", "m1_t")) + " |")
    n, seeds = len(res["seeds"]), res["seeds"]
    rows.append("| seeds passing | " + " | ".join(
        f"{sum(s['controls_pass'][r] for s in seeds)} of {n} / {sum(s['model_check_pass'][r] for s in seeds)} of {n}"
        for r in ("old", "t", "m1_t")) + " |")
    out += o22._table(["C4. Seeds passing: framing and order controls / the whole model check."],
                      ["Seed", "Old rule", "t", "M1 on t"], rows)
    return out


def _of(r: dict, roles: tuple) -> str:
    made = sum(r["calls"].get(k, {}).get("replayed", 0) for k in roles)
    return f"{made} of {sum(r['recorded'].get(k, 0) for k in roles)}"


def render_d(res: dict) -> list[str]:
    word = {None: "-", True: "yes", False: "no"}
    calls, outcome = [], []
    for r in res["replays"]:
        name = Path(r["folder"]).parent.name
        calls.append(f"| {r['seed']} | {name} | {r['exit']} | {_of(r, ('planner',))} | {_of(r, ('worker',))} | "
                     f"{_of(r, ('writer',))} | {_of(r, ('judge', 'judge_b'))} | {word[r['same_as_original']]} |")
        missed = f"{r['missed']['role']} {r['missed']['key']}" if r["missed"] else "none"
        as_run = {None: "-", "": "not held"}.get(r.get("writer_as_run"), r.get("writer_as_run"))
        outcome.append(f"| {r['seed']} | {name} | {missed} | {as_run} | {word[r['report_written']]} | "
                       f"{word[r.get('controls_as_original')]} | {r.get('matches_c') or '-'} |")
    out = o22._table(["D1. Strict replays (model_check.py run --backend recorded:<file>): calls answered from the",
                      "recording, of the rows it holds; run folder, plan and personas the same as the original run's."],
                     ["Seed", "Replay", "Exit", "Planner", "Workers", "Writer", "Judges", "Same start"], calls)
    out += o22._table(["D2. The call the replay had no recording for; the recorded writer reply that the original",
                       "report's writer request finds; report.json written; its controls the same as the original",
                       "report's; which rule of C its tests are."],
                      ["Seed", "Replay", "Missed", "Writer of the original", "report.json", "= original", "C rule"],
                      outcome)
    rows, paths = [], []
    for p in res.get("probes", []):
        missed = f"{p['missed']['role']} {p['missed']['key']}" if p["missed"] else "none"
        if not p["writer_data"]:
            rows.append(f"| {p['seed']} | {p['code']} | {p['exit']} | {missed} | - | - | - | - | - | - |")
            continue
        same_key = word[bool(p["missed"]) and p["writer_key"] == p["missed"]["key"]]
        rows.append(f"| {p['seed']} | {p['code']} | {p['exit']} | {missed} | {same_key} | "
                    f"{p['answers_equal']} of {p['answers_common']} | "
                    f"{p['answers_median_diff']:.2g} / {p['answers_max_diff']:.2g} | "
                    + ", ".join(str(len(p["differ"][k])) for k in WRITER_DATA) + " | "
                    f"{p['verdicts_equal_t']} / {p['verdicts_equal_old']} | "
                    f"{p['bounds_max_diff_t']:.4f} / {p['bounds_max_diff_old']:.4f} |")
        for k in WRITER_DATA:
            if p["differ"][k]:
                text = f"- seed {p['seed']}, {p['code']}, {k}: " + ", ".join(
                    x.removeprefix(f".{k}").removeprefix(".results.") for x in p["differ"][k])
                paths += textwrap.wrap(text, 120, subsequent_indent="  ", break_long_words=False,
                                       break_on_hyphens=False)
    if rows:
        tests = " or ".join(str(n) for n in sorted({p["tests"] for p in res["probes"] if p["writer_data"]}))
        out += o22._table(["D3. The same replays in one process (`control_t.py probe`), keeping what the run hands "
                           "the writer: exit; the call it", "had no recording for; whether the writer request built "
                           "from what it kept has that key; its scored answers equal to",
                           "the original run's answers.jsonl (6 decimals) and their difference, median / largest; "
                           "how many fields of arms,",
                           "pairwise, claims and controls differ from the original report.json; how many of its "
                           f"{tests} framing and order", "verdicts equal C's t / old; and the largest difference of a "
                           "bound from C's t / old."],
                          ["Seed", "Code", "Exit", "Stopped at", "Same key", "Answers equal", "Difference",
                           "Fields", "Verdicts t / old", "Bounds t / old"], rows)
        out += ["Fields that differ from the original report.json, by path:", ""] + paths + [""]
    for q in res.get("pairs", []):
        same = {True: "identical", False: "not identical"}
        out += [f"Seed {q['seed']}, {q['codes'][0]} against {q['codes'][1]}: scored answers "
                f"{same[q['answers_identical']]} ({q['answers']}), framing and order shifts "
                f"{same[q['shifts_identical']]} ({q['tests']} tests);",
                "what the writer would be shown differs in: " + (", ".join(q["differ"]) or "nothing") + ".", ""]
    return out


def render(res: dict) -> list[str]:
    out = []
    for part, fn in (("A", render_a), ("A_fresh", lambda r: render_a(r, "A_fresh")), ("B", render_b),
                     ("C", render_c), ("D", render_d)):
        if part in res:
            out += fn(res[part]) + [""]
    return out


def render_main(argv) -> None:
    ap = argparse.ArgumentParser(prog="control_t.py render")
    ap.add_argument("results")
    a = ap.parse_args(argv)
    print("\n".join(render(json.loads(Path(a.results).read_text()))))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    commands = {"collect": collect_main, "equiv": equiv_main, "compare": compare_main, "real": real_main,
                "replay": replay_main, "probe": probe_main, "render": render_main}
    if argv[:1] and argv[0] in commands:
        return commands[argv[0]](argv[1:])
    raise SystemExit("usage: control_t.py " + "|".join(commands) + " ...")


if __name__ == "__main__":
    sys.exit(main())
