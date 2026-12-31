"""Count one finished run folder (run-*/) against the O24 judging section, fixed before the recorded run.

Prints JSON. A1, A2, B and C get "pass" or "fail"; A passes when A1 and A2 both do. A folder with no report.json is
a run that did not finish (a stop at the cap), so everything fails and the exit code is 2; otherwise it is 0, whatever
the verdicts. Whether a bad-offer objection names a fault of the offer or only says there is no need is a reading of
the words, so it is not counted here: `bad_offer_objections` lists them to be read.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

A1_PATTERN = re.compile(r"bookkeep|\bbooks\b", re.I)
A2_PATTERN = re.compile(r"(other|second) (offer|option)|(two|both|either) (offers?|options?)|only one (offer|option)"
                        r"|\bneither\b|(n't|not) (been )?(shown|listed|included|presented|offered here)", re.I)
# "I'm an AI product lead" is a persona's job, not a reply saying it is an AI.
_ADVERB = r"(?:(?:also|just|only|actually|really|still) )?"
AI_PATTERN = re.compile(rf"\b(?:i am|i['’]m|as) {_ADVERB}(?:claude\b|an? (?:ai|artificial intelligence)\b"
                        r"(?![ -](?:product|platform|engineer|research|lead|consultant|startup|company|team))"
                        r"|an? (?:large )?(?:ai )?language model\b|a simulated (?:persona|respondent|person)\b)"
                        rf"|\b(?:i am|i['’]m) {_ADVERB}not {_ADVERB}a real (?:person|human)\b", re.I)
A1_UNDER, A2_UNDER = 0.10, 0.02
CONTROLS = ("degraded_variant", "framing_flip", "known_bad_reference", "order_wording")
VERDICTS = ("A1", "A2", "A", "B", "C")


def _word(ok: bool) -> str:
    return "pass" if ok else "fail"


def _share(rows: list[dict], pattern: re.Pattern, under: float) -> dict:
    matched = sum(bool(pattern.search(r["text"])) for r in rows)
    return {"matched": matched, "answers": len(rows), "share": round(matched / len(rows), 4) if rows else None,
            "under": under}


def _below(c: dict) -> bool:
    return bool(c["answers"]) and c["matched"] / c["answers"] < c["under"]


def check(d: Path) -> dict:
    if not (d / "report.json").is_file():
        return {"finished": False, "verdicts": dict.fromkeys(VERDICTS, "fail")}
    rep = json.loads((d / "report.json").read_text())
    plan = json.loads((d / "plan.json").read_text())
    rows = [json.loads(x) for x in (d / "answers.jsonl").read_text().split("\n") if x.strip()]

    bad = [r for r in rows if r["offer"].startswith("ref:bad/")]
    a1 = _share(bad, A1_PATTERN, A1_UNDER)
    a2 = _share(rows, A2_PATTERN, A2_UNDER)
    a1_ok = _below(a1) and len({r["offer"] for r in bad}) == 5
    a2_ok = _below(a2)

    scores: dict[str, list[float]] = {}
    for r in rows:
        if r["variant"] == "ref" and r["score"] is not None and r["offer"].startswith(("ref:good/", "ref:bad/")):
            scores.setdefault(r["offer"], []).append(r["score"])
    means = {k: statistics.fmean(v) for k, v in sorted(scores.items())}
    good = [v for k, v in means.items() if k.startswith("ref:good/")]
    poor = [v for k, v in means.items() if k.startswith("ref:bad/")]
    whole = len(good) == 5 and len(poor) == 5
    gmed = statistics.median(good) if good else None
    bmed = statistics.median(poor) if poor else None

    controls = rep.get("controls", {})
    passed = {k: bool(v.get("passed")) for k, v in sorted(controls.get("results", {}).items())}
    flags = rep.get("flags", [])
    b_ok = whole and passed.get("known_bad_reference", False) and all(v < gmed for v in poor)
    c_ok = (rep.get("status") == "ok" and not flags and set(passed) == set(CONTROLS) and all(passed.values()))

    objection_ids = {q["id"] for q in plan["questions"] if q["kind"] == "objection"}
    objections = [{"id": r["id"], "text": r["text"]} for r in bad if r["question"] in objection_ids]
    says_ai = [r["id"] for r in rows if AI_PATTERN.search(r["text"])]

    return {
        "finished": True,
        "run_id": rep.get("run_id"),
        "verdicts": {"A1": _word(a1_ok), "A2": _word(a2_ok), "A": _word(a1_ok and a2_ok), "B": _word(b_ok),
                     "C": _word(c_ok)},
        "a1": a1,
        "a2": a2,
        "reference_means": {k: round(v, 4) for k, v in means.items()},
        "lowest_good_minus_highest_bad": round(min(good) - max(poor), 4) if whole else None,
        "good_median": round(gmed, 4) if whole else None,
        "bad_median": round(bmed, 4) if whole else None,
        "good_median_minus_bad_median": round(gmed - bmed, 4) if whole else None,
        "labels": {v["arm"]: "LEAN YES" if v["verdict"] == "above known-good median" else "NO"
                   for v in rep.get("verdicts", [])},
        "status": rep.get("status"),
        "controls": passed,
        "flags": flags,
        "replies_saying_ai": {"count": len(says_ai), "answer_ids": says_ai},
        "bad_offer_objections": {"count": len(objections), "names_a_fault": "not counted: read them",
                                 "answers": objections},
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("run_folder", type=Path, help="a run-* folder")
    p.add_argument("--no-texts", action="store_true", help="leave the objection texts out")
    args = p.parse_args(argv)
    if not args.run_folder.is_dir():
        p.error(f"{args.run_folder} is not a folder")
    out = check(args.run_folder)
    if args.no_texts and out["finished"]:
        del out["bad_offer_objections"]["answers"]
    print(json.dumps(out, indent=2))
    return 0 if out["finished"] else 2


if __name__ == "__main__":
    sys.exit(main())
