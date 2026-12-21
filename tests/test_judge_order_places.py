"""The judge's order check (judge.order_reasons) on reports of two to four offers: a true sentence about one pair, a
second place, a near miss or an unsettled gap must not cost the owner the report.

An independent review found true sentences that the first version of the check blocked. PAIRS are the reviewer's ways to
say "X is ahead of Y", tried here on every pair of offers, and REVIEWED_* the reviewer's other true sentences that were
blocked. TRUE_* and FALSE_* were written, and their file hashed, before any rule changed: the first version blocked 53
of the 136 true ones and missed 6 of the 57 false ones, the new one 0 and 2 at its first look. One person wrote those
sentences and the rules, so read these rates as optimistic. KNOWN_WORDS came last, to attack the new rules: true
sentences made of words the check knows, or limited by the sentence beside them."""
import itertools
import re
import time

import pytest

from ideasim import judge
from test_judge_order import CAVEAT, THREE, TWO, Writer, _reasons, _report, _run


def _ranked(names, means):
    """A report with these offers, best first, and every gap clear."""
    arms = {k: (m, [m - 0.1, m + 0.1]) for k, m in zip(names, means)}
    gaps = {(a, b): (arms[a][0] - arms[b][0], [arms[a][0] - arms[b][0] - 0.1, arms[a][0] - arms[b][0] + 0.1])
            for a, b in itertools.combinations(names, 2)}
    return _report(arms, gaps)


CLEAR = _ranked(["Basic plan", "Pro plan", "Concierge"], [3.9, 3.0, 2.1])
FOUR = _ranked(["self-serve", "team", "agency", "done-for-you"], [3.9, 3.3, 2.7, 2.1])
LOW_PAIR = _report({"Basic plan": (3.9, [3.8, 4.0]), "Pro plan": (2.2, [2.1, 2.3]), "Concierge": (2.1, [2.0, 2.2])},
                   {("Basic plan", "Pro plan"): (1.7, [1.5, 1.9]), ("Basic plan", "Concierge"): (1.8, [1.6, 2.0]),
                    ("Pro plan", "Concierge"): (0.1, [-0.1, 0.3])})

PAIRS = """\
X came out ahead of Y
X came out on top of Y
X beat Y
X beats Y by 0.70 points
X leads Y
X led Y by 0.7
X scored higher than Y
X scored 0.70 higher than Y
X ranks above Y
X ranked ahead of Y
X was ahead of Y
X is ahead of Y by 0.7
X finished ahead of Y
X placed ahead of Y
X was stronger than Y
X was the stronger offer compared with Y
X was preferred to Y
X was preferred over Y
Personas preferred X to Y
Personas preferred X over Y
Personas favoured X over Y
Personas liked X more than Y
Personas liked X better than Y
X outperformed Y
X outscored Y
X topped Y
X edged out Y
X has an advantage over Y
X holds a clear lead over Y
X had the edge over Y
X took the lead over Y
X had the upper hand over Y
X won against Y
X won over Y
X wins over Y
X wins against Y
X did better than Y
X had a higher mean than Y
X had higher intent than Y
X drew more interest than Y
X drew stronger interest than Y
X had a better score than Y
X had the better score of the two, against Y
Between X and Y, X scored higher
Between X and Y, X came out ahead
Between X and Y, X was the winner
Between X and Y, X was the stronger
Between X and Y, X won
Of X and Y, X scored higher
X, not Y, came out ahead
X clearly beats Y
X is clearly ahead of Y
X is well ahead of Y
X was more popular than Y
X was more appealing than Y
X looks more promising than Y
X is a better bet than Y
X is a better choice than Y
X is the better choice over Y
X is the better pick than Y
Y scored lower than X
Y trails X
Y trailed X by 0.7
Y came in behind X
Y was beaten by X
Y lost to X
Y was behind X
Y fell behind X
Y ranked below X
Y is weaker than X
Y did worse than X
Y was less appealing than X
Y scored 0.7 below X
Y did not beat X
Y did not score as high as X
Y was outperformed by X
X was a clear winner over Y
X was the clear winner over Y
X was the winner over Y
X is the favourite over Y
X was favoured over Y
X, then Y
X was followed by Y
X comes before Y
Compared with Y, X scored higher
Compared to Y, X was stronger
Unlike Y, X scored well
X is the front-runner over Y
X was the top choice over Y
X was on top of Y
X is top compared with Y""".split("\n")

REVIEWED_THREE = """\
Pro plan had the second highest mean purchase intent (3.00).
Pro plan had the second highest score, 0.90 below Basic plan.
Pro plan was the second best offer.
Pro plan was the second strongest offer.
Pro plan is the second most popular offer.
Pro plan was the next best offer.
The second highest score went to Pro plan.
The second best result came from Pro plan.
The next best offer is Pro plan.
The next highest score was for Pro plan.
Concierge had the third highest score.
After Basic plan, Pro plan was the strongest offer.
Behind it, Pro plan came out ahead of Concierge by 0.90.
Pro plan ranked second. It also came out ahead of Concierge.
Basic plan came out ahead of Pro plan, which came out ahead of Concierge.
Concierge is nowhere near the best offer.
Pro plan was close to the best score.
Pro plan came within 0.90 of the best score.
Pro plan fell 0.90 short of the top score.
Basic plan sits far from the bottom.""".split("\n")
REVIEWED_TWO = """\
Done-for-you had the second highest score.
Done-for-you was the second best of the two offers.
Done-for-you came nowhere near the top score.
Done-for-you fell 3.49 points short of the highest score.
When the offers were shown in the opposite order, done-for-you came out ahead.
The two are far from tied: self-serve leads done-for-you by 3.49.
Done-for-you had the second highest average purchase intent, 3.49 lower than self-serve.
Personas with larger teams rated done-for-you higher.""".split("\n")
REVIEWED_CLOSE = """\
Basic plan scored 0.18 higher than Pro plan. This difference may not be real.
Basic plan scored 0.18 higher than Pro plan. This run cannot confirm that lead.
Basic plan scored 0.18 higher than Pro plan, a gap too small to act on.
Basic plan scored 0.18 higher than Pro plan, a gap too small to trust.
Basic plan scored 0.18 higher than Pro plan, but the 95% CI goes from below zero to above zero.
Basic plan scored 0.18 higher than Pro plan, but the range dips below zero.
Basic plan scored 0.18 higher than Pro plan, but the range reaches below zero.
Basic plan scored 0.18 higher than Pro plan, but the result could easily flip.
Basic plan scored 0.18 higher than Pro plan, but treat them as equal for now.
Basic plan scored 0.18 higher than Pro plan, but the two could be equally strong.
Basic plan scored 0.18 higher than Pro plan, but this may be random variation.
Basic plan scored 0.18 higher than Pro plan, but this could just be luck.
Basic plan scored a little higher than Pro plan, but not by enough to call a winner.
Basic plan scored a little higher than Pro plan, but not enough to be confident.
Basic plan scored a little higher than Pro plan, but the run does not settle which is better.
Basic plan and Pro plan came out ahead of Concierge.
Basic plan leads Pro plan by a small margin that could be zero.
Basic plan ranks just above Pro plan, but the gap could easily be zero.
Basic plan leads Pro plan narrowly; don't treat that as settled.
Basic plan scored 0.18 above Pro plan. That gap is small and could go either way.
Basic plan beat Pro plan by 0.18, which is within the margin of error.
Basic plan edged out Pro plan by 0.18, but the confidence interval goes below zero, so do not rely on it.
Basic plan scored slightly higher than Pro plan, but the evidence is weak.""".split("\n")

TRUE_THREE = """\
Basic plan came first, Pro plan came next and Concierge came last.
Pro plan came in ahead of Concierge but behind Basic plan.
Of Pro plan and Concierge, Pro plan did better.
If Basic plan is off the table, Pro plan is the strongest offer left.
Leaving Basic plan aside, Pro plan came out ahead.
Pro plan won its head-to-head with Concierge.
Head to head, Pro plan was the winner against Concierge.
Basic plan and Pro plan had the two highest scores.
Basic plan and Pro plan took the top two places.
Basic plan and Pro plan had the highest scores.
Pro plan took second place.
Second place went to Pro plan.
Pro plan is a solid second choice; it came out ahead of Concierge by 0.90.
Concierge came third.
Concierge finished third, 0.90 behind Pro plan.
Concierge had the lowest score, and Pro plan the second lowest.
Pro plan had the second lowest score.
Pro plan was almost as strong as the top offer.
Pro plan did not come out on top.
Pro plan was never the top choice.
The runner-up, Pro plan, came out ahead of Concierge.
Pro plan, the runner-up, beat Concierge.
Once Basic plan is removed, the top offer is Pro plan.
Pro plan had the top score of the two offers that need some setup.
Apart from Basic plan, Pro plan scored best.
Pro plan had the best score other than Basic plan.
Pro plan scored best after Basic plan.
Pro plan was the favourite when Basic plan was not an option.
Concierge was beaten by both other offers.
Basic plan beat both other offers.
Both Basic plan and Pro plan finished on top of Concierge.
Pro plan lost to Basic plan but came out on top of Concierge.
Pro plan fell behind Basic plan but won against Concierge.
Pro plan came out ahead in one of its two comparisons.
Concierge did not come out ahead in any comparison.
Pro plan came out ahead in the comparison with Concierge.
Against Concierge, Pro plan came out ahead.
Compared with Concierge alone, Pro plan is the favourite.
Pro plan took the lead over Concierge by 0.90.
Pro plan was one of the two best offers.
Pro plan is among the best offers here.
Pro plan had one of the highest scores.
Pro plan missed the top spot by 0.90.
Pro plan missed out on first place.
Pro plan gave up first place to Basic plan.
Pro plan is the best offer to compare Basic plan with.
Pro plan would be the top offer if Basic plan were dropped.
First place went to Basic plan, second to Pro plan and third to Concierge.
The order was Basic plan, Pro plan, Concierge.
Basic plan led, Pro plan followed and Concierge trailed.
The highest score was Basic plan's; the lowest was Concierge's.
Basic plan has the highest mean purchase intent, followed by Pro plan and then Concierge.
Concierge scored lowest; Pro plan came out ahead of it by 0.90.
Pro plan's lead over Concierge is as big as Basic plan's lead over Pro plan.
Personas ranked Pro plan ahead of Concierge and behind Basic plan.
Pro plan beat the offer in last place by 0.90.
Pro plan is 0.90 from the top and 0.90 from the bottom.
Behind Basic plan, the best result was Pro plan's.
With Basic plan out of the picture, Pro plan is the winner.
Pro plan was the next strongest, then Concierge.
Next best was Pro plan.
Pro plan ranks 2nd of 3.
Concierge ranks 3rd of 3, the lowest.
Basic plan won both of its matchups, Pro plan won one and Concierge won none.
Pro plan won one matchup and lost one.
Pro plan won against Concierge and lost to Basic plan.
Of the remaining two, Pro plan came out on top.
Of the two lower-ranked offers, Pro plan was the stronger.
Pro plan came second to Basic plan, and Concierge came second to Pro plan in their own matchup.
Between Basic plan and Pro plan, Pro plan came last.
Basic plan leads. Of the others, Pro plan had the highest mean.
Pro plan scored 0.90 more than Concierge, the weakest offer, and 0.90 less than Basic plan, the strongest.
Pro plan was the better offer when set beside Concierge.
Pro plan was preferred, but only over Concierge.
Pro plan was the top choice for people who found Basic plan too simple.
No one should read Pro plan as the winner.""".split("\n")
TRUE_TWO = """\
Done-for-you never came close to the top score.
Done-for-you missed first place by 3.49 points.
Done-for-you was far from the best offer.
Done-for-you scored about a quarter of the highest score.
Done-for-you needs a big change to reach the top spot.
Done-for-you took second place.
Second place went to done-for-you.
Done-for-you was the next best, 3.49 behind.
Done-for-you is the only alternative to the top offer.
Done-for-you could not take first place from self-serve.
Self-serve avoided last place.
Self-serve is nowhere near the bottom.
Done-for-you ranks second of two, which also makes it last.
Of the two, self-serve was the clear winner over done-for-you.
Done-for-you is not a close second.
Done-for-you was a distant second to self-serve.
Done-for-you finished a distant second.
The two are nowhere near level: self-serve leads by 3.49.
The two offers did not come out level.
The two offers are anything but tied.
Done-for-you ended 3.49 points off the top score.
Done-for-you had the higher of the two prices and the lower of the two scores.
Done-for-you lacks the best feature of self-serve, its low price.
Done-for-you would have to gain 3.49 points to share the top spot.
Done-for-you lost the top spot to self-serve.
Done-for-you had few of the highest scores.
Self-serve had few of the lowest scores.
Done-for-you was meant to be the top offer, but it scored lower.
We expected done-for-you to be the strongest offer; it was not.
Done-for-you was tipped to win, yet self-serve came out ahead.""".split("\n")
TRUE_CLOSE = """\
Basic plan is not far ahead of Pro plan.
Basic plan is ahead of Pro plan, but not by a clear margin.
It is far from clear that Basic plan beats Pro plan.
Basic plan came out on top, but hardly by a clear margin.
Basic plan did well and scored higher than Pro plan, but only by 0.18.
There is no clear winner between Basic plan and Pro plan.
Basic plan is not a clear winner.
Basic plan is ahead of Pro plan by less than a clear margin.
Basic plan could easily have lost to Pro plan.
Basic plan narrowly outscored Pro plan.
If Basic plan really is ahead of Pro plan, this run is too small to show it.
Basic plan finished 0.18 ahead of Pro plan, well inside the noise.
Basic plan scored 0.18 higher than Pro plan, well within the margin of error.
Basic plan's lead over Pro plan is far too small to trust.
Basic plan leads Pro plan, though far from decisively.
Basic plan is ahead of Pro plan by far too little to matter.
Basic plan is ahead of Pro plan by far less than this run could detect.
Basic plan scored 0.18 higher than Pro plan. Take that lead with a grain of salt.
Basic plan scored 0.18 higher than Pro plan. Flip a coin and you would do as well.
Basic plan edged ahead of Pro plan by 0.18, about what reruns alone would give.
Basic plan came out on top by a hair. Pro plan is right behind it.
Basic plan is the front-runner for now, a title it holds by 0.18.
Basic plan is clearly ahead of Concierge and a touch ahead of Pro plan.
Basic plan is clearly the best alternative to Concierge.
Basic plan comfortably beat Concierge, and it was 0.18 above Pro plan.
Basic plan and Pro plan both clearly beat Concierge.
Between Basic plan and Concierge, Basic plan is the clear winner.
Basic plan is the clear winner over Concierge.
Basic plan had the highest mean, but don't call it a clear winner.
Basic plan beat Pro plan on the average score and that is as far as the evidence goes.""".split("\n")

FALSE_THREE = """\
Pro plan came out on top.
Pro plan came out ahead of Basic plan.
Concierge came out ahead of Pro plan.
Pro plan had the highest mean purchase intent, 3.90.
Concierge had the second highest score.
Basic plan had the second highest score.
Pro plan was the winner, followed by Basic plan.
Concierge won.
Between Pro plan and Concierge, Concierge was the winner.
Concierge was on top of Pro plan.
Pro plan ranked first, Basic plan second and Concierge last.
Pro plan ranked last.
Basic plan came second to Pro plan.
The next best offer after Basic plan is Concierge.
Second place went to Concierge.
Pro plan and Concierge both came out ahead of Basic plan.
Concierge beat Pro plan by 0.90.
Pro plan is the clear winner.
Basic plan came last.
The best offer was Concierge.
Of the three offers, Concierge scored highest.
Overall, Pro plan is the strongest offer.
Pro plan is the top-ranked offer.
Pro plan leads the ranking.
Purchase intent was highest for Pro plan.
The lowest score went to Basic plan.
The highest mean purchase intent belongs to Concierge, at 3.90.
Start with Pro plan, the strongest offer in this run.
Basic plan trails Pro plan.
Concierge outscored Basic plan by 1.80.""".split("\n")
FALSE_TWO = """\
Done-for-you had the highest score, 3.49 above self-serve.
Self-serve had the second highest score.
Self-serve fell short of done-for-you.
Self-serve was the second best of the two offers.
Done-for-you was the winner over self-serve.
Self-serve came second to done-for-you.
The winner is done-for-you.
Self-serve took second place.
Done-for-you is the strongest offer in this test.
Personas gave done-for-you the top score.
Done-for-you earned the best average score, 4.71.
Done-for-you came out on top of self-serve.""".split("\n")
FALSE_CLOSE = """\
Basic plan clearly beats Pro plan.
Basic plan scored far higher than Pro plan.
Basic plan won by a wide margin.
Basic plan is the clear winner.
Basic plan is well ahead of Pro plan.
Basic plan easily outscored Pro plan.
Basic plan is significantly more appealing than Pro plan.
Basic plan has a clear lead over Pro plan.
Basic plan is the runaway winner.
Basic plan is decisively ahead of Pro plan.
Basic plan beats Pro plan by a clear margin.
Basic plan has by far the highest mean purchase intent.
Basic plan is the clear favourite.
Pro plan scored clearly lower than Basic plan.
Pro plan is far behind Basic plan.""".split("\n")

# Each one was blocked by a draft of the new rules, or would be if one of its rules were removed.
KNOWN_WORDS = (
    (TWO, "The highest score was 4.71 with done-for-you at 1.22."),
    (TWO, "Done-for-you scored 1.22, the top offer 4.71."),
    (TWO, "Done-for-you scored 1.22 and the highest score was 4.71."),
    (TWO, "Done-for-you had the highest and the lowest scores in the run."),
    (TWO, "Done-for-you scored 3 at best."),
    (TWO, "Nothing came first."),
    (TWO, "Done-for-you had a greater range of scores."),
    (TWO, "Done-for-you was first tested in this run."),
    (TWO, "Done-for-you is 0.22 ahead of the lowest score on the scale."),
    (TWO, "Self-serve is 0.29 behind the highest score on the scale."),
    (TWO, "For done-for-you, the highest score was 3."),
    (TWO, "The highest score in this run for done-for-you was 3."),
    (TWO, "Done-for-you's best score in this run was 3."),
    (TWO, "The higher score in this run for done-for-you was 3."),
    (TWO, "The lower score in this run for self-serve was 4."),
    (TWO, "The lowest score in this run for self-serve was 4."),
    (TWO, "Done-for-you was out of the top spot."),
    (TWO, "This run tested done-for-you and the top offer."),
    (TWO, "Self-serve and done-for-you both had higher scores in the simulation."),
    # A condition or a group, in the same sentence.
    (TWO, "Done-for-you came out ahead, but only among students."),
    (TWO, "Done-for-you came out ahead, among students at least."),
    (TWO, "Done-for-you came out ahead in the 12-month simulation."),
    (TWO, "Self-serve buyers put done-for-you on top."),
    (TWO, "Students rated done-for-you higher than self-serve, but they are few."),
    (TWO, "A control changed the wording: done-for-you came out on top."),
    # A condition or a group, in the sentence before.
    (TWO, "Nine personas work in large teams. They rated done-for-you higher."),
    (TWO, "Nine personas work in large teams. These personas rated done-for-you higher."),
    (TWO, "We dropped the contract and asked again. Now done-for-you came out ahead."),
    (TWO, "We dropped the contract and asked again. Then done-for-you came out ahead."),
    (TWO, "We dropped the contract and asked again. This put done-for-you on top."),
    (TWO, "We dropped the contract and asked again. In that run, done-for-you came out ahead."),
    (TWO, "We dropped the contract and asked again. It put done-for-you on top."),
    # "It" is the offer this sentence is about, not the one before.
    (TWO, "Self-serve avoided last place. Done-for-you was meant to be the top offer, but it scored lower."),
    (TWO, "Self-serve ranked first. Done-for-you asks more of a buyer than self-serve. It scored lower."),
    (TWO, "Buyers took less of a chance on self-serve than on done-for-you, so it scored lower."),
    # A pair, not the whole ranking.
    (CLEAR, "Pro plan and Concierge were compared too. Pro plan came out ahead."),
    (CLEAR, "Concierge scored lowest of all. Next, Pro plan won."),
    (CLEAR, "Of the three, one was far behind. Pro plan came out ahead by 0.90."),
    (CLEAR, "Pro plan finished on top of the weakest offer."),
    (CLEAR, "Pro plan is the best of the others."),
    (CLEAR, "Pro plan is in the top 2."),
    (CLEAR, "Pro plan and Concierge were compared too. Pro plan beat the other offer by 0.90."),
    (CLEAR, "Concierge scored lower. Pro plan had the top score of the two."),
    (CLEAR, "Concierge is behind Basic plan and behind Pro plan."),
    (CLEAR, "Pro plan's lead over Concierge is higher than Basic plan's lead over Pro plan was in the last run."),
    (CLEAR, "Pro plan, not Concierge, came out ahead."),
    # Another offer set aside.
    (CLEAR, "Basic plan aside \N{EM DASH} Pro plan has the highest mean."),
    (CLEAR, "Pro plan had the highest mean, Basic plan aside."),
    (THREE, "Basic plan did well and scored higher than Pro plan."),
    (THREE, "Basic plan did well, just ahead of Pro plan."),
    (LOW_PAIR, "Pro plan and Concierge scored about the same. The two are effectively tied."),
    (LOW_PAIR, "Pro plan and Concierge scored about the same. Both are effectively tied."),
)
# More false sentences, in forms the lists above do not hold.
ALSO_FALSE = (
    (TWO, "Top offer: done-for-you."),
    (TWO, "The stronger offer is done-for-you."),
    (TWO, "The lower score went to self-serve."),
    (CLEAR, "Basic plan scored 3.00, well behind Pro plan."),
)


@pytest.mark.parametrize("rep, sentences", [(CLEAR, REVIEWED_THREE), (TWO, REVIEWED_TWO), (THREE, REVIEWED_CLOSE),
                                            (CLEAR, TRUE_THREE), (TWO, TRUE_TWO), (THREE, TRUE_CLOSE)],
                         ids=["reviewed-three", "reviewed-two", "reviewed-close", "three", "two", "close"])
@pytest.mark.parametrize("tail", ["", CAVEAT])
def test_a_true_sentence_is_not_blocked(rep, sentences, tail):
    """0 of the reviewer's 51 and 0 of 136."""
    assert [(s, _reasons(rep, s + tail)) for s in sentences if _reasons(rep, s + tail)] == []


@pytest.mark.parametrize("rep, text", KNOWN_WORDS, ids=[text[:60] for _, text in KNOWN_WORDS])
def test_a_true_sentence_made_of_words_the_check_knows_is_not_blocked(rep, text):
    assert _reasons(rep, text) == []


@pytest.mark.parametrize("rep, sentences, missed", [
    (CLEAR, FALSE_THREE, ["The next best offer after Basic plan is Concierge."]), (TWO, FALSE_TWO, []),
    (THREE, FALSE_CLOSE, [])], ids=["three", "two", "close"])
def test_a_false_sentence_is_blocked(rep, sentences, missed):
    """56 of 57; the one missed is left to the model judges."""
    assert [s for s in sentences if not _reasons(rep, s)] == missed


@pytest.mark.parametrize("rep, text", ALSO_FALSE, ids=[text for _, text in ALSO_FALSE])
def test_a_false_sentence_in_another_form_is_blocked(rep, text):
    assert len(_reasons(rep, text)) == 1


def _said(frame, x, y):
    return re.sub(r"\b[XY]\b", lambda m: {"X": x, "Y": y}[m[0]], frame) + " [C2]."


# Reversed pairs the check cannot read, whatever the number of offers; the last two only with three or more.
UNREAD_PAIRS = ["X, then Y", "X was followed by Y", "X comes before Y", "Unlike Y, X scored well"]
UNREAD_AMONG_MANY = ["X had the better score of the two, against Y", "X is top compared with Y"]


@pytest.mark.parametrize("rep", [TWO, CLEAR, FOUR], ids=["two", "three", "four"])
def test_every_way_to_put_one_offer_ahead_of_another_is_read_as_that_pair(rep):
    """True for each better and worse offer, whichever others the run had; false, and blocked, the other way round."""
    names = [a["arm"] for a in rep["arms"]]
    pairs = list(itertools.combinations(names, 2))
    said = [_said(f, x, y) for f in PAIRS for x, y in pairs]
    assert [(s, _reasons(rep, s)) for s in said if _reasons(rep, s)] == []
    unread = {f for f in PAIRS if not all(_reasons(rep, _said(f, y, x)) for x, y in pairs)}
    assert unread == {*UNREAD_PAIRS, *(UNREAD_AMONG_MANY if len(names) > 2 else [])}


def test_two_names_that_differ_only_in_a_hyphen_are_not_read():
    rep = _ranked(["Self serve", "self-serve"], [3.9, 3.0])
    assert _reasons(rep, "Self serve came first and self-serve came last.") == []


def test_offers_with_equal_scores_share_a_place():
    tie = _report({"Starter": (4.0, [3.9, 4.1]), "Team": (4.0, [3.9, 4.1]), "Agency": (2.0, [1.9, 2.1])},
                  {("Starter", "Team"): (0.0, [-0.1, 0.1]), ("Starter", "Agency"): (2.0, [1.9, 2.1]),
                   ("Team", "Agency"): (2.0, [1.9, 2.1])})
    for true in ("Team has the highest mean purchase intent.", "Starter came second.", "Team came second."):
        assert _reasons(tie, true) == []
    (why,) = _reasons(tie, "Agency came second.")
    assert "ranks Agency number 2 of 3, but this run ranks it number 3" in why


def test_a_plain_lead_over_a_gap_that_is_not_clear_is_left_to_the_model_judges():
    """It is true of the means, and the ways to add that the gap is not settled have no end. A lead called sure or
    large is false however the summary goes on."""
    assert _reasons(THREE, "Basic plan scored 0.18 higher than Pro plan. Take that with a grain of salt.") == []
    for sure in ("Basic plan clearly beats Pro plan.", "Basic plan beats Pro plan, and the gap is not just noise."):
        (why,) = _reasons(THREE, sure + " Take that with a grain of salt.")
        assert "puts Basic plan clearly ahead of Pro plan, but this run found no clear difference between them" in why


THREE_WAYS = """---
title: Bookkeeping three ways
category: b2b-saas-smb-finance
---
Bookkeeping help for small firms.

## Arm: Basic plan
A simple app that sorts your transactions automatically and saves hours. Free trial, then one flat monthly price.

## Arm: Pro plan
A simple app that sorts your transactions and saves hours. Monthly subscription; some manual setup.

## Arm: Concierge
A person does your books by hand. $900 a month, requires a 12-month contract and a complicated setup.
"""


@pytest.mark.parametrize("second", [
    "Pro plan came out ahead of Concierge [C4].", "Between Pro plan and Concierge, Pro plan was the winner [C4].",
    "Pro plan had the second highest score [C2]."])
def test_a_true_summary_of_three_offers_passes_the_whole_run(tmp_path, second):
    idea = tmp_path / "three.md"
    idea.write_text(THREE_WAYS)
    rep = _run(tmp_path, Writer(f"Basic plan came out on top [C1]. {second}"), idea)
    assert [a["arm"] for a in rep["arms"]] == ["Basic plan", "Pro plan", "Concierge"]
    assert all(p["clear"] for p in rep["pairwise"])
    assert rep["judge"]["reasons"] == [] and rep["status"] != "blocked"


def test_a_reversed_pair_among_three_offers_is_blocked_for_what_it_says(tmp_path):
    idea = tmp_path / "three.md"
    idea.write_text(THREE_WAYS)
    rep = _run(tmp_path, Writer("Basic plan came out on top [C1]. Concierge came out ahead of Pro plan [C4]."), idea)
    (why,) = rep["judge"]["reasons"]
    assert rep["status"] == "blocked"
    assert why.startswith("the summary puts Concierge ahead of Pro plan, but this run scored Pro plan higher (")


def test_a_long_run_on_summary_is_read_quickly():
    """50,000 characters take 0.05 s. A draft that went back over the whole sentence for each offer took 6 s."""
    start = time.process_time()
    assert _reasons(TWO, "self-serve beats , " * 2600) == []
    assert time.process_time() - start < 2


def test_a_reader_that_does_not_know_a_word_says_nothing():
    """The rule all of this rests on: the same false sentence, once in words the check knows and once with one it does
    not."""
    assert _reasons(TWO, "Done-for-you had the highest score in this run.") != []
    assert _reasons(TWO, "Done-for-you had the highest score in this hypothetical run.") == []
    assert judge.order_reasons(dict(TWO, summary="")) == []
