import numpy as np
import pytest

from ideasim import ssr


def test_embedder_is_deterministic_and_unit_norm():
    e = ssr.HashingEmbedder()
    a = e.embed(["I would definitely buy this"])
    b = e.embed(["I would definitely buy this"])
    assert np.array_equal(a, b)
    assert np.linalg.norm(a[0]) == pytest.approx(1.0)


def test_similar_texts_are_closer_than_unrelated_ones():
    e = ssr.HashingEmbedder()
    v = e.embed(["I would definitely buy this product", "I would certainly buy this product",
                 "The weather in Lisbon is mild in March"])
    assert v[0] @ v[1] > v[0] @ v[2] + 0.2


def test_negation_is_distinguished():
    e = ssr.HashingEmbedder()
    v = e.embed(["I am interested in buying it", "I am not interested in buying it"])
    assert v[0] @ v[1] < 0.9


def test_distribution_sums_to_one_over_five_points():
    s = ssr.Scorer()
    d = s.distribution("I'd probably buy it if the price is right")
    assert len(d) == 5 and sum(d) == pytest.approx(1.0) and all(p >= 0 for p in d)


@pytest.mark.parametrize("pos,neg", [
    ("I would definitely buy this, it solves a real problem for me and I'd pay today.",
     "I would definitely not buy this. It's useless to me and I would never pay for it."),
    ("Very likely to purchase. This is exactly what I need.",
     "Very unlikely to purchase. I have no need for this at all."),
    ("Yes, I'd sign up and pay for it.", "No. I wouldn't pay for this."),
])
def test_positive_answers_score_above_negative_ones(pos, neg):
    s = ssr.Scorer()
    assert s.score(pos) > s.score(neg) + 0.3


def test_scores_are_on_the_one_to_five_scale():
    s = ssr.Scorer()
    for t in ["", "maybe", "definitely yes", "absolutely not"]:
        assert 1.0 <= s.score(t) <= 5.0


def test_anchor_sets_are_averaged():
    s = ssr.Scorer()
    assert len(s.anchor_sets) >= 3 and all(len(a) == 5 for a in s.anchor_sets)
