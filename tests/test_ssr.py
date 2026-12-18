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


# Held-out graded statements (written before tuning; not anchors, not MockSim templates).
GRADED = [
    (1, "There is zero chance I would pay for something like this."),
    (1, "Not for me at all, I'd never buy it."),
    (1, "Absolutely not, this has no value to me whatsoever."),
    (2, "I probably wouldn't bother buying it."),
    (2, "Doubtful. It doesn't seem worth the money to me."),
    (2, "I lean towards no; I can't see myself paying."),
    (3, "Hard to say, I might or might not try it."),
    (3, "I'm on the fence about paying for this."),
    (3, "Possibly, depending on details I don't know yet."),
    (4, "I'd most likely buy it, it seems worth the money."),
    (4, "Probably, yes. It looks handy and I'd likely pay."),
    (4, "I lean towards yes; I can see myself paying for it."),
    (5, "I'd buy this immediately, I need it."),
    (5, "Absolutely yes, I'd pay for this today."),
    (5, "Sign me up right now, this is exactly what I want."),
]


def test_scores_are_monotone_on_held_out_graded_statements():
    from ideasim.stats import spearman
    s = ssr.Scorer()
    levels = [l for l, _ in GRADED]
    scores = [s.score(t) for _, t in GRADED]
    assert spearman(levels, scores) >= 0.85
    means = [np.mean([sc for (l, _), sc in zip(GRADED, scores) if l == k]) for k in range(1, 6)]
    assert all(a < b for a, b in zip(means, means[1:])), means


def test_scores_use_most_of_the_scale():
    s = ssr.Scorer()
    lo = np.mean([s.score(t) for l, t in GRADED if l == 1])
    hi = np.mean([s.score(t) for l, t in GRADED if l == 5])
    assert hi - lo >= 2.0
