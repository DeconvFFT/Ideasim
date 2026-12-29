"""One simulation run: plan -> sample personas -> workers answer -> SSR score -> controls -> report -> judge.

Deterministic for a given (idea, grounding table, seed, config, model replies): no clocks, sorted output, fixed
float formatting, and worker results collected in submission order.
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import idea as idea_mod
from . import plan as plan_mod
from . import report as report_mod
from . import stats
from .gateway import Gateway, GatewayError, no_answer, one_line, persona_answers, printable
from . import ssr

VERSION = "ideasim-0.1"

FRAMINGS = {
    "neutral": "",
    "own": "A friend of yours is building this and asked what you honestly think.",
    "competitor": "A large competitor has just launched this.",
}

WORKER_SYSTEM = (
    "You are a real person with the profile below. Answer as yourself, in your own words, honestly and briefly. "
    "You owe the people behind this offer nothing; say no when you would say no.\nPROFILE_JSON: {profile}\n"
)


@dataclass
class RunConfig:
    idea_path: Path
    grounding_path: Path
    out_dir: Path
    seed: int = 0
    per_segment: int = 8
    controls: bool = True
    judge: bool = True
    founder_names: list[str] = field(default_factory=list)
    memory_dir: Path | None = None
    references_dir: Path | None = None
    framing_seeds: int = 5
    max_workers: int = 8
    backend_name: str = "unknown"
    scorer: str = "auto"  # "auto": the selected local model + head when on disk (see ssr.default_scorer); "hashing"


@dataclass
class RunResult:
    run_id: str
    out_dir: Path
    report: dict
    flags: list[str]
    persona_replies: dict[str, tuple[int, int]]  # Context.persona_replies; the scores are made of "base"


def _redact_names(text: str, names: list[str]) -> str:
    for n in names:
        if n.strip():
            text = re.sub(rf"\b{re.escape(n)}\b('s)?", "the team", text, flags=re.I)
    return text


def printed_order(questions: list[dict], order: str = "fwd") -> list[dict]:
    """The questions as worker_prompt numbers them, from 1."""
    return questions if order == "fwd" else list(reversed(questions))


def worker_prompt(offer: str, questions: list[dict], framing: str = "neutral", order: str = "fwd",
                  wording: str = "text") -> str:
    qs = printed_order(questions, order)
    key = "alt_text" if wording == "alt" else "text"
    lines = [f"{i + 1}. [{q['id']}] {q[key]}" for i, q in enumerate(qs)]
    ctx = FRAMINGS[framing]
    head = f"<context>\n{ctx}\n</context>\n" if ctx else ""
    return (head + "Here is an offer.\n<offer>\n" + plan_mod.as_data(offer) + "\n</offer>\n\nQuestions:\n"
            + "\n".join(lines)
            + "\n\nReturn JSON with one key per question id and your answer, in your own words, as the value.")


class Context:
    """Everything a run's stages share. Controls use `ask` to put extra questions to the same personas."""

    def __init__(self, cfg: RunConfig, gw: Gateway):
        self.cfg, self.gw = cfg, gw
        self.idea = idea_mod.load(cfg.idea_path)
        self.grounding = plan_mod.Grounding.load(cfg.grounding_path)
        gsha = hashlib.sha256(Path(cfg.grounding_path).read_bytes()).hexdigest()
        # The controls score the reference offers against the idea's, so those runs need words that fit any offer.
        self.fixed_questions = cfg.controls or len(self.idea.arms) > 1
        parts = [VERSION, self.idea.sha256, gsha, cfg.seed, cfg.per_segment, cfg.controls, cfg.framing_seeds,
                 sorted(cfg.founder_names)]
        if self.fixed_questions:
            parts.append(plan_mod.FIXED_QUESTIONS)
        key = json.dumps(parts)
        self.run_id = "run-" + hashlib.sha256(key.encode()).hexdigest()[:12]
        self.out = Path(cfg.out_dir) / self.run_id
        self.out.mkdir(parents=True, exist_ok=True)
        self.scorer = ssr.default_scorer() if cfg.scorer == "auto" else ssr.Scorer()
        self.store = None
        if cfg.memory_dir:
            from .memory import MemoryStore
            self.store = MemoryStore(cfg.memory_dir)
        self.answers: list[dict] = []
        self.plan: dict = {}
        self.personas: list[dict] = []
        self.reply_issues: dict[str, dict[str, int]] = {}  # role -> {"not_json": n}: replies the run could not parse
        self.persona_replies: dict[str, tuple[int, int]] = {}  # variant -> replies, and how many could not be used
        self._draws: dict[tuple[str, str], int] = {}  # (system, prompt) -> how many times this run has sent it
        self._issues_lock = threading.Lock()

    def note_reply_issue(self, role: str, kind: str) -> None:
        with self._issues_lock:
            r = self.reply_issues.setdefault(role, {})
            r[kind] = r.get(kind, 0) + 1

    def model_replies(self) -> dict[str, dict[str, int]]:
        """Per role, replies that could not be used as asked: the gateway's counts (cut off, refused, empty) plus
        this run's (not JSON)."""
        out = {r: dict(v) for r, v in self.gw.incidents().items()}
        for role, v in self.reply_issues.items():
            for k, n in v.items():
                out.setdefault(role, {})[k] = out.get(role, {}).get(k, 0) + n
        return {r: dict(sorted(v.items())) for r, v in sorted(out.items())}

    @property
    def intent_q(self) -> str:
        return next(q["id"] for q in self.plan["questions"] if q["kind"] == "intent")

    @property
    def objection_q(self) -> str:
        return next(q["id"] for q in self.plan["questions"] if q["kind"] == "objection")

    def memory_text(self) -> str:
        if not self.store:
            return ""
        md = (self.store.root / "MEMORY.md").read_text()
        # Any word of the title or category, best bm25 match first (owner decision O11), capped at 4 of 600 characters.
        hits = self.store.search_chunks(self.idea.title + " " + self.idea.category, limit=4, any_word=True)
        ex = "\n".join(f"[seed excerpt from {h['doc_path']}] {h['text'][:600]}" for h in hits)
        return md + ("\n" + ex if ex else "")

    def ask(self, variant: str, offers: dict[str, str], framing="neutral", order="fwd", wording="text",
            personas: list[dict] | None = None) -> dict[tuple[str, str], dict]:
        """Ask each persona about each offer. Returns {(persona_id, offer_key): {qid: text, '_score': float}}."""
        personas = personas if personas is not None else self.personas
        jobs = []
        asked_ids = tuple(q["id"] for q in printed_order(self.plan["questions"], order))
        for k, t in offers.items():
            text = _redact_names(t, self.cfg.founder_names)
            prompt = worker_prompt(text, self.plan["questions"], framing, order, wording)
            for p in personas:
                sysmsg = WORKER_SYSTEM.format(profile=json.dumps({"id": p["id"], "traits": p["traits"]},
                                                                 sort_keys=True))
                # Numbered here, in job order, so a repeat (the identical re-run) is a new sample and replays alike.
                draw = self._draws.get((sysmsg, prompt), 0)
                self._draws[(sysmsg, prompt)] = draw + 1
                jobs.append((p, k, sysmsg, prompt, draw))

        def one(job):
            p, k, sysmsg, prompt, draw = job
            reply = self.gw.call("worker", prompt, system=sysmsg, run_id=self.run_id, seed=self.cfg.seed, draw=draw,
                                 needs=self.intent_q, asked=asked_ids)
            bad = reply.incident is not None
            try:
                ans = persona_answers(reply, asked_ids)
                bad = bad or no_answer(ans, self.intent_q)  # what the score is made of
                ans = {q["id"]: str(ans.get(q["id"], "")) for q in self.plan["questions"]}
            except ValueError:
                bad = True
                if reply.strip():  # an empty reply is counted by the gateway
                    self.note_reply_issue("worker", "not_json")
                ans = {q["id"]: (reply if q["kind"] == "intent" else "") for q in self.plan["questions"]}
            return p, k, ans, bad

        with cf.ThreadPoolExecutor(self.cfg.max_workers) as ex:
            results = list(ex.map(one, jobs))
        asked, unusable = self.persona_replies.get(variant, (0, 0))
        self.persona_replies[variant] = asked + len(results), unusable + sum(bad for *_, bad in results)
        self.scorer.warm([ans[self.intent_q] for _, _, ans, _ in results])
        out = {}
        for p, k, ans, _ in results:
            s = self.scorer.score(ans[self.intent_q])
            out[(p["id"], k)] = {**ans, "_score": s, "_dist": self.scorer.distribution(ans[self.intent_q])}
            for qid, text in sorted(ans.items()):
                aid = f"a:{variant}:{k}:{p['id']}:{qid}"
                row = {"id": aid, "variant": variant, "offer": k, "persona": p["id"], "segment": p["segment"],
                       "question": qid, "text": text, "score": round(s, 6) if qid == self.intent_q else None}
                self.answers.append(row)
                if self.store:
                    self.store.append_event(self.run_id, {"type": "answer", **row})
        return out


def run(cfg: RunConfig, gw: Gateway) -> RunResult:
    if cfg.memory_dir and getattr(gw, "private_roles", None):  # --local: persona text stays on this machine
        raise GatewayError("this gateway keeps persona text on this machine (--local), but a memory store would keep "
                           "persona answers for later cloud calls (the dream pass quotes them, and the planner reads "
                           "MEMORY.md); run without memory_dir")
    ctx = Context(cfg, gw)
    # strict: nothing can run without a plan, so a cut-off, refused or empty reply stops the run and says which
    raw = gw.call("planner", plan_mod.planner_prompt(ctx.idea, ctx.grounding, ctx.memory_text(), cfg.per_segment),
                  system=plan_mod.PLANNER_SYSTEM, run_id=ctx.run_id, strict=True, seed=cfg.seed)
    ctx.plan = plan_mod.validate(plan_mod.extract_json(raw), ctx.idea, ctx.grounding)
    if ctx.fixed_questions:
        ctx.plan["questions"] = [dict(q) for q in plan_mod.FIXED_QUESTIONS]
    _write(ctx.out / "plan.json", json.dumps(ctx.plan, indent=2, sort_keys=True) + "\n")
    ctx.personas = plan_mod.sample_personas(ctx.plan, ctx.grounding, cfg.per_segment, cfg.seed)
    _write(ctx.out / "personas.jsonl", "".join(json.dumps(p, sort_keys=True) + "\n" for p in ctx.personas))

    base = ctx.ask("base", {a.name: a.text for a in ctx.idea.arms})
    scores = {a.name: np.array([base[(p["id"], a.name)]["_score"] for p in ctx.personas]) for a in ctx.idea.arms}

    controls = {"status": "not run"}
    if cfg.controls:
        from . import controls as controls_mod
        controls = controls_mod.run_all(ctx, base, scores)

    rep = report_mod.build(ctx, base, scores, controls)
    if ctx.fixed_questions:
        rep["caveats"].append("Each person saw one offer at a time, and nobody chose between offers.")
    rep["segment_people"] = plan_mod.segment_people(ctx.plan, ctx.grounding, cfg.per_segment, ctx.personas)
    rep["caveats"] += report_mod.thin_segments(rep["segment_people"])

    def write(prompt: str) -> str:
        return gw.call("writer", prompt, system=report_mod.WRITER_SYSTEM, run_id=ctx.run_id, seed=cfg.seed).strip()

    rep["summary"] = write(report_mod.writer_prompt(rep))
    if cfg.judge and cfg.controls:
        from . import judge as judge_mod
        why = list(dict.fromkeys(judge_mod.summary_reasons(rep)))
        if why:  # one more writer call can save a report that is otherwise paid for and lost; the judge then decides
            rewrite = rep["summary_rewrite"] = {"first_draft": rep["summary"], "reasons": why}
            try:
                rep["summary"] = write(report_mod.rewrite_prompt(rep))
            except GatewayError as e:  # the run can end without this call: the judge blocks the first draft, as it is
                rewrite["failed"] = one_line(e, 300)
        rep["judge"] = judge_mod.judge(ctx, rep)
    rep["cost"] = {"by_role": gw.by_role(), "usd": gw.total_usd(), "tokens": gw.spent_tokens,
                   "note": "notional, at API list prices; runs on a Claude subscription are billed by plan"}
    rep["model_replies"] = ctx.model_replies()
    if getattr(gw, "private_roles", None):  # --local: what stayed on this machine, and what the cloud judges missed
        rep["privacy"] = gw.privacy()
        rep["caveats"].append(_privacy_caveat(rep["privacy"], rep["judge"].get("withheld")))
    report_mod.finalise(rep)
    _write(ctx.out / "answers.jsonl", "".join(json.dumps(a, sort_keys=True) + "\n" for a in ctx.answers))
    _write(ctx.out / "report.json", json.dumps(rep, indent=2, sort_keys=True) + "\n")
    _write(ctx.out / "report.md", printable(report_mod.render_md(rep)))  # model text cannot drive a terminal
    if ctx.store:
        rsha = hashlib.sha256((ctx.out / "report.json").read_bytes()).hexdigest()
        with ctx.store.db:
            ctx.store.db.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?)",
                                 (ctx.run_id, ctx.idea.sha256, cfg.seed, rsha, gw.spent_usd, gw.spent_tokens,
                                  json.dumps(rep["flags"])))
    return RunResult(ctx.run_id, ctx.out, rep, rep["flags"], ctx.persona_replies)


def _privacy_caveat(priv: dict, withheld: dict | None) -> str:
    """withheld: what the judges' inputs had replaced at the source, by kind (None when the judges did not run)."""
    local = sorted({r["model"] for role in priv["private_roles"] for r in priv["routes"].get(role, []) if r["local"]})
    n = sum(priv["withheld_spans"].values())
    spans = f"{n} persona-text span{'' if n == 1 else 's'}"
    head = f"Local mode: {', '.join(priv['private_roles'])} calls ran on {', '.join(local)} on this machine"
    if withheld is None:
        return f"{head}, and {spans} {'was' if n == 1 else 'were'} withheld from cloud models."
    return (f"{head}. The cloud judges read this report with persona answers redacted at the source "
            f"({withheld['quotes']} objection quotes and {withheld['answers']} sampled answers), and the scrub "
            f"withheld {spans} more from cloud models.")


def _write(p: Path, s: str) -> None:
    p.write_text(s)
