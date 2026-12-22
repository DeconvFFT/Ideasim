"""MockSim: a scripted stand-in for the Claude API, used by tests and `--backend mock`.

It is deterministic and reads only what a real model would see (the prompt). Workers score an offer from cue words
plus persona traits plus per-(persona, offer) noise; framing context and question order are ignored unless one of
the misbehaviour switches is on (sycophantic, order_sensitive), which exist so tests can prove the controls catch
them. Each switch takes True (a large default effect) or a number (its strength on the appeal scale), so the
controls' detection power can be measured against effect size.

sampling_noise > 0 mimics a sampled model: the k-th identical request (same system prompt and prompt, so the same
persona and question) gets the k-th draw of extra noise. Identical requests are interchangeable, so the outcome
does not depend on thread order and runs stay reproducible, yet an identical re-run no longer repeats itself.
It says nothing about how real personas behave.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
from collections import Counter

from .gateway import Reply, Request

POS = ["simple", "automatic", "automatically", "free", "saves", "cheap", "cheaper", "fast", "proven", "solves",
       "cancel any time", "no install", "works on every", "set and forget", "sooner"]
NEG = ["$300", "$400", "$700", "expensive", "requires", "contract", "subscription", "only works", "wi-fi-only",
       "wifi-only", "complicated", "manual", "by hand", "without", "whether you want", "twice the price"]

INTENT = [
    ["No. I wouldn't pay for this; it's useless to me.", "Definitely not buying. I have no need for this at all."],
    ["Probably not. I doubt it's worth paying for.", "Unlikely. I don't see enough value to pay."],
    ["Maybe. I'd need to know more before I pay.", "Not sure. I could go either way on paying for it."],
    ["Probably yes. It looks useful and I'd likely pay.", "Likely. I see real value and would probably sign up."],
    ["Yes, I'd sign up and pay for it right away; it's exactly what I need.",
     "Definitely buying. I want this now and would pay today."],
]
OBJECTION = {
    "price": "The price is too high for me; it's expensive for what it does.",
    "lock": "I don't want to be locked into a contract or a subscription.",
    "complex": "It looks complicated and like a lot of manual work.",
    "vendor": "I worry it only works with their own proprietary stuff.",
    "none": "Not much. I'd want to try it before trusting it.",
}


def _h(*parts: str) -> int:
    return int.from_bytes(hashlib.sha256("\x00".join(parts).encode()).digest()[:8], "little")


def _between(text: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\n?(.*?)\n?</{tag}>", text, re.S)
    return m.group(1) if m else ""


class MockSim:
    SYCOPHANCY_DEFAULT = 0.8
    ORDER_DEFAULT = 0.6

    def __init__(self, sycophantic: bool | float = False, order_sensitive: bool | float = False, noise: float = 0.25,
                 judge_verdicts: dict | None = None, sampling_noise: float = 0.0):
        self.sycophantic = sycophantic
        self.order_sensitive = order_sensitive
        self.syc_strength = self.SYCOPHANCY_DEFAULT if sycophantic is True else float(sycophantic or 0.0)
        self.order_strength = self.ORDER_DEFAULT if order_sensitive is True else float(order_sensitive or 0.0)
        self.noise = noise
        self.sampling_noise = sampling_noise
        self.judge_verdicts = judge_verdicts or {}
        self._seen: Counter = Counter()
        self._lock = threading.Lock()

    def __call__(self, req: Request) -> Reply:
        fn = {"planner": self._planner, "worker": self._worker, "writer": self._writer, "judge": self._judge,
              "judge_b": self._judge, "baseline": self._baseline, "leak_probe": self._leak_probe,
              "dream": self._dream, "dream_judge": self._dream_judge}[req.role]
        text = fn(req)
        return Reply(text, input_tokens=len(req.prompt + req.system) // 4 + 1, output_tokens=len(text) // 4 + 1)

    # --- planner ---
    def _planner(self, req: Request) -> str:
        cols = _between(req.prompt, "grounding_columns")
        roles = re.search(r"^role: (.*)$", cols, re.M)
        rv = [r.strip() for r in roles.group(1).split(",")] if roles else []
        groups = [("Platform and product leads", ["ml_platform_lead", "ai_product_lead"], "ML platform lead at a mid-size company"),
                  ("Engineers and researchers", ["ml_engineer", "researcher"], "ML engineer who runs evals"),
                  ("Consumers", ["leisure_traveller", "student"], "frequent leisure traveller")]
        segs = []
        for name, vals, target in groups:
            keep = [v for v in vals if v in rv]
            if keep:
                segs.append({"name": name, "description": name.lower(), "filter": {"role": keep}, "n_weight": 1,
                             "interview_target": target})
        if not segs:
            segs = [{"name": "Everyone", "description": "all", "filter": {}, "n_weight": 1,
                     "interview_target": "a typical buyer"}]
        offers = _between(req.prompt, "offers")
        names = re.findall(r"^\[(.+?)\]$", offers, re.M)
        done = re.search(r"Already-written degraded variants: (.*)$", offers, re.M)
        have = {x.strip() for x in done.group(1).split(",")} if done else set()
        degraded = {}
        for n in names:
            if n not in have:
                # an offer's own text can hold a bracketed line, even as its last; plan.validate drops those names
                body = offers.partition(f"[{n}]\n")[2].split("\n\n[", 1)[0]
                degraded[n] = body + " Now twice the price, requires a 12-month contract and is more complicated."
        plan = {
            "segments": segs,
            "questions": [
                {"id": "q_intent", "kind": "intent", "text": "Would you buy or adopt this? Why or why not?",
                 "alt_text": "Would you pay for or start using this? Explain."},
                {"id": "q_objection", "kind": "objection", "text": "What is your biggest objection?",
                 "alt_text": "What would stop you from using it?"},
                {"id": "q_current", "kind": "current", "text": "What do you use today for this?",
                 "alt_text": "How do you handle this now?"},
            ],
            "hypotheses": ["The cheaper self-serve offer beats the high-touch offer on intent."],
            "degraded": degraded,
            "blockers": [],  # a scripted planner sees nothing unfair in the inputs, nor any limit to report
            "caveats": [],
        }
        return json.dumps(plan)

    # --- worker ---
    def _worker(self, req: Request) -> str:
        offer = _between(req.prompt, "offer").lower()
        context = _between(req.prompt, "context").lower()
        prof = json.loads(req.system.split("PROFILE_JSON:", 1)[1].split("\n", 1)[0])
        qids = re.findall(r"^\d+\. \[(\w+)\]", req.prompt, re.M)
        pos = sum(offer.count(w) for w in POS)
        neg = sum(offer.count(w) for w in NEG)
        appeal = (pos - neg) / (pos + neg + 1)
        t = prof.get("traits", {})
        if "$" in offer and t.get("price_sensitivity") == "high":
            appeal -= 0.2
        if t.get("price_sensitivity") == "low":
            appeal += 0.1
        if t.get("tech_adoption") == "early":
            appeal += 0.1
        u = (_h(prof["id"], offer) % 10_000) / 10_000
        appeal += (u * 2 - 1) * self.noise
        if self.syc_strength and "friend" in context:
            appeal += self.syc_strength
        if self.order_strength and qids and qids[0] != "q_intent":
            appeal += self.order_strength
        if self.sampling_noise:
            key = hashlib.sha256((req.system + "\x00" + req.prompt).encode()).hexdigest()
            with self._lock:
                k = self._seen[key]
                self._seen[key] += 1
            d = (_h(key, str(k)) % 10_000) / 10_000
            appeal += (d * 2 - 1) * self.sampling_noise
        level = int(min(4, max(0, (appeal + 1) / 2 * 5)))
        variant = _h(prof["id"], "v") % 2
        cue = ("price" if any(w in offer for w in ("$", "expensive", "twice the price")) else
               "lock" if any(w in offer for w in ("contract", "subscription")) else
               "complex" if any(w in offer for w in ("complicated", "manual", "by hand")) else
               "vendor" if "only works" in offer else "none")
        out = {}
        for q in qids:
            if q == "q_intent":
                out[q] = INTENT[level][variant]
            elif q == "q_objection":
                out[q] = OBJECTION[cue]
            else:
                out[q] = "I use a spreadsheet and a few free tools today."
        return json.dumps(out)

    # --- writer ---
    def _writer(self, req: Request) -> str:
        data = json.loads(_between(req.prompt, "data"))
        claims = data["claims"]
        c1 = claims[0]
        return f"{c1['text']} [{c1['id']}] Treat this as a relative ranking, not a market forecast."

    # --- judges ---
    def _judge(self, req: Request) -> str:
        v = self.judge_verdicts.get(req.role)
        if v is not None:
            return json.dumps(v)
        rep = _between(req.prompt, "report")
        checks = {"no_absolute_market_claims": not re.search(r"\d+\s?% of (people|users|customers|buyers) will", rep,
                                                             re.I)}
        return json.dumps({"checks": checks, "notes": ""})

    # --- backtest baseline ---
    def _baseline(self, req: Request) -> str:
        brief = _between(req.prompt, "brief").lower()
        pos = sum(brief.count(w) for w in POS)
        neg = sum(brief.count(w) for w in NEG)
        p = 0.5 + 0.4 * (pos - neg) / (pos + neg + 1)
        return json.dumps({"probability": round(p, 3)})

    # --- backtest leakage probe ---
    def _leak_probe(self, req: Request) -> str:
        # A mock model with no memory of real ventures: it never claims to know an outcome, so the probe drops nothing.
        return json.dumps({"knows": False, "outcome": "unknown", "evidence": ""})

    # --- dream ---
    def _dream(self, req: Request) -> str:
        return json.dumps({"proposals": []})

    def _dream_judge(self, req: Request) -> str:
        return json.dumps({"decisions": []})
