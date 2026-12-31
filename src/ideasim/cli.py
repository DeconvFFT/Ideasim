"""Command line for Idea Sim.

  ideasim run idea.md [--local MODEL@URL]      simulate an idea; --local keeps persona workers on this machine
  ideasim report <run dir>                     print a run's report
  ideasim ingest <files>                       add seed docs to the local memory store
  ideasim dream --now ISO [--force]            consolidate memory; gated changes wait for the owner
  ideasim proposals | approve <id> | reject <id>
                                               the owner's review of dream proposals; no model is called
  ideasim backtest freeze|split|probe|evaluate|gate|selfcheck
                                               the M4 backtest harness
  ideasim serve                                read-only web UI on 127.0.0.1

Every command runs inside the egress guard, which holds this Python process to loopback and the model endpoint and lets
it start only the `claude` program. The guard cannot see what that program sends: an OS firewall or the environment's
network allowlist is what limits it (egress.py). Every model call goes through the gateway with its pinned models. A
command whose backend would use the owner's Claude subscription (claude-cli, the default, and record:<file>) refuses to
start without --spend-ok.

Exit codes: 0 done. 1 done, and the answer is no: an approval found its proposal stale, a gate is closed, or a
self-check found problems. 2 a usage error, a run that would spend without --spend-ok, a refused review decision, or the
UI could not start. 3 a budget stop, or a stop after repeated failed calls. 4 the report is blocked. 5 refused by the
backtest harness, or stopped by a model or model-server error. 6 an unexpected error (a bug or an unforeseen failure;
the traceback is printed): never read it as a closed gate.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import sys
import traceback
from dataclasses import replace
from pathlib import Path

from . import egress
from . import gateway as g

ROOT = Path(__file__).resolve().parent.parent.parent
EXIT_UNEXPECTED = 6  # an uncaught exception would exit 1, which reads as "the gate is closed"
DEFAULT_GROUNDING = ROOT / "fixtures" / "grounding" / "demo_population.csv"


class SpendRefused(RuntimeError):
    """A backend that would use the owner's subscription was asked for without --spend-ok."""


def spends(spec: str) -> bool:
    """Whether a --backend calls the real model on the owner's subscription. record:<file> does, though its name
    reads like a replay: it saves the replies of real calls. recorded:<file> only replays them."""
    return spec == "claude-cli" or spec.startswith("record:")


def check_spend(spec: str, spend_ok: bool) -> None:
    if spends(spec) and not spend_ok:
        what = f"--backend {spec} calls the real model" + (" and saves its replies" if spec != "claude-cli" else "")
        raise SpendRefused(f"nothing was asked and nothing was spent. {what}, so this run would use your Claude "
                           "subscription. Add --spend-ok to allow that, or use --backend mock for a free rehearsal "
                           "(--backend recorded:<file> replays saved replies, also free)")


def make_backend(spec: str, spend_ok: bool = False):
    """The backend a command or script asked for. Every route to the real model starts here, so the spend check does
    too: a script that forgets to ask for permission is refused, not billed."""
    from . import sim
    check_spend(spec, spend_ok)
    if spec == "mock":
        return sim.MockSim()
    if spec.startswith("recorded:"):
        return g.RecordedBackend(Path(spec.split(":", 1)[1]))
    if spec.startswith("record:"):  # real calls, recorded for replay
        return g.RecordedBackend(Path(spec.split(":", 1)[1]), fallback=g.ClaudeCLIBackend())
    if spec == "claude-cli":
        return g.ClaudeCLIBackend()
    raise SystemExit(f"unknown backend {spec!r} (mock, recorded:<file>, record:<file>, claude-cli)")


@contextlib.contextmanager
def recording_held(spec: str, spend_ok: bool = False):
    """Holds the file of --backend record:<file> for as long as a command or script runs, so that no second run adds to
    it meanwhile. Taken before anything else, so a run that has to wait has made no folder and asked nothing. However
    the command ends, it then says what the file's replies have cost over every command that added to it: a cap counts
    one command. Any other backend adds to no file."""
    if spec.startswith("record:"):
        check_spend(spec, spend_ok)
        recording = g.RecordedBackend(Path(spec.split(":", 1)[1]))
        with recording.hold():
            try:
                yield
            finally:
                with contextlib.suppress(g.RecordingError), recording.hold():  # it reads what was added meanwhile
                    say_paid(recording)
    else:
        yield


def say_paid(recording: g.RecordedBackend) -> None:
    n, usd, unknown = recording.paid()
    if n:
        print(f"the recording {recording.path} holds {n} paid repl{'y' if n == 1 else 'ies'}, ${float(usd):.4f} in "
              "all, at the list prices a cap counts with"
              + (f"; {unknown} of them have no known price and are not in that sum" if unknown else ""),
              file=sys.stderr)


def backend_label(spec: str, local: bool) -> str:
    """The backend a report names. Recording (record:) and replaying (recorded:) name the same source, the Claude
    CLI through a recording: the judges read this label, so if it differed a replay would ask them something new.
    Which calls were replayed is in the cost log (`replayed`)."""
    name = spec.split(":", 1)[0]
    name = "claude-cli+recording" if name in ("record", "recorded") else name
    return name + ("+local" if local else "")


def _gateway(args) -> g.Gateway:
    backend = make_backend(args.backend, args.spend_ok)
    budget, log = g.Budget(usd=args.budget_usd), Path(args.out) / "cost.jsonl"
    efforts = dict(args.effort or []) or None
    if getattr(args, "local", None):  # persona workers on this machine; planner, writer and judge stay on backend
        key = g.read_env_file(ROOT / ".env").get("IDEASIM_LOCAL_API_KEY")
        gw = g.RoutedGateway(backend=backend, budget=budget, log_path=log, efforts=efforts, private_roles={"worker"},
                             routes={"worker": [g.parse_local(s, api_key=key) for s in args.local]})
        gw.preflight()  # a down server or an unserved model stops here, before any paid call
        return gw
    return g.Gateway(backend=backend, budget=budget, log_path=log, efforts=efforts)


def cmd_run(args) -> int:
    from . import run as run_mod
    if args.local and args.memory:
        print("refused: --local keeps persona text on this machine, but --memory writes the persona answers to the "
              "memory store, and later cloud calls quote from it (the dream pass sends answer text to its models). "
              "Run --local without --memory.", file=sys.stderr)
        return 2
    try:
        gw = _gateway(args)
    except g.GatewayError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 5
    cfg = run_mod.RunConfig(idea_path=Path(args.idea), grounding_path=Path(args.grounding), out_dir=Path(args.out),
                            seed=args.seed, per_segment=args.per_segment, controls=not args.no_controls,
                            founder_names=args.founder or [], memory_dir=Path(args.memory) if args.memory else None,
                            backend_name=backend_label(args.backend, bool(args.local)))
    try:
        res = run_mod.run(cfg, gw)
    except g.BudgetExceeded as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 3
    except g.GatewayError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 5
    print(f"status: {res.report['status']}" + (f" ({'; '.join(res.flags)})" if res.flags else ""))
    print(f"report: {res.out_dir / 'report.md'}")
    return 0 if res.report["status"] != "blocked" else 4


def cmd_report(args) -> int:
    print(g.printable(Path(args.run_dir, "report.md").read_text()), end="")  # a file from an older version too
    return 0


def cmd_ingest(args) -> int:
    from .ingest import load
    from .memory import MemoryStore
    store = MemoryStore(Path(args.memory))
    n = sum(store.ingest_seed(load(Path(p))) for p in args.files)
    print(f"ingested {n} new chunks into {args.memory}")
    return 0


# --- dream pass and the owner's review (M5) --------------------------------------------------------------------------

def cmd_dream(args) -> int:
    from . import dream
    from .memory import MemoryStore
    gw = _gateway(args)
    res = dream.dream(MemoryStore(Path(args.memory)), gw, now=args.now, dry_run=args.dry_run, force=args.force)
    print(res.summary)
    return 0


def cmd_proposals(args) -> int:
    from . import dream
    from .memory import MemoryStore
    rows = dream.proposals(MemoryStore(Path(args.memory)), None if args.status == "all" else args.status)
    for p in rows:
        print(dream.describe(p))
    print(f"{len(rows)} {args.status} proposals")
    return 0


def cmd_approve(args) -> int:
    from . import dream
    from .memory import MemoryStore
    try:
        out = dream.approve(MemoryStore(Path(args.memory)), args.id, now=args.now)
    except dream.ProposalError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"{args.id}: {out}")
    return 0 if out == "applied" else 1


def cmd_reject(args) -> int:
    from . import dream
    from .memory import MemoryStore
    try:
        dream.reject(MemoryStore(Path(args.memory)), args.id, reason=args.reason)
    except dream.ProposalError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    print(f"{args.id}: rejected")
    return 0


# --- backtest (M4) ---------------------------------------------------------------------------------------------------

def _backtest(step):
    """A backtest step with the harness's refusals and stops as one-line messages and exit codes, not tracebacks."""
    def run(args) -> int:
        from . import backtest as bt
        try:
            return step(args, bt)
        except g.BudgetExceeded as e:
            print(f"stopped: {e}", file=sys.stderr)
            return 3
        except bt.BacktestError as e:  # SchemaError, FrozenSetError, SealedTestUsed and LedgerError included
            print(f"refused: {e}", file=sys.stderr)
            return 5
        except g.GatewayError as e:
            print(f"stopped: {e}", file=sys.stderr)
            return 5
        except OSError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    return run


def _claim_dir(base: Path) -> Path:
    """Create and return base, or base-2, base-3, ...: the first name that is free. mkdir without exist_ok is atomic,
    so of two commands that want the same name at the same moment one creates it and the other moves on to the next
    suffix. An earlier result, or a concurrent command's, is never written over."""
    base.parent.mkdir(parents=True, exist_ok=True)
    k = 1
    while True:
        out = base if k == 1 else base.with_name(f"{base.name}-{k}")
        try:
            out.mkdir()
            return out
        except FileExistsError:
            k += 1


@contextlib.contextmanager
def _claimed_dir(base: Path):
    """_claim_dir, and the folder is removed again if the step fails before writing anything into it (a refusal
    before any model call leaves no output folder behind)."""
    out = _claim_dir(base)
    try:
        yield out
    except BaseException:
        with contextlib.suppress(OSError):
            out.rmdir()  # only succeeds while the folder is empty
        raise


def _print_split(fs) -> None:
    for name in ("dev", "validation", "test"):
        ids = fs.split[name]
        pos = sum(fs.by_id[i].outcome for i in ids)
        print(f"  {name}: {len(ids)} items ({pos} with the outcome, {len(ids) - pos} without)")


def _bt_freeze(args, bt) -> int:
    d, fractions = Path(args.set_dir), args.fractions
    if fractions is None:
        fractions = bt.DEFAULT_FRACTIONS
        # A frozen set's own refusal says more than this one would, so it is left to bt.freeze.
        if not (d / bt.MANIFEST_NAME).exists() and not all(i.synthetic for i in bt.load_items(d / bt.ITEMS_NAME)):
            raise bt.BacktestError(
                f"nothing was frozen. {d.name} holds real ventures, and a freeze cannot be undone, so its split has to "
                "be spelled out: add --fractions DEV,VALIDATION,TEST, three shares that add up to 1 "
                "(0.5,0.25,0.25 has the right form). The third is the sealed test, which is scored only once")
    fingerprint = bt.freeze(d, seed=args.seed, fractions=fractions)
    fs = bt.load_frozen(d)
    print(f"frozen {fs.name}: {len(fs.items)} {'synthetic' if fs.synthetic else 'real'} items, fingerprint "
          f"{fingerprint[:16]}, split seed {args.seed}")
    _print_split(fs)
    print(f"keep {d / bt.LEDGER_NAME} with every copy of the set: it records each scoring of the sealed test, and "
          "the set refuses to run without it")
    return 0


def _bt_split(args, bt) -> int:
    d = Path(args.set_dir)
    fs = bt.load_frozen(d)  # refuses a changed set, a recomputed split that differs, a missing or edited ledger
    print(f"{fs.name}: frozen and unchanged; {len(fs.items)} {'synthetic' if fs.synthetic else 'real'} items, "
          f"fingerprint {fs.fingerprint[:16]}, split seed {fs.split['seed']}")
    _print_split(fs)
    counted = bt.Ledger(d / bt.LEDGER_NAME).status(fs.split["test"])["scorings"]
    print("sealed test: not scored yet" if not counted else
          f"sealed test: scored {len(counted)} time{'s' if len(counted) > 1 else ''}, last on {counted[-1]['time']}"
          + (" (forced)" if counted[-1]["forced"] else ""))
    return 0


def _bt_probe(args, bt) -> int:
    d, backend = Path(args.set_dir), make_backend(args.backend, args.spend_ok)
    if (d / bt.MANIFEST_NAME).exists():
        fs = bt.load_frozen(d)
        items = [fs.by_id[i] for s in ("dev", "validation") for i in fs.split[s]]
        scope = ("the dev and validation splits; the sealed test is probed only inside `backtest evaluate --split "
                 "test`, where its labels are read once")
    else:
        items = bt.load_items(d / bt.ITEMS_NAME)
        scope = "every candidate (the set is not frozen yet)"
    with _claimed_dir(Path(args.out) / "backtest" / f"{d.name}-probe") as out:
        rows = bt.leakage_probe(items, backend, log_dir=out, budget_usd=args.budget_usd)
        (out / "leakage.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    dropped = [r for r in rows if r["dropped"]]
    print(f"probed {len(rows)} items, {scope}, with {', '.join(bt.default_probe_models())}")
    print(f"{len(dropped)} named correctly by a model; evaluate would drop them:" if dropped else
          "no model named an outcome correctly")
    for r in dropped:
        print(f"  {r['id']}: {r['reason']}")
    problems = bt.probe_problems(rows)  # a model saw an item that looks broken (harness audit F7)
    if problems:
        print(f"probe models reported {len(problems)} problem{'s' if len(problems) > 1 else ''} with the items:")
        for line in problems:
            print(f"  {line}")
    print(f"details: {out / 'leakage.jsonl'}")
    return 0


def _bt_evaluate(args, bt) -> int:
    d, backend = Path(args.set_dir), make_backend(args.backend, args.spend_ok)
    cfg = bt.BacktestConfig(set_dir=d, out_dir=Path(args.out), split=args.split, grounding_path=Path(args.grounding),
                            backend_name=backend_label(args.backend, False), paid=spends(args.backend), seed=args.seed,
                            per_segment=args.per_segment, controls=not args.no_controls,
                            budget_usd_run=args.budget_usd, budget_usd_total=args.budget_usd_total,
                            force_reason=args.force_reason, scorer=args.scorer, predictors=args.predictors,
                            selfcheck_worlds=args.selfcheck_worlds, selfcheck_fpr_worlds=args.selfcheck_fpr_worlds,
                            efforts=dict(args.effort or []) or None, reask_unusable=args.reask_unusable)
    bt.preflight(cfg, backend)
    with _claimed_dir(Path(args.out) / "backtest" / f"{d.name}-{args.split}") as out:
        m = bt.evaluate(replace(cfg, out_dir=out), backend)
    print(m["gate"]["words"])
    print(f"metrics: {out / 'metrics.md'}")
    return 0


def _bt_gate(args, bt) -> int:
    path = Path(args.metrics)
    path = path / "metrics.json" if path.is_dir() else path
    raw = path.read_bytes()
    try:
        m = json.loads(raw)
        failures = {k: m["predictors"].get(k, {}).get("failures", 0) for k in ("hybrid",) + bt.GATE_BASELINES}
        again = bt.gate(m["split"], m["set"]["synthetic"], bool(m["sealed"] and m["sealed"]["forced"]),
                        m["comparisons"], failures, m["selfcheck"])
        recorded = m["gate"]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        raise bt.BacktestError(f"{path} is not a metrics.json written by `backtest evaluate` ({e!r})") from None
    if again != recorded:
        raise bt.BacktestError(f"{path.name} records a gate verdict that its own numbers do not give; it was edited "
                               "or written by another version of the harness")
    note = "not checked against the sealed ledger (pass --set <set dir>)" if m["split"] == "test" else None
    if args.set:
        fs = bt.load_frozen(Path(args.set))
        if fs.fingerprint != m["set"]["fingerprint"]:
            raise bt.BacktestError(f"{path.name} was scored on another set (fingerprint "
                                   f"{str(m['set']['fingerprint'])[:16]}, not {fs.fingerprint[:16]})")
        if m["split"] == "test":
            sha = hashlib.sha256(raw).hexdigest()
            hit = bt.Ledger(Path(args.set) / bt.LEDGER_NAME).scoring_of(sha, fs.split["test"])
            if hit is None:
                raise bt.BacktestError(f"the sealed ledger has no scoring of this {path.name} (sha256 {sha[:16]}), "
                                       "so it is not the recorded result of the sealed test")
            note = f"the sealed ledger recorded this file as scoring attempt {hit['attempt']}"
    print(recorded["words"])
    if note:
        print(note)
    return 0 if recorded["open"] else 1


def _bt_selfcheck(args, bt) -> int:
    sc = bt.selfcheck(args.n_pos, args.n_neg, args.worlds, args.seed, fpr_worlds=args.fpr_worlds)
    print(json.dumps(sc, indent=2, sort_keys=True))
    problems = bt.selfcheck_problems(sc)
    print("self-check: ok" if not problems else "self-check problems: " + "; ".join(problems))
    pw = sc["power"]
    print(f"power: each gate comparison passes {pw['rate']:.2f} of the time at {args.n_pos}/{args.n_neg} items when "
          f"the true AUROC moves {pw['auroc_from']:.2f} -> {pw['auroc_to']:.2f} (p < {pw['p_level']}); the gate needs "
          "both")
    return 0 if not problems else 1


def _fractions(text: str) -> tuple[float, ...]:
    try:
        return tuple(float(x) for x in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected three numbers such as 0.4,0.3,0.3, got {text!r}") from None


def _effort(text: str) -> tuple[str, str]:
    role, _, level = text.partition("=")
    if role not in g.PINNED or level not in g.EFFORT_LEVELS:
        raise argparse.ArgumentTypeError(f"expected ROLE=LEVEL with a role from {', '.join(sorted(g.PINNED))} and a "
                                         f"level from {', '.join(g.EFFORT_LEVELS)}, got {text!r}")
    return role, level


def _names(text: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in text.split(",") if x.strip())


# --- web UI ----------------------------------------------------------------------------------------------------------

def cmd_serve(args) -> int:
    from . import web
    try:
        web.serve(Path(args.out), port=args.port)
    except (OSError, ValueError) as e:  # the port is taken or out of range, or the folder cannot be written
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ideasim")
    sub = p.add_subparsers(dest="cmd", required=True)

    def backend(sp):
        sp.add_argument("--backend", default="claude-cli",
                        help="claude-cli (the default) and record:<file> call the real model on your Claude "
                             "subscription; record: also saves every reply. mock and recorded:<file> (a replay of "
                             "saved replies) cost nothing")
        sp.add_argument("--spend-ok", action="store_true",
                        help="allow a backend that uses your Claude subscription (refused without it)")

    def common(sp):
        backend(sp)
        sp.add_argument("--budget-usd", type=float, default=5.0)
        sp.add_argument("--out", default="runs")
        sp.add_argument("--effort", type=_effort, action="append", metavar="ROLE=LEVEL",
                        help="effort for one role, e.g. worker=low (repeatable); other roles keep their model's "
                             "default. For measuring what effort a role needs, not for everyday runs")

    r = sub.add_parser("run", help="simulate an idea")
    r.add_argument("idea")
    common(r)
    r.add_argument("--grounding", default=str(DEFAULT_GROUNDING))
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--per-segment", type=int, default=8)
    r.add_argument("--no-controls", action="store_true")
    r.add_argument("--founder", action="append", help="name to redact from persona prompts (repeatable)")
    r.add_argument("--memory", default=None, help="memory directory (default: none)")
    r.add_argument("--local", action="append", metavar="MODEL@URL",
                   help="run persona workers on an OpenAI-compatible server on this machine (vLLM, Ollama), e.g. "
                        "qwen3:8b@http://127.0.0.1:11434/v1; give twice to alternate two model families. No persona "
                        "text leaves the machine, so it cannot be combined with --memory. Optional key: "
                        "IDEASIM_LOCAL_API_KEY in .env")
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
    d.add_argument("--force", action="store_true", help="run even when the quiet gate finds nothing new")
    d.set_defaults(fn=cmd_dream)

    pr = sub.add_parser("proposals", help="list dream-pass proposals for review")
    pr.add_argument("--memory", default="memory")
    pr.add_argument("--status", default="waiting", choices=["waiting", "applied", "rejected", "stale", "all"])
    pr.set_defaults(fn=cmd_proposals)

    ap = sub.add_parser("approve", help="apply one waiting dream proposal (yours to decide; no model is called)")
    ap.add_argument("id")
    ap.add_argument("--memory", default="memory")
    ap.add_argument("--now", required=True, help="ISO time used for expiry when MEMORY.md is re-rendered")
    ap.set_defaults(fn=cmd_approve)

    rj = sub.add_parser("reject", help="close one waiting dream proposal; the same change is never filed again")
    rj.add_argument("id")
    rj.add_argument("--memory", default="memory")
    rj.add_argument("--reason", required=True)
    rj.set_defaults(fn=cmd_reject)

    b = sub.add_parser("backtest", help="M4 backtest harness: freeze a set, check it, probe it for leakage, score a "
                                        "split against the baselines, read the M6 gate")
    bs = b.add_subparsers(dest="bt_cmd", required=True)
    bf = bs.add_parser("freeze", help="validate <set>/items.jsonl, draw the split from --seed, write the manifest "
                                      "and start the sealed-test ledger (once per set)")
    bf.add_argument("set_dir")
    bf.add_argument("--seed", type=int, required=True)
    bf.add_argument("--fractions", type=_fractions, help="shares for dev,validation,test, such as 0.5,0.25,0.25: "
                    "needed for a set of real ventures, since a freeze cannot be undone (a synthetic set defaults to "
                    "0.4,0.3,0.3)")
    bf.set_defaults(fn=_backtest(_bt_freeze))
    bv = bs.add_parser("split", aliases=["verify"], help="check that a frozen set is unchanged; show its split and "
                                                         "whether the sealed test was scored")
    bv.add_argument("set_dir")
    bv.set_defaults(fn=_backtest(_bt_split))
    bp = bs.add_parser("probe", help="ask every brief-reading model whether it already knows each outcome; before "
                                     "freezing it checks every candidate, after it the dev and validation splits")
    bp.add_argument("set_dir")
    backend(bp)
    bp.add_argument("--budget-usd", type=float, default=5.0, help="cap per probed model")
    bp.add_argument("--out", default="runs")
    bp.set_defaults(fn=_backtest(_bt_probe))
    be = bs.add_parser("evaluate", help="score one split: the swarm against the single call, the base rate and "
                                        "random; the sealed test scores once")
    be.add_argument("set_dir")
    common(be)  # --budget-usd caps each swarm run; --budget-usd-total caps the command
    be.add_argument("--split", choices=["dev", "validation", "test"], default="validation")
    be.add_argument("--budget-usd-total", type=float, default=100.0,
                    help="cap on what this command alone spends (default 100): the next one starts again at 0, also on "
                         "the same recording. A reply replayed from a recording costs nothing")
    be.add_argument("--predictors", type=_names, default=("hybrid", "all_opus", "single_call", "base_rate", "random"),
                    help="comma list; the gate reads hybrid, single_call and base_rate; all_opus is the cost "
                         "comparison (the dearest predictor)")
    be.add_argument("--grounding", default=str(DEFAULT_GROUNDING))
    be.add_argument("--reask-unusable", action="store_true",
                    help="with --backend record:<file>, ask once more for a recorded reply that could not be used (a "
                         "plan that does not hold together, a single call with no number, a persona's reply that was "
                         "cut off, refused, empty, not JSON or no answer); the rest is replayed")
    be.add_argument("--seed", type=int, default=0)
    be.add_argument("--per-segment", type=int, default=4)
    be.add_argument("--no-controls", action="store_true")
    be.add_argument("--scorer", choices=["auto", "hashing"], default="auto")
    be.add_argument("--force-reason", default=None, help="written reason to re-score the sealed test (logged; the "
                                                         "re-score cannot open the gate)")
    be.add_argument("--selfcheck-worlds", type=int, default=200, help="0 skips the self-check and keeps the gate "
                                                                      "closed (refused on a real set's first sealed "
                                                                      "scoring)")
    be.add_argument("--selfcheck-fpr-worlds", type=int, default=2000)
    be.set_defaults(fn=_backtest(_bt_evaluate))
    bg = bs.add_parser("gate", help="read the M6 gate from a metrics.json (or its folder), re-derived from its own "
                                    "numbers; exit 0 when open, 1 when closed")
    bg.add_argument("metrics")
    bg.add_argument("--set", default=None, help="the set's folder: check the fingerprint and, for the sealed test, "
                                                "that its ledger recorded this exact file")
    bg.set_defaults(fn=_backtest(_bt_gate))
    sc = bs.add_parser("selfcheck", help="calibration and power of the harness at a split size; no model is called")
    sc.add_argument("--n-pos", type=int, default=10)
    sc.add_argument("--n-neg", type=int, default=10)
    sc.add_argument("--worlds", type=int, default=200)
    sc.add_argument("--fpr-worlds", type=int, default=2000)
    sc.add_argument("--seed", type=int, default=0)
    sc.set_defaults(fn=_backtest(_bt_selfcheck))

    s = sub.add_parser("serve", help="read-only local web UI on 127.0.0.1; the access token is in <out>/.ui_token")
    s.add_argument("--out", default="runs")
    s.add_argument("--port", type=int, default=8765, help="0 picks a free port")
    s.set_defaults(fn=cmd_serve)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    with egress.guard(allow_hosts=set(egress.DEFAULT_MODEL_HOSTS), allow_exec={"claude"}):
        try:
            with recording_held(getattr(args, "backend", ""), getattr(args, "spend_ok", False)):
                return args.fn(args)
        except SpendRefused as e:
            print(f"refused: {e}", file=sys.stderr)
            return 2
        except g.RecordingError as e:
            print(f"stopped: {e}", file=sys.stderr)
            return 5
        except Exception as e:  # refusals and stops are handled per command; anything else is unexpected
            traceback.print_exc()
            print(f"error: unexpected {type(e).__name__}; this is not a refusal or a closed gate (exit "
                  f"{EXIT_UNEXPECTED})", file=sys.stderr)
            return EXIT_UNEXPECTED


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
