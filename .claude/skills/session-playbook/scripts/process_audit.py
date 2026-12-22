#!/usr/bin/env python3
"""Collect the evidence for a process audit (reference/process-audit.md) so the auditor reasons from numbers.

Usage: process_audit.py [REPO] [--days N] [--gh OWNER/REPO] [--max-job-runs N] [--json] [--out FILE]
Read-only: reads git history and .github/workflows/, and with --gh reads Actions runs through `gh api`
(about 1 call per 100 runs plus 1 per sampled run). Never re-runs, cancels or changes anything.
Exit 0 with a report, 2 on usage error.
Sections: commit loops (the same subject repeated on a timer), churn (hot files, fix/revert/retry share),
CI config smells (push triggers on agent branches, many one-minute jobs, macOS runners, no concurrency or
timeout, schedules), and with --gh the Actions minutes per workflow, event and branch, failures and re-runs.
"""
from __future__ import annotations

import argparse
import calendar
import collections
import json
import math
import os
import re
import statistics
import subprocess
import sys
import time

DEFAULT_BRANCHES = {"main", "master", "trunk", "develop"}
RETRY_WORDS = re.compile(r"\b(fix|fixes|fixup|retry|revert|reverts|again|wip|oops|typo|hotfix)\b", re.I)
LOOP_MIN = 8


def git(repo, *args):
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True)
    return out.stdout if out.returncode == 0 else ""


def commits(repo, days):
    raw = git(repo, "log", "--all", f"--since={days}.days", "--no-merges", "--format=%x1e%H%x1f%ct%x1f%s", "--name-only")
    rows = []
    for chunk in raw.split("\x1e")[1:]:
        head, _, files = chunk.partition("\n")
        parts = head.split("\x1f")
        if len(parts) != 3:
            continue
        rows.append({"sha": parts[0], "t": int(parts[1]), "subject": parts[2],
                     "files": [f for f in files.splitlines() if f.strip()]})
    seen, uniq = set(), []
    for r in rows:
        if r["sha"] not in seen:
            seen.add(r["sha"]); uniq.append(r)
    return uniq


def shape(subject):
    s = re.sub(r"\b[0-9a-f]{7,40}\b", "#", subject.lower())
    s = re.sub(r"\d+", "#", s)
    return re.sub(r"\s+", " ", s).strip()


def loops(rows):
    groups = collections.defaultdict(list)
    for r in rows:
        groups[shape(r["subject"])].append(r["t"])
    out = []
    for k, ts in groups.items():
        if len(ts) < LOOP_MIN:
            continue
        ts.sort()
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        med = statistics.median(gaps) if gaps else 0
        out.append({"subject_shape": k, "commits": len(ts), "median_gap_min": round(med / 60, 1),
                    "first": time.strftime("%Y-%m-%d", time.gmtime(ts[0])),
                    "last": time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts[-1]))})
    return sorted(out, key=lambda x: -x["commits"])


def churn(rows):
    hot = collections.Counter(f for r in rows for f in set(r["files"]))
    retry = [r for r in rows if RETRY_WORDS.search(r["subject"])]
    return {"commits": len(rows),
            "retry_like_commits": len(retry),
            "retry_share": round(len(retry) / len(rows), 2) if rows else 0.0,
            "hot_files": [{"file": f, "commits": n} for f, n in hot.most_common(10)]}


def load_yaml(path):
    try:
        import yaml  # type: ignore
    except ImportError:
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh)
    except Exception as e:  # report, don't crash: an unparseable workflow is itself a finding
        return {"__error__": str(e)}


def workflows(repo):
    wdir = os.path.join(repo, ".github", "workflows")
    if not os.path.isdir(wdir):
        return []
    out = []
    for f in sorted(os.listdir(wdir)):
        if not f.endswith((".yml", ".yaml")):
            continue
        rel = f".github/workflows/{f}"
        d = load_yaml(os.path.join(wdir, f))
        w = {"file": rel, "smells": []}
        if d is None:
            w["smells"].append("PyYAML missing: not parsed")
            out.append(w); continue
        if not isinstance(d, dict) or "__error__" in d:
            w["smells"].append(f"does not parse: {d.get('__error__') if isinstance(d, dict) else 'not a mapping'}")
            out.append(w); continue
        on = d.get("on", d.get(True, {}))
        if isinstance(on, str):
            on = {on: None}
        elif isinstance(on, list):
            on = {k: None for k in on}
        on = on or {}
        w["triggers"] = sorted(on)
        push = on.get("push")
        if "push" in on:
            br = (push or {}).get("branches") if isinstance(push, dict) else None
            if not br:
                w["smells"].append("push on every branch: each agent commit runs CI")
            else:
                extra = [b for b in br if b not in DEFAULT_BRANCHES]
                if extra:
                    w["smells"].append(f"push runs on non-default branches {extra}: agent loops bill every commit")
            if "pull_request" in on and (not br or any(b in DEFAULT_BRANCHES for b in br)):
                w["smells"].append("push and pull_request both run: a PR push can bill twice")
        if "schedule" in on:
            crons = [c.get("cron") for c in (on.get("schedule") or []) if isinstance(c, dict)]
            w["smells"].append(f"schedule {crons}: runs whether or not anything changed")
        jobs = d.get("jobs") or {}
        w["jobs"] = len(jobs)
        if len(jobs) >= 4:
            w["smells"].append(f"{len(jobs)} jobs: each bills at least one minute, fold small ones into steps")
        if "concurrency" not in d and not any(isinstance(j, dict) and "concurrency" in j for j in jobs.values()):
            w["smells"].append("no concurrency group: superseded runs keep billing")
        for name, j in jobs.items():
            if not isinstance(j, dict):
                continue
            ro = str(j.get("runs-on", ""))
            if "macos" in ro.lower():
                w["smells"].append(f"job {name} on macOS: billed at about 10x Linux")
            elif "windows" in ro.lower():
                w["smells"].append(f"job {name} on Windows: billed at about 2x Linux")
            if "timeout-minutes" not in j and "uses" not in j:
                w["smells"].append(f"job {name} has no timeout-minutes (default 360)")
        out.append(w)
    return out


def gh_json(path):
    out = subprocess.run(["gh", "api", "-X", "GET", path], capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError((out.stderr or out.stdout).strip()[:300])
    return json.loads(out.stdout)


def iso(ts):
    return calendar.timegm(time.strptime(ts, "%Y-%m-%dT%H:%M:%SZ"))


def actions(slug, days, max_job_runs):
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    runs, page = [], 1
    while page <= 10:
        d = gh_json(f"repos/{slug}/actions/runs?per_page=100&page={page}&created=>={since}")
        batch = d.get("workflow_runs", [])
        runs.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    by = collections.defaultdict(lambda: {"runs": 0, "failed": 0, "reruns": 0, "no_jobs": 0, "sampled": 0, "billed_min": 0})
    groups = collections.defaultdict(list)
    branches = collections.Counter()
    for r in runs:
        k = (shape(r.get("name") or r.get("path") or "?"), r.get("event"))
        by[k]["runs"] += 1
        by[k]["failed"] += r.get("conclusion") in ("failure", "timed_out", "startup_failure")
        by[k]["reruns"] += (r.get("run_attempt") or 1) > 1
        branches[r.get("head_branch")] += 1
        groups[k].append(r)
    # Sample every workflow and event, small groups whole, big ones spread over the window.
    per = max(3, math.ceil(max_job_runs / max(1, len(groups))))
    for k, rs in groups.items():
        step = max(1, len(rs) // per)
        for r in rs[::step][:per]:
            jobs = gh_json(f"repos/{slug}/actions/runs/{r['id']}/jobs?per_page=100").get("jobs", [])
            by[k]["sampled"] += 1
            if not jobs:
                by[k]["no_jobs"] += 1
            for j in jobs:
                if j.get("started_at") and j.get("completed_at"):
                    secs = iso(j["completed_at"]) - iso(j["started_at"])
                    by[k]["billed_min"] += max(1, math.ceil(secs / 60)) if secs > 0 else 0
    table = []
    for (wf, ev), v in by.items():
        est = round(v["billed_min"] / v["sampled"] * v["runs"]) if v["sampled"] else None
        table.append({"workflow": wf, "event": ev, **v, "est_billed_min": est})
    table.sort(key=lambda x: -(x["est_billed_min"] or 0))
    return {"since": since, "runs": len(runs), "capped": len(runs) >= 1000, "by_workflow": table,
            "top_branches": [{"branch": b, "runs": n} for b, n in branches.most_common(8)]}


def render(rep):
    L = [f"# Process audit evidence: {rep['repo']} (last {rep['days']} days)", ""]
    c = rep["churn"]
    L += ["## Commits", f"- {c['commits']} commits; {c['retry_like_commits']} look like fixes, retries or reverts ({c['retry_share']:.0%}).", ""]
    L += ["## Commit loops (same subject on a timer)"]
    L += [f"- {x['commits']} x `{x['subject_shape']}`, every ~{x['median_gap_min']} min, {x['first']} to {x['last']} UTC" for x in rep["loops"]] or ["- none"]
    L += ["", "## Hot files"] + [f"- {h['commits']} commits: {h['file']}" for h in c["hot_files"]] + [""]
    L += ["## CI config"]
    if not rep["workflows"]:
        L.append("- no .github/workflows")
    for w in rep["workflows"]:
        L.append(f"- {w['file']}: triggers {w.get('triggers', '?')}, {w.get('jobs', '?')} jobs")
        L += [f"  - {s}" for s in w["smells"]]
    L.append("")
    a = rep.get("actions")
    if isinstance(a, dict) and "by_workflow" in a:
        cap = ", the API's 1,000-run cap: older runs not counted" if a.get("capped") else ""
        L += [f"## Actions since {a['since']} ({a['runs']} runs{cap})",
              "Billed minutes are estimated from a spread sample of runs, each job rounded up to a minute.",
              "| workflow | event | runs | failed | re-runs | runs with no jobs | est. billed min |", "|---|---|---|---|---|---|---|"]
        L += [f"| {x['workflow']} | {x['event']} | {x['runs']} | {x['failed']} | {x['reruns']} | {x['no_jobs']}/{x['sampled']} sampled | {x['est_billed_min']} |" for x in a["by_workflow"]]
        L += ["", "Busiest branches: " + ", ".join(f"{b['branch']} ({b['runs']})" for b in a["top_branches"]), ""]
    elif a:
        L += ["## Actions", f"- not read: {a}", ""]
    return "\n".join(L)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("repo", nargs="?", default=".")
    p.add_argument("--days", type=int, default=14)
    p.add_argument("--gh", help="OWNER/REPO to read Actions runs with gh api")
    p.add_argument("--max-job-runs", type=int, default=40, help="about how many runs to read jobs for (at least 3 per workflow)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--out")
    a = p.parse_args(argv)
    if not os.path.isdir(os.path.join(a.repo, ".git")) and not git(a.repo, "rev-parse", "--git-dir"):
        print(f"not a git repo: {a.repo}", file=sys.stderr)
        return 2
    rows = commits(a.repo, a.days)
    rep = {"repo": os.path.basename(os.path.abspath(a.repo)), "days": a.days,
           "loops": loops(rows), "churn": churn(rows), "workflows": workflows(a.repo)}
    if a.gh:
        try:
            rep["actions"] = actions(a.gh, a.days, a.max_job_runs)
        except Exception as e:
            rep["actions"] = f"gh api failed: {e}"
    text = json.dumps(rep, indent=2) if a.json else render(rep)
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"wrote {a.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
