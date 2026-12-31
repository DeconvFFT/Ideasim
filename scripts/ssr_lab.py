"""Scorer lab: merge labelled batches into splits, then compare scoring methods on dev and validation only.

    python scripts/ssr_lab.py merge                 # private/ssr_data/gen/* -> private/ssr_data/{dev,val,sealed}.jsonl
    python scripts/ssr_lab.py sweep [--models a,b]  # dev (5-fold CV for learned heads) + val metrics, appended to log
    python scripts/ssr_lab.py final --config X      # the ONE sealed run for a frozen config (refuses a second time)

Splits are by batch so near-duplicate offers never cross splits. Designed items take the writer's intended level,
dropped if BOTH blind labellers are 2+ away from it (a generation failure). Natural items take the labellers'
rounded mean, dropped if they are 2+ apart (too ambiguous to score against).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from ideasim import ssr, stats  # noqa: E402

DATA = ROOT / "private" / "ssr_data"
GEN = DATA / "gen"
SPLIT = {"dev": [0, 1, 2, 3, 4, 5, 6, 14, 15, 16], "val": [7, 8, 9, 17], "sealed": [10, 11, 12, 13, 18, 19]}
LOG = DATA / "lab_log.jsonl"
EMB = DATA / "emb"


def _jl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def merge() -> None:
    stats_out = {}
    for split, bs in SPLIT.items():
        rows = []
        for b in bs:
            pad = f"{b:02d}"
            texts = _jl(GEN / f"b{pad}.texts.jsonl")
            key = {r["id"]: int(r["level"]) for r in _jl(GEN / f"b{pad}.key.jsonl")}
            labs = {w: {r["id"]: int(r["label"]) for r in _jl(GEN / f"b{pad}.labels.{w}.jsonl")} for w in ("sonnet", "opus")}
            for t in texts:
                i = t["id"]
                ls, lo = labs["sonnet"].get(i), labs["opus"].get(i)
                if ls is None or lo is None:
                    continue
                if i in key:
                    lv, kind = key[i], "designed"
                    keep = not (abs(ls - lv) >= 2 and abs(lo - lv) >= 2)
                else:
                    lv, kind = int(np.floor((ls + lo) / 2 + 0.5)), "natural"
                    keep = abs(ls - lo) < 2
                rows.append({"id": i, "batch": b, "kind": kind, "text": t["text"], "level": lv,
                             "labels": {"sonnet": ls, "opus": lo}, "keep": keep})
        (DATA / f"{split}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        kept = [r for r in rows if r["keep"]]
        agree = [r for r in rows if r["kind"] == "designed"]
        stats_out[split] = {
            "rows": len(rows), "kept": len(kept),
            "per_level": [sum(r["level"] == k for r in kept) for k in range(1, 6)],
            "designed_exact_agree_sonnet": round(np.mean([r["labels"]["sonnet"] == r["level"] for r in agree]), 3) if agree else None,
            "designed_exact_agree_opus": round(np.mean([r["labels"]["opus"] == r["level"] for r in agree]), 3) if agree else None,
            "labeller_pair_exact": round(np.mean([r["labels"]["sonnet"] == r["labels"]["opus"] for r in rows]), 3) if rows else None,
        }
        if split == "sealed":
            stats_out[split] = {"rows": len(rows), "kept": len(kept)}  # no peeking at sealed label structure
    print(json.dumps(stats_out, indent=1))


def load(split: str) -> list[dict]:
    if split == "sealed":
        raise SystemExit("sealed data is read only by `final`")
    return [r for r in _jl(DATA / f"{split}.jsonl") if r["keep"]]


# ---------- embeddings (cached on disk, keyed by model and text hash) ----------

_EMBEDDERS: dict[str, ssr.TransformerEmbedder] = {}
PREFIX = {"intfloat/e5-base-v2": "query: "}


def embedder(mid: str):
    if mid == "hashing":
        return ssr.HashingEmbedder()
    if mid not in _EMBEDDERS:
        d = ssr.local_model_dir(mid)
        if d is None:
            raise SystemExit(f"model not on disk: {mid}")
        _EMBEDDERS[mid] = ssr.TransformerEmbedder(d, prefix=PREFIX.get(mid, ""))
    return _EMBEDDERS[mid]


def embed(mid: str, texts: list[str]) -> np.ndarray:
    EMB.mkdir(parents=True, exist_ok=True)
    f = EMB / (mid.replace("/", "__") + ".npz")
    cache = dict(np.load(f)) if f.exists() else {}
    keys = [hashlib.sha256(t.encode()).hexdigest()[:24] for t in texts]
    todo = [(k, t) for k, t in dict(zip(keys, texts)).items() if k not in cache]
    if todo:
        vs = embedder(mid).embed([t for _, t in todo])
        for (k, _), v in zip(todo, vs):
            cache[k] = np.asarray(v, np.float32)
        np.savez(f, **cache)
    return np.stack([cache[k] for k in keys]).astype(np.float64)


# ---------- methods: each returns a 5-way distribution per row ----------

def _softmax(z, axis=-1):
    z = z - z.max(axis=axis, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=axis, keepdims=True)


def m_anchor(mid, tau, lex_w):
    sc_cache = {}

    def run(train, test):
        if mid not in sc_cache:
            sc_cache[mid] = [embed(mid, a) for a in ssr.ANCHOR_SETS]
        V = embed(mid, [r["text"] for r in test])
        acc = np.zeros((len(test), 5))
        for A in sc_cache[mid]:
            acc += _softmax((V @ A.T) / tau)
        acc /= len(sc_cache[mid])
        return _lex_blend(acc, test, lex_w)
    return run


def m_proto(mid, tau, lex_w):
    def run(train, test):
        X, y = embed(mid, [r["text"] for r in train]), np.array([r["level"] for r in train])
        P = np.stack([X[y == k].mean(0) for k in range(1, 6)])
        P /= np.linalg.norm(P, axis=1, keepdims=True)
        V = embed(mid, [r["text"] for r in test])
        return _lex_blend(_softmax((V @ P.T) / tau), test, lex_w)
    return run


def fit_logreg(X, y, l2, iters=400, lr=0.5):
    """Multinomial logistic regression, full-batch gradient descent with L2 (numpy only, deterministic)."""
    n, d = X.shape
    W, b = np.zeros((d, 5)), np.zeros(5)
    Y = np.eye(5)[y - 1]
    for _ in range(iters):
        P = _softmax(X @ W + b)
        G = P - Y
        W -= lr * (X.T @ G / n + l2 * W)
        b -= lr * G.mean(0)
    return W, b


def m_logreg(mid, l2, lex_w):
    def run(train, test):
        X, y = embed(mid, [r["text"] for r in train]), np.array([r["level"] for r in train])
        W, b = fit_logreg(X, y, l2)
        V = embed(mid, [r["text"] for r in test])
        return _lex_blend(_softmax(V @ W + b), test, lex_w)
    return run


def fit_logreg_adam(X, y, l2, iters=1500, lr=0.02):
    """Converged multinomial logistic regression (Adam, full batch, deterministic)."""
    n, d = X.shape
    W, b = np.zeros((d, 5)), np.zeros(5)
    Y = np.eye(5)[y - 1]
    mW, vW, mb, vb = np.zeros_like(W), np.zeros_like(W), np.zeros(5), np.zeros(5)
    for t in range(1, iters + 1):
        G = _softmax(X @ W + b) - Y
        gW, gb = X.T @ G / n + l2 * W, G.mean(0)
        mW, vW = 0.9 * mW + 0.1 * gW, 0.999 * vW + 0.001 * gW ** 2
        mb, vb = 0.9 * mb + 0.1 * gb, 0.999 * vb + 0.001 * gb ** 2
        W -= lr * (mW / (1 - 0.9 ** t)) / (np.sqrt(vW / (1 - 0.999 ** t)) + 1e-8)
        b -= lr * (mb / (1 - 0.9 ** t)) / (np.sqrt(vb / (1 - 0.999 ** t)) + 1e-8)
    return W, b


def m_logreg2(mids, l2):
    mids = [mids] if isinstance(mids, str) else list(mids)

    def feats(rows):
        return np.concatenate([embed(m, [r["text"] for r in rows]) for m in mids], axis=1)

    def run(train, test):
        W, b = fit_logreg_adam(feats(train), np.array([r["level"] for r in train]), l2)
        return _softmax(feats(test) @ W + b)
    return run


def fit_ordinal(X, y, l2, iters=1500, lr=0.02):
    """Cumulative-logit ordinal regression: P(y <= k) = sigmoid(theta_k - x.w), theta increasing."""
    n, d = X.shape
    w = np.zeros(d)
    raw = np.array([-1.5, -0.5, 0.5, 1.5])  # theta = cumsum of softplus increments keeps them ordered
    params = [w, raw]
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    for t in range(1, iters + 1):
        theta = np.concatenate([[raw[0]], raw[0] + np.cumsum(np.log1p(np.exp(raw[1:])))])
        eta = X @ w
        F = 1 / (1 + np.exp(-(theta[None, :] - eta[:, None])))  # n x 4
        Fp = np.concatenate([np.zeros((n, 1)), F, np.ones((n, 1))], axis=1)
        P = np.clip(Fp[np.arange(n), y] - Fp[np.arange(n), y - 1], 1e-9, None)
        dF = F * (1 - F)
        dFp = np.concatenate([np.zeros((n, 1)), dF, np.zeros((n, 1))], axis=1)
        up, lo = dFp[np.arange(n), y], dFp[np.arange(n), y - 1]
        g_eta = (up - lo) / P  # d(-logP)/d(eta) = (dF_up - dF_lo)/P with sign from F(theta - eta)
        gw = X.T @ g_eta / n + l2 * w
        gth = np.zeros(4)
        for k in range(4):
            gth[k] = (-(dF[:, k] * ((y - 1) == k + 0)) / P + 0).sum() / n  # placeholder overwritten below
        # exact gradient wrt theta_k: -(1[y==k+1]*dF_k - 1[y==k+2]*dF_k)/P
        gth = np.array([(-(dF[:, k] * (y == k + 1)) + (dF[:, k] * (y == k + 2))).__truediv__(P).sum() / n for k in range(4)])
        J = np.zeros((4, 4))  # d theta / d raw
        J[:, 0] = 1
        sp = 1 / (1 + np.exp(-raw[1:]))
        for k in range(1, 4):
            J[k:, k] = sp[k - 1]
        graw = J.T @ gth
        for i, (p, g) in enumerate(zip(params, (gw, graw))):
            m[i] = 0.9 * m[i] + 0.1 * g
            v[i] = 0.999 * v[i] + 0.001 * g ** 2
            p -= lr * (m[i] / (1 - 0.9 ** t)) / (np.sqrt(v[i] / (1 - 0.999 ** t)) + 1e-8)
    theta = np.concatenate([[raw[0]], raw[0] + np.cumsum(np.log1p(np.exp(raw[1:])))])
    return w, theta


def m_ordinal(mid, l2):
    def run(train, test):
        X, y = embed(mid, [r["text"] for r in train]), np.array([r["level"] for r in train])
        w, theta = fit_ordinal(X, y, l2)
        V = embed(mid, [r["text"] for r in test])
        F = 1 / (1 + np.exp(-(theta[None, :] - (V @ w)[:, None])))
        Fp = np.concatenate([np.zeros((len(test), 1)), F, np.ones((len(test), 1))], axis=1)
        return np.clip(np.diff(Fp, axis=1), 1e-9, None) / np.clip(np.diff(Fp, axis=1), 1e-9, None).sum(1, keepdims=True)
    return run


def m_ensemble(*runs):
    def run(train, test):
        return np.mean([r(train, test) for r in runs], axis=0)
    return run


def _lex_blend(acc, rows, w):
    if not w:
        return acc
    out = acc.copy()
    for i, r in enumerate(rows):
        hits = ssr.lexicon_levels(r["text"])
        if hits:
            lex = np.bincount(np.array(hits) - 1, minlength=5).astype(float)
            lex = 0.9 * lex / lex.sum() + 0.02
            out[i] = (1 - w) * acc[i] + w * lex / lex.sum()
    return out


# ---------- metrics ----------

def metrics(dist: np.ndarray, rows: list[dict]) -> dict:
    y = np.array([r["level"] for r in rows], float)
    s = dist @ np.arange(1, 6)
    means = [float(s[y == k].mean()) for k in range(1, 6) if (y == k).any()]
    rho = float(stats.spearman(y, s))
    rng = np.random.default_rng(0)
    boots = []
    for _ in range(400):
        i = rng.integers(0, len(y), len(y))
        boots.append(stats.spearman(y[i], s[i]))
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return {"spearman": round(rho, 4), "ci": [round(float(lo), 4), round(float(hi), 4)],
            "rising": bool(all(b > a for a, b in zip(means, means[1:]))), "means": [round(m, 3) for m in means],
            "mae": round(float(np.mean(np.abs(s - y))), 4), "n": len(rows),
            "passes_bar": bool(rho >= 0.75 and all(b > a for a, b in zip(means, means[1:])))}


def evaluate(method, dev, val, folds=5):
    """Dev: 5-fold CV by batch (learned heads never see the fold's batches). Val: train on all dev, score val."""
    batches = sorted({r["batch"] for r in dev})
    dist = np.zeros((len(dev), 5))
    for f in range(folds):
        hold = set(batches[f::folds])
        tr = [r for r in dev if r["batch"] not in hold]
        idx = [i for i, r in enumerate(dev) if r["batch"] in hold]
        dist[idx] = method(tr, [dev[i] for i in idx])
    return metrics(dist, dev), metrics(method(dev, val), val)


def configs(models):
    out = {}
    for m in models:
        for tau in (0.01, 0.02, 0.05):
            for w in (0.0, 0.5):
                out[f"anchor|{m}|tau={tau}|lex={w}"] = m_anchor(m, tau, w)
        if m == "hashing":
            continue
        for tau in (0.02, 0.05):
            out[f"proto|{m}|tau={tau}|lex=0.0"] = m_proto(m, tau, 0.0)
        for l2 in (1e-3, 1e-2):
            for w in (0.0, 0.3):
                out[f"logreg|{m}|l2={l2}|lex={w}"] = m_logreg(m, l2, w)
    return out


MX, BL, E5, MB = ("mixedbread-ai/mxbai-embed-large-v1", "BAAI/bge-large-en-v1.5", "intfloat/e5-base-v2",
                  "Alibaba-NLP/gte-modernbert-base")


def configs2():
    out = {}
    for l2 in (1e-4, 1e-3, 1e-2):
        out[f"logreg2|{MX}|l2={l2}"] = m_logreg2(MX, l2)
    for l2 in (1e-4, 1e-3, 1e-2):
        out[f"ordinal|{MX}|l2={l2}"] = m_ordinal(MX, l2)
    for tau in (0.005, 0.01, 0.02):
        out[f"proto|{MX}|tau={tau}"] = m_proto(MX, tau, 0.0)
    out[f"logreg2|{MX}+{BL}|l2=1e-3"] = m_logreg2([MX, BL], 1e-3)
    out[f"ensemble|proto {MX}+{BL}+{E5}|tau=0.02"] = m_ensemble(m_proto(MX, 0.02, 0), m_proto(BL, 0.02, 0), m_proto(E5, 0.02, 0))
    return out


def sweep(models: list[str], cfgs=None) -> None:
    dev, val = load("dev"), load("val")
    print(f"dev {len(dev)}  val {len(val)}")
    res = []
    for name, meth in (cfgs if cfgs is not None else configs(models)).items():
        d, v = evaluate(meth, dev, val)
        res.append((name, d, v))
        with LOG.open("a") as fh:
            fh.write(json.dumps({"config": name, "dev": d, "val": v}) + "\n")
        print(f"{name:55s} dev {d['spearman']:.3f} {'R' if d['rising'] else '-'}  val {v['spearman']:.3f} "
              f"[{v['ci'][0]:.2f},{v['ci'][1]:.2f}] {'R' if v['rising'] else '-'} mae {v['mae']:.2f}", flush=True)
    res.sort(key=lambda t: -t[2]["spearman"])
    print("\nTOP by val:")
    for name, d, v in res[:8]:
        print(f"  {name:55s} dev {d['spearman']:.3f}  val {v['spearman']:.3f}  means {v['means']}")


FROZEN = {"id": "mxbai-logreg-l2e-4-v1", "model": MX, "l2": 1e-4, "iters": 1500, "lr": 0.02}
LEDGER = DATA / "final_ledger.json"


def final(force_reason: str | None = None) -> None:
    """Fit the frozen config on dev+val, ship it, then score the sealed set ONCE and the pre-committed blind bar.
    A second sealed run is refused unless a reason is given; every run is appended to the ledger."""
    import datetime
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    if ledger and not force_reason:
        raise SystemExit(f"sealed set already scored ({len(ledger)} time(s)); rerun only with --force-reason")
    train = load("dev") + load("val")
    X, y = embed(FROZEN["model"], [r["text"] for r in train]), np.array([r["level"] for r in train])
    W, b = fit_logreg_adam(X, y, FROZEN["l2"], FROZEN["iters"], FROZEN["lr"])
    emb = embedder(FROZEN["model"])
    data_hash = hashlib.sha256("".join(r["id"] + r["text"] + str(r["level"]) for r in train).encode()).hexdigest()
    out_dir = ROOT / "src" / "ideasim" / "data"
    out_dir.mkdir(exist_ok=True)
    head_file = f"ssr_head-{FROZEN['id']}.npz"
    meta = {**FROZEN, "embedder": emb.name, "train_n": len(train), "train_sha256": data_hash,
            "train_source": "agent-written labelled answers: 14 designed batches (Haiku writer, intended level) and "
                            "6 natural batches (Haiku as persona), each labelled blind by Sonnet and Opus; splits by batch",
            "selected_on": "dev 5-fold CV + validation (scripts/ssr_lab.py, private/ssr_data/lab_log.jsonl)"}
    ssr.LinearHead(W, b, meta).save(out_dir / head_file)
    (out_dir / "scorer.json").write_text(json.dumps({"model": FROZEN["model"], "head": head_file,
                                                     "lexicon_weight": 0.0}, indent=1) + "\n")
    sc = ssr.default_scorer(out_dir / "scorer.json")
    sealed = [r for r in _jl(DATA / "sealed.jsonl") if r["keep"]]
    sealed_file = DATA / "sealed_kept.jsonl"
    sealed_file.write_text("".join(json.dumps({"level": r["level"], "text": r["text"]}) + "\n" for r in sealed))
    res = {"when": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "config": FROZEN,
           "scorer": sc.name, "sealed": ssr.qualify(sc, sealed_file), "blind": ssr.qualify(sc),
           "sealed_by_kind": {k: ssr.qualify(sc, _write_kind(sealed, k)) for k in ("designed", "natural")},
           "force_reason": force_reason}
    ledger.append(res)
    LEDGER.write_text(json.dumps(ledger, indent=1))
    print(json.dumps(res, indent=1))


def _write_kind(rows, kind):
    f = DATA / f"sealed_{kind}.jsonl"
    f.write_text("".join(json.dumps({"level": r["level"], "text": r["text"]}) + "\n" for r in rows if r["kind"] == kind))
    return f


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["merge", "sweep", "sweep2", "final"])
    ap.add_argument("--force-reason")
    ap.add_argument("--models", default="hashing,sentence-transformers/all-MiniLM-L6-v2")
    a = ap.parse_args(argv)
    if a.cmd == "merge":
        merge()
    elif a.cmd == "final":
        final(a.force_reason)
    elif a.cmd == "sweep2":
        sweep([], configs2())
    else:
        sweep(a.models.split(","))


if __name__ == "__main__":
    main()
