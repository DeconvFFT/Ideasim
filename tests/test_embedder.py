"""The local transformer embedder, exercised for real on a tiny BERT built inside the test (no download)."""
import json

import numpy as np
import pytest

from ideasim import egress, ssr



def _tiny_model(root, pooling="mean"):
    from transformers import BertConfig, BertModel, BertTokenizerFast
    import torch
    torch.manual_seed(0)
    words = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "i", "would", "buy", "this", "not", "never", "yes", "no",
             "maybe", "price", "too", "high", "love", "it", "hate"]
    snap = root / "models--acme--tiny" / "snapshots" / "abc123def"
    snap.mkdir(parents=True)
    (snap / "vocab.txt").write_text("\n".join(words) + "\n")
    tok = BertTokenizerFast(vocab_file=str(snap / "vocab.txt"), do_lower_case=True)
    tok.save_pretrained(snap)
    BertModel(BertConfig(vocab_size=len(words), hidden_size=16, num_hidden_layers=1, num_attention_heads=2,
                         intermediate_size=32, max_position_embeddings=64)).save_pretrained(snap)
    if pooling == "cls":
        (snap / "1_Pooling").mkdir()
        (snap / "1_Pooling" / "config.json").write_text(json.dumps({"pooling_mode_cls_token": True}))
    return snap


def test_local_model_dir_finds_a_snapshot_and_never_invents_one(tmp_path):
    snap = _tiny_model(tmp_path)
    assert ssr.local_model_dir("acme/tiny", root=tmp_path) == snap
    assert ssr.local_model_dir("acme/missing", root=tmp_path) is None


def test_embeddings_are_unit_norm_deterministic_and_offline(tmp_path):
    snap = _tiny_model(tmp_path)
    texts = ["i would buy this", "no never", "maybe the price is too high"]
    with egress.guard(allow_hosts=set(), allow_exec=set()) as log:
        a = ssr.TransformerEmbedder(snap).embed(texts)
        b = ssr.TransformerEmbedder(snap).embed(texts)
    assert a.shape == (3, 16)
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0, atol=1e-5)
    assert np.array_equal(a, b)
    assert not log.blocked  # loading and encoding tried no network or subprocess at all


def test_pooling_follows_the_model_config(tmp_path):
    mean = ssr.TransformerEmbedder(_tiny_model(tmp_path / "m"))
    cls = ssr.TransformerEmbedder(_tiny_model(tmp_path / "c", pooling="cls"))
    assert mean.pooling == "mean" and cls.pooling == "cls"
    assert "acme/tiny" in mean.name and ":cls" in cls.name
    v_mean, v_cls = mean.embed(["i love it"])[0], cls.embed(["i love it"])[0]
    assert not np.allclose(v_mean, v_cls)


def test_scorer_runs_on_the_transformer_embedder(tmp_path):
    sc = ssr.Scorer(ssr.TransformerEmbedder(_tiny_model(tmp_path)))
    d = sc.distribution("i would buy this")
    assert len(d) == 5 and abs(sum(d) - 1) < 1e-9 and 1.0 <= sc.score("no never") <= 5.0


def test_default_scorer_falls_back_to_hashing_when_the_model_is_not_on_disk(tmp_path):
    import json as _json
    cfg = tmp_path / "scorer.json"
    cfg.write_text(_json.dumps({"model": "acme/missing", "head": "h.npz"}))
    sc = ssr.default_scorer(cfg, models_root=tmp_path)
    assert sc.embedder.name == "hashing-ngram-v1"


def test_default_scorer_loads_the_head_and_refuses_a_head_from_another_model(tmp_path):
    import json as _json
    root = tmp_path / "hf"
    snap = _tiny_model(root)
    emb_name = ssr.TransformerEmbedder(snap).name
    rng = np.random.default_rng(0)
    ssr.LinearHead(rng.normal(size=(16, 5)), np.zeros(5), {"id": "t1", "embedder": emb_name}).save(tmp_path / "h.npz")
    cfg = tmp_path / "scorer.json"
    cfg.write_text(_json.dumps({"model": "acme/tiny", "head": "h.npz"}))
    sc = ssr.default_scorer(cfg, models_root=root)
    assert isinstance(sc, ssr.HeadScorer) and sc.name.endswith("+head:t1")
    d = sc.distribution("i would buy this")
    assert len(d) == 5 and abs(sum(d) - 1) < 1e-9
    ssr.LinearHead(np.zeros((16, 5)), np.zeros(5), {"id": "t2", "embedder": "hf:other/model@x:mean"}).save(tmp_path / "h2.npz")
    cfg.write_text(_json.dumps({"model": "acme/tiny", "head": "h2.npz"}))
    with pytest.raises(ValueError):
        ssr.default_scorer(cfg, models_root=root)


def test_the_shipped_scorer_config_names_an_allowed_model_and_an_existing_head():
    import json as _json
    import sys
    from pathlib import Path
    cfg = _json.loads(ssr.DEFAULT_SCORER.read_text())
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    import fetch_models
    assert cfg["model"] in fetch_models.ALLOWED and cfg["model"] == fetch_models.DEFAULT
    head = ssr.LinearHead.load(ssr.DATA_DIR / cfg["head"])
    assert head.W.shape[1] == 5 and head.meta["model"] == cfg["model"] and head.meta["train_n"] >= 500
