"""Semantic Similarity Rating (SSR): map a free-text answer to a 5-point purchase-intent distribution.

Each answer is embedded locally and compared with anchor statements for each Likert point; similarities become a
probability distribution (p_i proportional to sim_i - min sim + eps), averaged over several anchor sets. No LLM, no
network. Anchors are written for this project.

Embedders:
- HashingEmbedder (default): hashed word unigrams, bigrams and character trigrams, with a negation scope marker.
  Real, deterministic, needs no download. Lexical, so lower fidelity than a neural sentence embedder; reports say so.
- SentenceTransformerEmbedder: optional, only from a model directory already on disk (HF offline is enforced).
"""
from __future__ import annotations

import hashlib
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


class SentenceTransformerEmbedder:  # pragma: no cover - needs a local model directory
    def __init__(self, model_dir: str):
        import os
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_dir, local_files_only=True)
        self.name = f"st:{os.path.basename(model_dir.rstrip('/'))}"

    def embed(self, texts):
        return np.asarray(self.model.encode(list(texts), normalize_embeddings=True))


class Scorer:
    def __init__(self, embedder=None, anchor_sets: list[list[str]] | None = None, eps: float = 0.01):
        self.embedder = embedder or HashingEmbedder()
        self.anchor_sets = anchor_sets or ANCHOR_SETS
        self.eps = eps
        self._anchors = [self.embedder.embed(a) for a in self.anchor_sets]

    def distribution(self, text: str) -> list[float]:
        v = self.embedder.embed([text])[0]
        acc = np.zeros(5)
        for A in self._anchors:
            sims = A @ v
            p = sims - sims.min() + self.eps
            acc += p / p.sum()
        acc /= len(self._anchors)
        return [float(x) for x in acc]

    def score(self, text: str) -> float:
        d = self.distribution(text)
        return float(sum((i + 1) * p for i, p in enumerate(d)))
