"""Report: report.json (structured, every claim points at data) and report.md rendered from it, deterministically."""
from __future__ import annotations

from collections import Counter

import numpy as np

from . import impact, ssr, stats
from .gateway import one_line
from .plan import as_data, json_data

REPLY_LABELS = {"empty": "empty", "not_json": "not JSON", "cut_off": "cut off at max_tokens",
                "refused": "refused"}  # model_replies kinds (gateway.incident, run.Context.note_reply_issue)

WRITER_SYSTEM = (
    "You write the short summary at the top of a market-simulation report, for a founder deciding which offer to "
    "test with real people. Use only the claims in <data>, and cite each claim you use by its id in square brackets, "
    "like [C1]. Every number you write must appear in a claim. Do not state a market size, a money amount, or what "
    "share or number of real people will buy: the results rank offers using simulated personas, they do not forecast "
    "sales. A citation or number that does not trace to <data> blocks the report. Plain words."
)

GO_BY_TABLE = "Go by the ranked offers table, not by this sentence"  # judge.order_reasons, before it quotes one
RANKING_CAVEAT = ("Simulated personas, not people. Read results as relative rankings between offers and framings, "
                  "not as forecasts of how many people will buy.")
CAVEATS = [
    RANKING_CAVEAT,
    "Absolute levels and spread are unreliable in persona simulation; effect sizes tend to be overstated.",
    "Segment differences are low-confidence leads: simulated gaps between groups are often inflated 2 to 4 times "
    "and the wrong segment is often picked.",
    "Calibration is not claimed until a real-survey or interview anchor exists for this idea.",
    "Novel product categories are untested in the persona-simulation literature.",
]


def r4(x: float) -> float:
    return float(f"{float(x):.4f}")


def build(ctx, base: dict, scores: dict, controls: dict) -> dict:
    seed = ctx.cfg.seed
    arms = []
    for i, a in enumerate(ctx.idea.arms):
        s = scores[a.name]
        lo, hi = stats.bootstrap_ci(s, seed=seed * 1000 + i)
        dist = np.mean([base[(p["id"], a.name)]["_dist"] for p in ctx.personas], axis=0)
        arms.append({"arm": a.name, "n": int(s.size), "mean": r4(s.mean()), "ci": [r4(lo), r4(hi)],
                     "distribution": [r4(x) for x in dist]})
    arms.sort(key=lambda x: (-x["mean"], x["arm"]))
    for k, a in enumerate(arms, 1):
        a["rank"] = k

    pairwise = []
    names = [a["arm"] for a in arms]
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            d = stats.paired_diff(scores[names[i]], scores[names[j]], seed=seed * 1000 + 100 + i * 10 + j)
            pairwise.append({"a": names[i], "b": names[j], "diff": r4(d.estimate), "ci": [r4(d.lo), r4(d.hi)],
                             "p": r4(d.p), "clear": bool(d.lo > 0)})

    segments = []
    seg_names = sorted({p["segment"] for p in ctx.personas})
    for a in ctx.idea.arms:
        for sname in seg_names:
            idx = [k for k, p in enumerate(ctx.personas) if p["segment"] == sname]
            v = scores[a.name][idx]
            lo, hi = stats.bootstrap_ci(v, seed=seed * 1000 + 500 + len(segments))
            segments.append({"arm": a.name, "segment": sname, "n": len(idx), "mean": r4(v.mean()),
                             "ci": [r4(lo), r4(hi)], "confidence": "low"})

    objections = []
    for a in ctx.idea.arms:
        ranked = sorted(ctx.personas, key=lambda p: (base[(p["id"], a.name)]["_score"], p["id"]))
        texts = Counter()
        example = {}
        for p in ranked:
            t = base[(p["id"], a.name)][ctx.objection_q].strip()
            if not t:
                continue
            texts[t] += 1
            example.setdefault(t, p["id"])
        top = sorted(texts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        objections.append({"arm": a.name, "quotes": [
            {"text": t, "count": c, "persona": example[t],
             "answer_id": f"a:base:{a.name}:{example[t]}:{ctx.objection_q}"} for t, c in top]})

    targets = [{"kind": s.get("interview_target") or s["name"], "segment": s["name"]} for s in ctx.plan["segments"]]

    claims = [{"id": "C1", "text": f"{arms[0]['arm']} has the highest mean purchase intent of the offers tested "
               f"(mean {arms[0]['mean']:.2f} on a 1-5 scale, 95% CI {arms[0]['ci'][0]:.2f} to {arms[0]['ci'][1]:.2f}).",
               "evidence": [f"arms.{arms[0]['arm']}"]}]
    for k, pw in enumerate(pairwise, 2):
        if pw["clear"]:
            t = (f"{pw['a']} scores higher than {pw['b']} by {pw['diff']:.2f} "
                 f"(95% CI {pw['ci'][0]:.2f} to {pw['ci'][1]:.2f}).")
        else:
            t = (f"No clear difference between {pw['a']} and {pw['b']} "
                 f"(difference {pw['diff']:.2f}, 95% CI {pw['ci'][0]:.2f} to {pw['ci'][1]:.2f}).")
        claims.append({"id": f"C{k}", "text": t, "evidence": [f"pairwise.{pw['a']}|{pw['b']}"]})

    caveats = list(CAVEATS)
    caveats.append(f"Grounding: {ctx.grounding.fidelity} ({ctx.grounding.source}).")
    caveats.append(f"Scorer: {ctx.scorer.name}"
                   + (" (lexical embedder plus intent lexicon; lower fidelity than a neural sentence embedder)."
                      if ctx.scorer.embedder.name.startswith("hashing") else "."))
    return {
        "run_id": ctx.run_id, "version": "ideasim-0.1",
        "idea": {"title": ctx.idea.title, "category": ctx.idea.category, "sha256": ctx.idea.sha256},
        "seed": seed, "backend": ctx.cfg.backend_name,
        "models": {r: ctx.gw.model_for(r) for r in ("planner", "worker", "writer", "judge", "judge_b")},
        "grounding": {"fidelity": ctx.grounding.fidelity, "source": ctx.grounding.source},
        "embedder": ctx.scorer.name,
        "scorer_qualification": ssr.qualify(ctx.scorer),
        "n_personas": len(ctx.personas),
        "arms": arms, "pairwise": pairwise, "segments": segments, "objections": objections,
        "interview_targets": targets, "hypotheses": ctx.plan.get("hypotheses", []),
        # O20: blockers flag the run (finalise); caveats are limits on reading it, shown with the others (render_md)
        "plan_blockers": ctx.plan.get("blockers", []), "plan_caveats": ctx.plan.get("caveats", []),
        "controls": {k: v for k, v in controls.items() if k != "verdicts"},
        "verdicts": controls.get("verdicts", []), "claims": claims, "caveats": caveats,
        "control_impact": impact.of_report({"arms": arms, "pairwise": pairwise, "controls": controls}),
        "judge": {"status": "not run"},
    }


def thin_segments(people: list[dict]) -> list[str]:
    """A caveat naming each segment (plan.segment_people) that asked fewer people than planned; none when all filled."""
    thin = [f"{one_line(s['segment'], 80)} ({s['distinct_rows']} of {s['planned']})" for s in people
            if 0 < s["distinct_rows"] < s["planned"]]
    if not thin:
        return []
    return [f"Fewer people than planned fit these segments, and each was asked once: {', '.join(thin)}. One person "
            "moves such a segment more, and an interval from a handful of people is too narrow to trust, so read it as a "
            "question to ask real people."]


def writer_prompt(rep: dict) -> str:
    data = {k: rep[k] for k in ("arms", "pairwise", "claims", "controls")}
    return "Write the summary.\n<data>\n" + json_data(data) + "\n</data>"


def rewrite_prompt(rep: dict) -> str:
    """The writer's prompt again, with the draft that did not pass and why (rep["summary_rewrite"])."""
    old = rep["summary_rewrite"]
    return (writer_prompt(rep) + "\n\nThis is your first draft:\n<draft>\n" + as_data(old["first_draft"])
            + "\n</draft>\n\nA script checked it against <data> and did not accept it, for these reasons:\n<reasons>\n"
            + "\n".join(f"- {as_data(why)}" for why in old["reasons"])
            + "\n</reasons>\n\nWrite the whole summary again without these problems. The new one replaces the draft "
              "and is checked the same way, so do not mention the draft or the check.")


def finalise(rep: dict) -> None:
    flags = []
    c = rep.get("controls", {})
    if c.get("status") == "not run":
        flags.append("controls not run")
    for name, res in sorted((c.get("results") or {}).items()):
        if not res.get("passed"):
            flags.append(f"control failed: {name}")
    q = rep.get("scorer_qualification")
    if q is not None and not q.get("passed"):
        flags.append(f"scorer not qualified: Spearman {q.get('spearman')} on the blind set (bar 0.75, rising means)")
    for b in rep.get("plan_blockers") or []:
        flags.append(f"the planner reports a problem with this study: {b}")
    for s in rep.get("segment_people") or []:
        if not s["asked"]:
            flags.append(f"nobody was asked for the planned segment {one_line(s['segment'], 80)!r}: no one in the "
                         "grounding table fits its filter, so this report says nothing about them. Interview them for "
                         "real, or run again with a --grounding table that holds them")
    for role, counts in sorted((rep.get("model_replies") or {}).items()):
        parts = [f"{n} {REPLY_LABELS.get(k, k)}" for k, n in sorted(counts.items()) if n]
        if parts:
            flags.append(f"unusable {role} replies: " + ", ".join(parts))
    j = rep.get("judge", {})
    if j.get("status") == "blocked":
        flags.append("judge blocked the report: " + "; ".join(j.get("reasons", [])))
    elif j.get("status") == "not run":
        flags.append("judge not run")
    rep["flags"] = flags
    rep["status"] = "blocked" if j.get("status") == "blocked" else ("flagged" if flags else "ok")


def _failed_first(detail: str) -> str:
    """A control's results, the failed ones first: "Failed: ...; ... Passed: ...", each as the control wrote it."""
    parts = detail.split("; ")
    failed = [x for x in parts if "FAIL" in x]
    passed = [x for x in parts if "FAIL" not in x]
    if not failed:
        return detail
    return f"Failed: {'; '.join(failed)}." + (f" Passed: {'; '.join(passed)}." if passed else "")


def _flags(flags: list[str], said: dict[str, dict]) -> list[str]:
    """report.json's flags as report.md lists them: a failed control's flag carries its answer (impact.answers), and
    the failed controls' flags, which finalise lists together, come in impact.risk_rank order."""
    at = [i for i, f in enumerate(flags) if f.startswith("control failed: ")]
    ranked = sorted((flags[i] for i in at),
                    key=lambda f: impact.risk_rank(said.get(f.removeprefix("control failed: "))))
    out = list(flags)
    for i, f in zip(at, ranked):
        name = f.removeprefix("control failed: ")
        out[i] = said[name]["flag"] if name in said else f
    return out


def render_md(rep: dict) -> str:
    L = [f"# Idea Sim report: {rep['idea']['title']}", ""]
    L.append(f"Run `{rep['run_id']}`, seed {rep['seed']}, {rep['n_personas']} personas, backend {rep['backend']}. "
             f"Status: **{rep['status'].upper()}**.")
    said = {a["control"]: a for a in impact.answers(rep)}
    if rep["flags"]:
        L += ["", "Flags:"] + [f"- {f}" for f in _flags(rep["flags"], said)]
    L += ["", "## Summary", ""] + ([impact.summary(rep), ""] if said else [])
    L += [rep.get("summary", ""), ""]
    if old := rep.get("summary_rewrite"):
        why = "; ".join(r.partition(f". {GO_BY_TABLE}")[0] for r in old["reasons"])
        L += [f"A rewrite was tried once and failed ({old['failed']}), so this is the first draft. It did not pass the "
              f"judge's checks: {why}." if "failed" in old else
              f"This summary was rewritten once, because the first draft did not pass the judge's checks: {why}. The "
              "first draft is in report.json, under summary_rewrite.", ""]
    L += ["## Ranked offers (purchase intent, 1-5)", "",
          "| Rank | Offer | Mean | 95% CI | n |", "|---|---|---|---|---|"]
    for a in rep["arms"]:
        L.append(f"| {a['rank']} | {a['arm']} | {a['mean']:.2f} | {a['ci'][0]:.2f} to {a['ci'][1]:.2f} | {a['n']} |")
    if rep.get("verdicts"):
        L += ["", "## Verdict against reference ideas", ""]
        for v in rep["verdicts"]:
            word = "LEAN YES" if v["verdict"] == "above known-good median" else "NO"
            extra = ", also below the known-bad median" if v.get("below_bad_median") else ""
            L.append(f"- {v['arm']}: **{word}**. Mean {v['mean']:.2f} vs known-good median "
                     f"{v['good_median']:.2f} and known-bad median {v['bad_median']:.2f}{extra}.")
    L += ["", "## Findings", ""] + [f"- [{c['id']}] {c['text']}" for c in rep["claims"]]
    L += ["", "## Top objections", ""]
    for o in rep["objections"]:
        L.append(f"**{o['arm']}**")
        L += [f"- \"{q['text']}\" ({q['count']} personas, e.g. {q['persona']})" for q in o["quotes"]]
        L.append("")
    L += ["## Segment leads (low confidence)", "", "| Offer | Segment | Mean | 95% CI | n |", "|---|---|---|---|---|"]
    for s in rep["segments"]:
        L.append(f"| {s['arm']} | {s['segment']} | {s['mean']:.2f} | {s['ci'][0]:.2f} to {s['ci'][1]:.2f} | {s['n']} |")
    unasked = {s["segment"] for s in rep.get("segment_people") or [] if not s["asked"]}
    L += ["", "## Who to interview for real", ""]
    L += [f"- {t['kind']} ({t['segment']}{', not asked in this run' if t['segment'] in unasked else ''})"
          for t in rep["interview_targets"]]
    c = rep["controls"]
    L += ["", "## Controls", ""]
    if c.get("status") == "not run":
        L.append("CONTROLS: NOT RUN")
    else:
        L.append("CONTROLS: " + ("PASS" if c.get("passed") else "FAIL"))
        for name, res in sorted(c["results"].items()):
            detail = _failed_first(res["detail"]) if name in said else res["detail"]
            L.append(f"- {name}: {'pass' if res['passed'] else 'FAIL'}. {detail}")
            L += [f"  - {said[name]['line']}"] if name in said else []
    j = rep["judge"]
    L += ["", "## Judge", "", f"Status: {j.get('status')}."]
    for r in j.get("reasons", []):
        L.append(f"- {r}")
    L += ["", "## Caveats", ""] + [f"- {x}" for x in rep["caveats"]]
    L += [f"- The planner notes: {x}" for x in rep.get("plan_caveats") or []]
    cost = rep.get("cost", {})
    L += ["", "## Cost", "", f"Notional ${cost.get('usd', 0):.4f}, {cost.get('tokens', 0)} tokens "
          f"({cost.get('note', '')}).", "",
          "| Role | Model | Calls | Tokens in | of which cache read | of which cache write | Tokens out | USD |",
          "|---|---|---|---|---|---|---|---|"]
    for role, r in sorted(cost.get("by_role", {}).items()):
        L.append(f"| {role} | {rep['models'].get(role, '')} | {r['calls']} | {r['input_tokens']} | "
                 f"{r.get('cache_read_tokens', 0)} | {r.get('cache_write_tokens', 0)} | {r['output_tokens']} | "
                 f"{r['usd']:.4f} |")
    # Raw: the judges read this render, and the --local scrub matches persona text as written. run.py filters the
    # file it writes (gateway.printable).
    return "\n".join(L) + "\n"
