"""Command line: `ideasim run idea.md`, `ideasim report <run dir>`, `ideasim ingest`, `ideasim dream`, `ideasim serve`.

Every command runs inside the egress guard: loopback, the model endpoint and the `claude` binary only.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import egress
from . import gateway as g

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_GROUNDING = ROOT / "fixtures" / "grounding" / "demo_population.csv"


def make_backend(spec: str):
    from . import sim
    if spec == "mock":
        return sim.MockSim()
    if spec.startswith("recorded:"):
        return g.RecordedBackend(Path(spec.split(":", 1)[1]))
    if spec.startswith("record:"):  # real calls, recorded for replay
        return g.RecordedBackend(Path(spec.split(":", 1)[1]), fallback=g.ClaudeCLIBackend())
    if spec == "claude-cli":
        return g.ClaudeCLIBackend()
    raise SystemExit(f"unknown backend {spec!r} (mock, recorded:<file>, record:<file>, claude-cli)")


def _gateway(args) -> g.Gateway:
    return g.Gateway(backend=make_backend(args.backend), budget=g.Budget(usd=args.budget_usd),
                     log_path=Path(args.out) / "cost.jsonl")


def cmd_run(args) -> int:
    from . import run as run_mod
    gw = _gateway(args)
    cfg = run_mod.RunConfig(idea_path=Path(args.idea), grounding_path=Path(args.grounding), out_dir=Path(args.out),
                            seed=args.seed, per_segment=args.per_segment, controls=not args.no_controls,
                            founder_names=args.founder or [], memory_dir=Path(args.memory) if args.memory else None,
                            backend_name=args.backend.split(":", 1)[0])
    try:
        res = run_mod.run(cfg, gw)
    except g.BudgetExceeded as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 3
    print(f"status: {res.report['status']}" + (f" ({'; '.join(res.flags)})" if res.flags else ""))
    print(f"report: {res.out_dir / 'report.md'}")
    return 0 if res.report["status"] != "blocked" else 4


def cmd_report(args) -> int:
    print(Path(args.run_dir, "report.md").read_text(), end="")
    return 0


def cmd_ingest(args) -> int:
    from .ingest import load
    from .memory import MemoryStore
    store = MemoryStore(Path(args.memory))
    n = sum(store.ingest_seed(load(Path(p))) for p in args.files)
    print(f"ingested {n} new chunks into {args.memory}")
    return 0


def cmd_dream(args) -> int:
    from . import dream
    from .memory import MemoryStore
    gw = _gateway(args)
    res = dream.dream(MemoryStore(Path(args.memory)), gw, now=args.now, dry_run=args.dry_run)
    print(res.summary)
    return 0


def cmd_serve(args) -> int:  # pragma: no cover - long-running
    from . import web
    web.serve(Path(args.out), port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ideasim")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--backend", default="claude-cli")
        sp.add_argument("--budget-usd", type=float, default=5.0)
        sp.add_argument("--out", default="runs")

    r = sub.add_parser("run", help="simulate an idea")
    r.add_argument("idea")
    common(r)
    r.add_argument("--grounding", default=str(DEFAULT_GROUNDING))
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--per-segment", type=int, default=8)
    r.add_argument("--no-controls", action="store_true")
    r.add_argument("--founder", action="append", help="name to redact from persona prompts (repeatable)")
    r.add_argument("--memory", default=None, help="memory directory (default: none)")
    r.set_defaults(fn=cmd_run)

    rp = sub.add_parser("report", help="print a run's report")
    rp.add_argument("run_dir")
    rp.set_defaults(fn=cmd_report)

    i = sub.add_parser("ingest", help="ingest seed docs into the local memory store")
    i.add_argument("files", nargs="+")
    i.add_argument("--memory", default="memory")
    i.set_defaults(fn=cmd_ingest)

    d = sub.add_parser("dream", help="run the dream pass over the memory store")
    common(d)
    d.add_argument("--memory", default="memory")
    d.add_argument("--now", required=True, help="ISO time used for expiry (keeps runs reproducible)")
    d.add_argument("--dry-run", action="store_true")
    d.set_defaults(fn=cmd_dream)

    s = sub.add_parser("serve", help="local web UI on 127.0.0.1 with a token")
    s.add_argument("--out", default="runs")
    s.add_argument("--port", type=int, default=8765)
    s.set_defaults(fn=cmd_serve)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    with egress.guard(allow_hosts=set(egress.DEFAULT_MODEL_HOSTS), allow_exec={"claude"}):
        return args.fn(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
