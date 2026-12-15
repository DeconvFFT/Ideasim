#!/usr/bin/env python3
"""Deterministic hill-climbing harness: baseline, health check, one change per round, keep or revert.

Config (JSON, default hillclimb/config.json):
{
  "metric": "accuracy",            # name, for the log
  "direction": "max",              # "max" or "min"
  "command": "python3 eval.py",    # frozen; prints JSON {"train": x, "test": y} on its last line
  "gate": "pytest -q",             # optional; must exit 0 for a keep
  "noise_floor": 0.01,             # smallest change that counts; null -> health sets it to measured noise
  "max_rounds": 20,
  "round_runs": 1,                 # runs averaged per round; set to the health --runs for noisy evals
  "patience": 2,                   # rounds in a row without a keep before stopping
  "target": null                   # optional: stop once train and test both reach it
}

Commands:
  health  [--runs N]                 run the command N times (default 3); report spread; store baseline
  round   --hypothesis TEXT [--apply] run once, compare to best, decide KEEP/REVERT; --apply reverts the
                                     working-tree changes to tracked files on REVERT (git restore, the
                                     hillclimb dir excluded). Start each round from a clean tree: commit KEEPs.
The command and gate come from your own config and run through the shell on purpose.
  status                             best scores, rounds, streak, stop decision
Log: hillclimb/log.jsonl (append-only), state: hillclimb/state.json.
"""
import argparse, json, os, statistics, subprocess, sys, time

def load(path, default=None):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    if default is None:
        sys.exit(f"missing {path}")
    return default

def save(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)

def run_metric(cmd):
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"metric command failed rc={p.returncode}: {p.stderr[-500:]}")
    lines = [l for l in p.stdout.strip().splitlines() if l.strip()]
    if not lines:
        raise RuntimeError("metric command printed nothing")
    data = json.loads(lines[-1])
    return float(data["train"]), float(data["test"])

def better(new, old, direction, floor):
    return (new - old > floor) if direction == "max" else (old - new > floor)

def append_log(d, entry):
    entry["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(os.path.join(d, "log.jsonl"), "a") as f:
        f.write(json.dumps(entry) + "\n")

def should_stop(cfg, st):
    if st["rounds"] >= cfg.get("max_rounds", 20):
        return "iteration cap reached"
    if st["streak"] >= cfg.get("patience", 2):
        return f"{st['streak']} rounds without a kept change: change hypothesis category or stop"
    t = cfg.get("target")
    if t is not None and st.get("best"):
        tr, te = st["best"]
        ok = (tr >= t and te >= t) if cfg["direction"] == "max" else (tr <= t and te <= t)
        if ok:
            return "target reached"
    return None

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="hillclimb")
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("health"); h.add_argument("--runs", type=int, default=3)
    r = sub.add_parser("round"); r.add_argument("--hypothesis", required=True); r.add_argument("--apply", action="store_true")
    sub.add_parser("status")
    a = ap.parse_args(argv)

    cfg = load(os.path.join(a.dir, "config.json"))
    if cfg.get("direction") not in ("max", "min"):
        sys.exit("config.direction must be 'max' or 'min'")
    sp = os.path.join(a.dir, "state.json")
    st = load(sp, {"best": None, "rounds": 0, "streak": 0, "noise": None})

    if a.cmd == "health":
        runs = [run_metric(cfg["command"]) for _ in range(a.runs)]
        trs, tes = [x[0] for x in runs], [x[1] for x in runs]
        noise = max(max(trs) - min(trs), max(tes) - min(tes))
        base = (statistics.mean(trs), statistics.mean(tes))
        st.update(best=list(base), noise=noise, rounds=0, streak=0)
        auto = cfg.get("noise_floor") is None
        if auto:
            cfg["noise_floor"] = noise
            save(os.path.join(a.dir, "config.json"), cfg)
        save(sp, st)
        append_log(a.dir, {"kind": "baseline", "runs": runs, "baseline": base, "noise": noise})
        if auto:
            warn = " (floor set to the measured noise)" + (" NOTE: noise 0, eval looks deterministic; any gain counts" if noise == 0 else "")
        else:
            warn = " WARNING: measured noise >= your noise_floor; gains that small can't be trusted" if noise >= cfg["noise_floor"] else ""
        print(f"BASELINE train={base[0]:.4f} test={base[1]:.4f} noise={noise:.4f} floor={cfg['noise_floor']}{warn}")
        return 0

    if a.cmd == "status":
        print(json.dumps({**st, "stop": should_stop(cfg, st)}, indent=2))
        return 0

    # round
    if st["best"] is None:
        sys.exit("run 'health' first to record a baseline")
    stop = should_stop(cfg, st)
    if stop:
        print(f"STOP: {stop}")
        return 3
    floor = float(cfg.get("noise_floor") or 0)
    gate_ok, gate_msg = True, "no gate"
    if cfg.get("gate"):
        g = subprocess.run(cfg["gate"], shell=True, capture_output=True, text=True)
        gate_ok, gate_msg = g.returncode == 0, f"gate rc={g.returncode}"
    try:
        n = max(1, int(cfg.get("round_runs", 1)))
        rs = [run_metric(cfg["command"]) for _ in range(n)]
        tr, te = statistics.mean(x[0] for x in rs), statistics.mean(x[1] for x in rs)
    except Exception as e:
        tr = te = None
        gate_ok, gate_msg = False, f"metric error: {e}"
    btr, bte = st["best"]
    if not gate_ok:
        decision, why = "REVERT", gate_msg
    elif better(tr, btr, cfg["direction"], floor) and better(te, bte, cfg["direction"], floor):
        decision, why = "KEEP", "train and test both improved past the noise floor"
    elif better(tr, btr, cfg["direction"], floor):
        decision, why = "REVERT", "train improved but test did not: likely overfit"
    else:
        decision, why = "REVERT", "no improvement past the noise floor"
    st["rounds"] += 1
    reverted, leftover = False, []
    if decision == "KEEP":
        st["best"], st["streak"] = [tr, te], 0
    else:
        st["streak"] += 1
        if a.apply:
            # Reverts tracked files only, never the hillclimb log/state. Start each round from a clean tree.
            g = subprocess.run(["git", "restore", "--staged", "--worktree", "--", ".", f":!{a.dir}"],
                               capture_output=True, text=True)
            reverted = g.returncode == 0
            if not reverted:
                print(f"REVERT FAILED: git restore rc={g.returncode}: {g.stderr.strip()[-300:]}")
            u = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "--", ".", f":!{a.dir}"],
                               capture_output=True, text=True)
            leftover = [l for l in u.stdout.splitlines() if l.strip()]
            if leftover:
                print("Untracked files this round added were NOT deleted (check and remove by hand): " + ", ".join(leftover[:20]))
    save(sp, st)
    append_log(a.dir, {"kind": "round", "n": st["rounds"], "hypothesis": a.hypothesis,
                       "train": tr, "test": te, "best_before": [btr, bte],
                       "decision": decision, "why": why, "reverted": reverted, "untracked_left": leftover})
    print(f"{decision}: {why} (train={tr} test={te}; best was {btr:.4f}/{bte:.4f})")
    nxt = should_stop(cfg, st)
    if nxt:
        print(f"STOP NEXT: {nxt}")
    return 0 if decision == "KEEP" else 1

if __name__ == "__main__":
    sys.exit(main())
