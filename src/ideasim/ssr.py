"""Semantic Similarity Rating (SSR): map a free-text answer to a 5-point purchase-intent distribution.

Each answer is embedded locally and compared with anchor statements for each Likert point; similarities become a
probability distribution (p_i proportional to sim_i - min sim + eps), averaged over several anchor sets. No LLM, no
network. Anchors are written for this project.

Embedders:
- HashingEmbedder (default): hashed word unigrams, bigrams and character trigrams, with a negation scope marker.
  Real, deterministic, needs no download. Lexical, so lower fidelity than a neural sentence embedder; reports say so.
- TransformerEmbedder: a local transformers model from a directory already on disk (offline is enforced).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

import numpy as np

NEGATORS = {"not", "no", "never", "nothing", "none", "neither", "nor", "cannot", "without", "hardly",
            "don't", "dont", "won't", "wont", "wouldn't", "wouldnt", "can't", "cant", "isn't", "isnt",
            "doesn't", "doesnt", "didn't", "didnt", "shouldn't", "aren't", "unlikely"}
SCOPE_BREAK = {".", ",", ";", "!", "?", "but", "however", "although"}

ANCHOR_SETS: list[list[str]] = [
    [
        "I would definitely not buy this. I have no need for it and would never pay for it.",
        "I probably would not buy this. It does not seem worth paying for.",
        "I might or might not buy this. I am unsure whether it is worth it.",
        "I would probably buy this. It looks useful and worth paying for.",
        "I would definitely buy this. It is exactly what I need and I would pay for it today.",
    ],
    [
        "Very unlikely to purchase. This is useless to me.",
        "Unlikely to purchase. I do not see enough value.",
        "Neutral. I could go either way on purchasing it.",
        "Likely to purchase. I see real value here.",
        "Very likely to purchase. I want this now.",
    ],
    [
        "No. I wouldn't pay for this or sign up.",
        "Probably not. I doubt I would sign up or pay.",
        "Maybe. I'd need to know more before I sign up or pay.",
        "Probably yes. I'd likely sign up and pay for it.",
        "Yes, absolutely. I'd sign up and pay for it right away.",
    ],
]


ANCHOR_SETS += [
    [
        "Never. I would refuse to spend any money on this; it is a waste.",
        "I doubt it. Probably not worth the money, so likely no.",
        "Undecided. It depends; perhaps, perhaps not, I need to learn more.",
        "I think I would buy it; it seems worth it and likely useful.",
        "Definitely yes, I want it now and would pay without hesitation.",
    ],
    [
        "Not interested at all. Completely useless; I won't buy it.",
        "Not convinced. I'd most likely skip it.",
        "Neutral, unsure. Could go either way depending on the price.",
        "Good chance I'd buy it. Probably a yes.",
        "Absolutely. Take my money, I need this today.",
    ],
]

# Intent lexicon (v1): hedges and intensifiers mapped to Likert points, longest phrase first. Blended with SSR to
# make up for a lexical embedder's weak grip on "probably" vs "definitely". Tuned on a dev set; checked on a blind
# set written by a separate agent (tests/data/ssr_blind.jsonl).
LEXICON: dict[int, list[str]] = {
    5: ["definitely yes", "definitely buying", "definitely buy", "absolutely yes", "absolutely", "take my money",
        "without hesitation", "right now", "right away", "today", "need this", "need it", "exactly what", "perfect",
        "want it", "want this", "100%"],
    4: ["probably yes", "probably a yes", "probably buy", "probably would", "likely yes", "likely useful",
        "i think i would", "good chance", "seems worth", "worth it", "would pay", "would buy", "i'd buy", "i'd pay",
        "likely get", "real value", "useful", "i'd likely"],
    3: ["maybe", "perhaps", "undecided", "unsure", "not sure", "depends", "either way", "neutral", "50/50",
        "learn more", "know more", "might or might not"],
    2: ["probably not", "unlikely", "doubt", "not convinced", "skip", "don't think", "not worth", "not really",
        "isn't there", "not enough value"],
    1: ["definitely not", "absolutely not", "never", "no way", "refuse", "useless", "waste", "not interested",
        "hard no", "no need", "wouldn't pay", "won't buy"],
}
_PHRASES = sorted(((p, l) for l, ps in LEXICON.items() for p in ps), key=lambda x: -len(x[0]))


def lexicon_levels(text: str) -> list[int]:
    t = " " + re.sub(r"\s+", " ", text.lower().replace("\u2019", "'")) + " "
    hits = []
    for p, l in _PHRASES:
        i = t.find(p)
        while i >= 0:
            if l >= 4 and _negated(t[:i]):
                l2 = 6 - l  # "no chance I would pay" reads as a no
            else:
                l2 = l
            hits.append(l2)
            t = t[:i] + "#" * len(p) + t[i + len(p):]
            i = t.find(p)
    return hits


_NEG_SCOPE = re.compile(r"(?:\b(?:no|not|never|zero|nothing|without|nobody|none)\b|n't)\W+(?:\w+\W+){0,3}$")


def _negated(prefix: str) -> bool:
    """True when a negator sits within the three words before a phrase, inside the same clause."""
    clause = re.split(r"[.;!?,]|\bbut\b", prefix)[-1]
    return bool(_NEG_SCOPE.search(clause))


def _tokens(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9]+(?:'[a-z]+)?|[.,;!?]", text.lower())
    out, scope = [], 0
    for t in raw:
        if t in SCOPE_BREAK:
            scope = 0
            continue
        if t in NEGATORS or t.endswith("n't"):
            out.append("NEG")
            scope = 3
            continue
        out.append(("NOT_" + t) if scope > 0 else t)
        scope = max(0, scope - 1)
    return out


class HashingEmbedder:
    name = "hashing-ngram-v1"

    def __init__(self, dim: int = 4096):
        self.dim = dim

    def _idx(self, feat: str) -> tuple[int, float]:
        h = hashlib.blake2b(feat.encode(), digest_size=8).digest()
        n = int.from_bytes(h, "little")
        return n % self.dim, (1.0 if (n >> 63) & 1 else -1.0)

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim)
        toks = _tokens(text)
        feats: list[tuple[str, float]] = [("w:" + t, 1.0) for t in toks]
        feats += [("b:" + a + "_" + b, 1.0) for a, b in zip(toks, toks[1:])]
        for t in toks:
            w = f"<{t}>"
            feats += [("c:" + w[i:i + 3], 0.25) for i in range(len(w) - 2)]
        for f, wt in feats:
            i, s = self._idx(f)
            v[i] += s * wt
        n = np.linalg.norm(v)
        return v / n if n > 0 else v

    def embed(self, texts: list[str]) -> np.ndarray:
        return np.stack([self._vec(t) for t in texts]) if texts else np.zeros((0, self.dim))


MODELS_DIR = Path(__file__).resolve().parent.parent.parent / "models" / "hf"


def local_model_dir(model_id: str, root: Path = MODELS_DIR) -> Path | None:
    """Path of a model snapshot already on disk (Hugging Face cache layout), or None. Never downloads."""
    snaps = Path(root) / ("models--" + model_id.replace("/", "--")) / "snapshots"
    found = sorted(p for p in snaps.glob("*") if (p / "config.json").exists()) if snaps.exists() else []
    return found[-1] if found else None


class TransformerEmbedder:
    """Local sentence embeddings with `transformers` + torch, read from a model directory already on disk.

    Offline by construction: HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE are set and every load uses local_files_only, so
    a run can never download a model (the egress guard would also block it). Pooling follows the model's own
    sentence-transformers config (mean or CLS), embeddings are L2-normalised and rounded to float32 so repeated runs
    give the same numbers."""

    def __init__(self, model_dir: str | Path, prefix: str = "", max_length: int = 256, batch_size: int = 32):
        import os
        for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
            os.environ[k] = "1"
        import torch
        from transformers import AutoModel, AutoTokenizer
        self._torch = torch
        d = Path(model_dir)
        self.tok = AutoTokenizer.from_pretrained(d, local_files_only=True)
        self.model = AutoModel.from_pretrained(d, local_files_only=True).eval()
        pool = d / "1_Pooling" / "config.json"
        cfg = json.loads(pool.read_text()) if pool.exists() else {}
        self.pooling = "cls" if cfg.get("pooling_mode_cls_token") else "mean"
        self.prefix, self.max_length, self.batch_size = prefix, max_length, batch_size
        repo = d.parent.parent.name.removeprefix("models--").replace("--", "/")
        self.name = f"hf:{repo}@{d.name[:8]}:{self.pooling}" + (f":prefix={prefix.strip()}" if prefix else "")
        self._cache: dict[str, np.ndarray] = {}

    def _encode(self, texts: list[str]) -> np.ndarray:
        torch = self._torch
        out = []
        with torch.inference_mode():
            for i in range(0, len(texts), self.batch_size):
                chunk = [self.prefix + t for t in texts[i:i + self.batch_size]]
                enc = self.tok(chunk, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt")
                h = self.model(**enc).last_hidden_state
                if self.pooling == "cls":
                    v = h[:, 0]
                else:
                    m = enc["attention_mask"].unsqueeze(-1).to(h.dtype)
                    v = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
                v = torch.nn.functional.normalize(v, dim=-1)
                out.append(v.float().numpy())
        return np.concatenate(out).astype(np.float32) if out else np.zeros((0, 1), np.float32)

    def warm(self, texts) -> None:
        """Embed many texts in batches up front, so per-answer scoring hits the cache."""
        self.embed(list(texts))

    def embed(self, texts):
        texts = list(texts)
        if not texts:
            return np.zeros((0, 1))
        todo = [t for t in dict.fromkeys(texts) if t not in self._cache]
        if todo:
            for t, v in zip(todo, self._encode(todo)):
                self._cache[t] = v
        return np.stack([self._cache[t] for t in texts]).astype(np.float64)


class Scorer:
    """Softmax over anchor similarities (temperature tau), averaged over anchor sets, blended with the intent lexicon
    (weight lexicon_weight) when the answer contains lexicon phrases. lexicon_weight=0 gives plain SSR."""

    def __init__(self, embedder=None, anchor_sets: list[list[str]] | None = None, tau: float = 0.02,
                 lexicon_weight: float = 0.5):
        self.embedder = embedder or HashingEmbedder()
        self.anchor_sets = anchor_sets or ANCHOR_SETS
        self.tau = tau
        self.lexicon_weight = lexicon_weight
        self._anchors = [self.embedder.embed(a) for a in self.anchor_sets]
        self.name = self.embedder.name + (f"+intent-lexicon-v1(w={lexicon_weight})" if lexicon_weight else "")

    def distribution(self, text: str) -> list[float]:
        v = self.embedder.embed([text])[0]
        acc = np.zeros(5)
        for A in self._anchors:
            sims = A @ v
            e = np.exp((sims - sims.max()) / self.tau)
            acc += e / e.sum()
        acc /= len(self._anchors)
        hits = lexicon_levels(text) if self.lexicon_weight else []
        if hits:
            lex = np.bincount(np.array(hits) - 1, minlength=5).astype(float)
            lex = 0.9 * lex / lex.sum() + 0.02
            acc = (1 - self.lexicon_weight) * acc + self.lexicon_weight * lex / lex.sum()
        return [float(x) for x in acc]

    def score(self, text: str) -> float:
        d = self.distribution(text)
        return float(sum((i + 1) * p for i, p in enumerate(d)))

    def warm(self, texts) -> None:
        if hasattr(self.embedder, "warm"):
            self.embedder.warm(texts)


class LinearHead:
    """A multinomial logistic head over sentence embeddings: P(level | text) = softmax(v @ W + b).

    Trained offline by scripts/ssr_lab.py on labelled answers written by independent agents (never on the blind or
    sealed sets). The .npz file carries its provenance: the embedding model and snapshot it was fit on, the training
    data hash and size, and its validation metrics. It refuses to load against a different embedding model."""

    def __init__(self, W: np.ndarray, b: np.ndarray, meta: dict):
        self.W, self.b, self.meta = np.asarray(W, float), np.asarray(b, float), dict(meta)

    @classmethod
    def load(cls, path: Path) -> "LinearHead":
        z = np.load(path, allow_pickle=False)
        return cls(z["W"], z["b"], json.loads(str(z["meta"])))

    def save(self, path: Path) -> None:
        np.savez(path, W=self.W, b=self.b, meta=np.array(json.dumps(self.meta, sort_keys=True)))

    def probs(self, v: np.ndarray) -> np.ndarray:
        z = v @ self.W + self.b
        e = np.exp(z - z.max())
        return e / e.sum()


class HeadScorer(Scorer):
    """Scorer whose distribution comes from a trained LinearHead instead of anchor similarities."""

    def __init__(self, embedder, head: LinearHead, lexicon_weight: float = 0.0):
        if head.meta.get("embedder") and head.meta["embedder"] != embedder.name:
            raise ValueError(f"head was fit on {head.meta['embedder']}, not {embedder.name}")
        self.embedder, self.head, self.lexicon_weight = embedder, head, lexicon_weight
        self.anchor_sets, self.tau, self._anchors = [], None, []
        self.name = (f"{embedder.name}+head:{head.meta.get('id', 'unnamed')}"
                     + (f"+intent-lexicon-v1(w={lexicon_weight})" if lexicon_weight else ""))

    def distribution(self, text: str) -> list[float]:
        acc = self.head.probs(self.embedder.embed([text])[0])
        hits = lexicon_levels(text) if self.lexicon_weight else []
        if hits:
            lex = np.bincount(np.array(hits) - 1, minlength=5).astype(float)
            lex = 0.9 * lex / lex.sum() + 0.02
            acc = (1 - self.lexicon_weight) * acc + self.lexicon_weight * lex / lex.sum()
        return [float(x) for x in acc]


DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_SCORER = DATA_DIR / "scorer.json"  # which model + head the product uses; written by scripts/ssr_lab.py
_LOADED: dict[str, Scorer] = {}


def default_scorer(config: Path = DEFAULT_SCORER, models_root: Path = MODELS_DIR) -> Scorer:
    """The product scorer: the selected local model plus its head when that model is on disk, else the hashing
    scorer (which the qualification gate flags). Loaded once per process."""
    if not Path(config).exists():
        return Scorer()
    cfg = json.loads(Path(config).read_text())
    d = local_model_dir(cfg["model"], root=models_root)
    if d is None:
        return Scorer()
    key = f"{d}|{cfg.get('head')}|{cfg.get('lexicon_weight', 0.0)}"
    if key not in _LOADED:
        emb = TransformerEmbedder(d, prefix=cfg.get("prefix", ""))
        if cfg.get("head"):
            _LOADED[key] = HeadScorer(emb, LinearHead.load(Path(config).parent / cfg["head"]),
                                      lexicon_weight=cfg.get("lexicon_weight", 0.0))
        else:
            _LOADED[key] = Scorer(emb, tau=cfg.get("tau", 0.02), lexicon_weight=cfg.get("lexicon_weight", 0.0))
    return _LOADED[key]


QUALIFY_BAR = {"spearman": 0.75, "increasing_means": True}
DEFAULT_BLIND = Path(__file__).resolve().parent.parent.parent / "tests" / "data" / "ssr_blind.jsonl"


def qualify(scorer, blind_path: Path = DEFAULT_BLIND) -> dict:
    """Score a held-out, independently written labelled set. The bar was fixed before the set was first scored
    and is never tuned on it: Spearman >= 0.75 with the labels, and mean score rising strictly with the level."""
    from . import stats
    rows = [json.loads(l) for l in Path(blind_path).read_text().splitlines() if l.strip()]
    levels = [int(r["level"]) for r in rows]
    if hasattr(scorer, "warm"):
        scorer.warm([r["text"] for r in rows])
    scores = [float(scorer.score(r["text"])) for r in rows]
    rho = float(stats.spearman(levels, scores))
    if rho != rho:  # NaN: a constant scorer does not rank at all
        rho = 0.0
    means = [float(np.mean([s for l, s in zip(levels, scores) if l == k])) for k in sorted(set(levels))]
    rising = all(b > a for a, b in zip(means, means[1:]))
    return {"passed": bool(rho >= QUALIFY_BAR["spearman"] and rising), "spearman": round(rho, 4),
            "level_means": [round(m, 4) for m in means], "n": len(rows), "bar": dict(QUALIFY_BAR),
            "scorer": getattr(scorer, "name", type(scorer).__name__)}
