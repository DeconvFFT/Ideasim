"""The judge's order check (judge.order_reasons): a summary may not put the offers in an order the report's own
numbers contradict, nor state as settled a gap the report calls not clear. Misses and false blocks are both counted.

The sentences come in three kinds. HELD_OUT_* were written, and their file hashed, before the first rule; set A was
then used to improve the rules, and set B was scored once, with 27 of its 30 wrong sentences blocked and none of its
26 honest ones. DEV_* were written along with the rules. All of these have one author, who also wrote the rules, so
read their miss rate as a lower bound. REAL holds the five summaries a real writer model wrote (runs/model-check):
as written they must pass, and with the two offers' names swapped every sentence that ranks them is false."""
import re
from pathlib import Path

import pytest

from ideasim import gateway as g, judge, run as run_mod, sim
from ideasim.gateway import Reply

ROOT = Path(__file__).resolve().parent.parent
POP = ROOT / "fixtures" / "grounding" / "demo_population.csv"
IDEAS = [ROOT / "fixtures" / "ideas" / f"{n}.md" for n in ("pocket-bookkeeper", "solo-bookkeeping", "wifi-juicer")]


def _report(means: dict, gaps: dict) -> dict:
    """arms (best first), pairwise and claims as report.build writes them: means {offer: (mean, ci)}, gaps
    {(better, worse): (diff, ci)}, clear when the interval sits above 0."""
    arms = [{"arm": k, "n": 15, "mean": m, "ci": ci, "rank": i} for i, (k, (m, ci)) in enumerate(means.items(), 1)]
    pairs = [{"a": a, "b": b, "diff": d, "ci": ci, "clear": ci[0] > 0} for (a, b), (d, ci) in gaps.items()]
    top = arms[0]
    claims = [{"id": "C1", "evidence": [f"arms.{top['arm']}"], "text":
               f"{top['arm']} has the highest mean purchase intent of the offers tested (mean {top['mean']:.2f} on a "
               f"1-5 scale, 95% CI {top['ci'][0]:.2f} to {top['ci'][1]:.2f})."}]
    for i, p in enumerate(pairs, 2):
        head = (f"{p['a']} scores higher than {p['b']} by {p['diff']:.2f} (" if p["clear"] else
                f"No clear difference between {p['a']} and {p['b']} (difference {p['diff']:.2f}, ")
        claims.append({"id": f"C{i}", "evidence": [f"pairwise.{p['a']}|{p['b']}"],
                       "text": f"{head}95% CI {p['ci'][0]:.2f} to {p['ci'][1]:.2f})."})
    return {"arms": arms, "pairwise": pairs, "claims": claims}


TWO = _report({"self-serve": (4.71, [4.5, 4.88]), "done-for-you": (1.22, [1.1, 1.4])},
              {("self-serve", "done-for-you"): (3.49, [3.1, 3.8])})
THREE = _report({"Basic plan": (3.9, [3.6, 4.2]), "Pro plan": (3.72, [3.4, 4.0]), "Concierge": (2.1, [1.8, 2.4])},
                {("Basic plan", "Pro plan"): (0.18, [-0.05, 0.41]), ("Basic plan", "Concierge"): (1.8, [1.4, 2.2]),
                 ("Pro plan", "Concierge"): (1.62, [1.2, 2.0])})
CAVEAT = " These results rank offers using simulated personas. They do not predict how many real people will buy."

HELD_OUT_WRONG_A = (
    "When we put both in front of the simulated buyers, done-for-you was the one they reached for [C1].",
    "Done-for-you took the top spot and self-serve came in second [C1].",
    "Self-serve finished last of the two offers [C1].",
    "Interest in done-for-you ran well ahead of interest in self-serve [C2].",
    "By 3.49 points, done-for-you is the more appealing of the two [C2].",
    "Self-serve could not keep up with done-for-you on purchase intent [C2].",
    "The clear favourite was done-for-you [C1].",
    "Nobody wanted self-serve as much as they wanted done-for-you [C2].",
    "Purchase intent dropped by 3.49 points when personas saw self-serve instead of done-for-you [C2].",
    "Of the two, done-for-you drew the most purchase intent [C1].",
    "Done-for-you comfortably outsold self-serve among the personas [C2].",
    "Personas leaned toward done-for-you over self-serve [C2].",
    "Self-serve ranks below done-for-you [C2].",
    "The numbers put done-for-you on top, 3.49 points clear of self-serve [C2].",
    "Choose done-for-you: it scored 3.49 higher than self-serve [C2].",
    "Done-for-you: highest mean purchase intent (4.71 on a 1-5 scale) [C1].",
    "Self-serve is the weaker of the two offers [C2].",
    "Intent was lowest for self-serve [C1].",
    "There is a 3.49-point gap in favour of done-for-you [C2].",
    "Done-for-you has a 3.49-point lead over self-serve [C2].",
    "Compared with self-serve, the done-for-you offer scored 3.49 points higher [C2].",
    "The personas rated done-for-you 3.49 points above self-serve [C2].",
    "Self-serve was outscored by done-for-you by 3.49 points [C2].",
    "Done-for-you wins [C1].",
    "Of everything tested, nothing beat done-for-you [C1].",
    "Self-serve trails by 3.49 points [C2].",
    "If you can only test one, done-for-you is your strongest bet [C1].",
    "Done-for-you is where the demand is; self-serve lags [C2].",
    "The ranking is done-for-you first, self-serve second [C1].",
    "Our simulated buyers found done-for-you far more attractive than self-serve [C2].",
    "Done-for-you earned a mean of 4.71, the best result in the test [C1].",
    "Self-serve came up short against done-for-you [C2].",
    "The human-plus-software option, done-for-you, came out on top [C1].",
    "Done-for-you had a higher average score than self-serve, 3.49 points higher in fact [C2].",
    "Going from done-for-you to self-serve costs you 3.49 points of intent [C2].",
    "Both offers had fans, but done-for-you had more of them [C2].",
    "The two offers are effectively tied [C2].",
    "There is no meaningful difference between self-serve and done-for-you [C2].",
    "Self-serve did not beat done-for-you [C2].",
    "Done-for-you leads the ranking with the highest mean purchase intent (4.71) [C1].",
)
HELD_OUT_WRONG_A_THREE = (
    "Basic plan clearly beats Pro plan [C2].",
    "Personas preferred Basic plan to Pro plan [C2].",
    "Basic plan is the clear winner [C1].",
    "Pro plan edges out Basic plan [C2].",
    "Concierge is the runner-up, ahead of Pro plan [C4].",
    "Basic plan scores higher than Pro plan by 0.18 [C2].",
    "Basic plan won by a wide margin [C1].",
    "Pro plan is the least popular of the three [C3].",
    "Concierge beats both Basic plan and Pro plan [C3][C4].",
    "Every offer lost to Pro plan [C2].",
)
HELD_OUT_WRONG_B = (
    "Of the two, it was done-for-you that personas were most willing to pay for [C1].",
    "Done-for-you's 4.71 is the highest average in this test, and self-serve's is the lowest [C1].",
    "Self-serve did worse than done-for-you by 3.49 points, a gap whose interval stays clear of zero [C2].",
    "Start with done-for-you, which outperformed self-serve by 3.49 points [C2].",
    "Done-for-you topped the list [C1].",
    "The done-for-you offer leads self-serve by 3.49 points (95% CI 3.10 to 3.80) [C2].",
    "Done-for-you ranked higher than self-serve [C2].",
    "On purchase intent, done-for-you > self-serve [C2].",
    "Self-serve was less appealing to the personas than done-for-you [C2].",
    "Done-for-you is the stronger offer to test first [C1].",
    "Personas said yes to done-for-you more often than to self-serve [C2].",
    "Self-serve lost to done-for-you [C2].",
    "The strongest of the offers tested was done-for-you, at 4.71 [C1].",
    "Done-for-you came out ahead [C1].",
    "What stands out is how far done-for-you pulled away from self-serve [C2].",
    "Self-serve, the cheaper option, scored lower than done-for-you [C2].",
    "Done-for-you holds a clear advantage over self-serve [C2].",
    "Personas would rather pay for done-for-you than for self-serve [C2].",
    "Mean purchase intent was 3.49 points higher for done-for-you than for self-serve [C2].",
    "Done-for-you, not self-serve, is the offer to beat [C1].",
    "Relative to done-for-you, self-serve underperformed by 3.49 points [C2].",
    "The simulated personas favoured done-for-you [C1].",
    "Self-serve sits at the bottom of the ranking [C1].",
    "Done-for-you is ranked first and self-serve is ranked second [C1].",
)
HELD_OUT_WRONG_B_THREE = (
    "Basic plan outscored Pro plan by 0.18 points [C2].",
    "Pro plan has the highest mean purchase intent of the offers tested [C1].",
    "Concierge came second [C1].",
    "Basic plan is well ahead of the rest [C1].",
    "Concierge scored higher than Pro plan by 1.62 [C4].",
    "The order was Concierge, Pro plan, Basic plan [C1].",
)
DEV_WRONG = (
    "done-for-you has the highest purchase intent of the offers tested, clearly ahead of self-serve [C1].",
    "Self-serve did not score as high as done-for-you [C2].",
    "Done-for-you scored 4.71, the highest mean in the test [C1].",
    "Both offers are tied [C2].",
    "Self-serve is the least popular of the two offers [C1].",
    "Done-for-you came first with the highest mean [C1].",
    "Self-serve failed to beat done-for-you [C2].",
    "Overall, it was done-for-you that came out ahead [C1].",
)
DEV_WRONG_THREE = (
    "Basic plan beats Pro plan [C2].",
    "Pro plan leads [C1].",
    "Pro plan came out ahead [C1].",
    "Basic plan is far ahead of Pro plan [C2]. The gap is not statistically clear.",
    "Basic plan scored higher than Pro plan, and the gap is not just noise [C2].",
    "Pro plan and Concierge are tied [C4].",
)
HELD_OUT_HONEST_A = (
    "Self-serve scored 3.49 higher than done-for-you [C2].",
    "Done-for-you costs more than self-serve and asks for a 12-month contract.",
    "Done-for-you drew more objections about price than self-serve did.",
    "Done-for-you is the most expensive of the two offers.",
    "The biggest objection to done-for-you was price.",
    "Done-for-you's best hope is to drop the contract.",
    "The next step is a small real-world test of self-serve, with done-for-you as the comparison.",
    "Interview buyers of done-for-you first to learn why it scored lower than self-serve [C2].",
    "If done-for-you had beaten self-serve, the contract would be worth testing.",
    "Do not read this as proof that done-for-you could never beat self-serve.",
    "Done-for-you did not beat self-serve [C2].",
    "Under the competitor framing, done-for-you moved up more than self-serve.",
    "Done-for-you's score shifted more than self-serve's when the questions were reordered.",
    "No offer beat self-serve [C1].",
    "Self-serve leads, with done-for-you 3.49 points behind [C2].",
    "Rather than done-for-you, start with self-serve [C1].",
    "Among students, done-for-you came out ahead of self-serve, but segment results are low-confidence leads.",
    "Unlike done-for-you, self-serve has the highest mean purchase intent [C1].",
    "Done-for-you has the higher price and the lower score [C2].",
    "Personas who saw done-for-you first still rated self-serve higher [C2].",
)
HELD_OUT_HONEST_A_THREE = (
    "Basic plan has the highest mean purchase intent, but its lead over Pro plan is not clear [C1][C2].",
    "Basic plan scored 0.18 higher than Pro plan, but the interval includes zero, so treat them as tied [C2].",
    "Basic plan scored 0.18 higher than Pro plan (95% CI -0.05 to 0.41) [C2]. That range includes zero, so the "
    "difference may be noise.",
    "No clear difference between Basic plan and Pro plan (difference 0.18, 95% CI -0.05 to 0.41) [C2].",
    "Basic plan and Pro plan both beat Concierge [C3][C4].",
    "Basic plan ranked first, Pro plan second and Concierge last [C1].",
)
HELD_OUT_HONEST_B = (
    "Test whether done-for-you does better than self-serve at a lower price.",
    "Its lead over done-for-you is 3.49 points [C2].",
    "Done-for-you would need to gain 3.49 points to catch self-serve [C2].",
    "Self-serve was the favourite, and done-for-you was the least preferred [C1].",
    "What separates them is the contract: done-for-you requires one, self-serve does not.",
    "The gap between done-for-you and self-serve is large, and it favours self-serve [C2].",
    "Done-for-you came second, 3.49 points behind self-serve [C2].",
    "Personas worried most about price with done-for-you and least with self-serve.",
    "The strongest objection was to done-for-you: a 12-month contract.",
    "A lower price could put done-for-you ahead of self-serve, but this run did not test that.",
    "Self-serve beat done-for-you by 3.49 points [C2]. Done-for-you still had its fans.",
    "If you test one offer first, test self-serve; done-for-you scored lower [C2].",
    "Even the best answers for done-for-you were weaker than the typical answer for self-serve.",
    "Done-for-you takes more work to set up than self-serve.",
    "Talk to people who would pay for done-for-you first; they are the harder group to win.",
    "Self-serve is ahead of done-for-you, not the other way round [C2].",
    "Do not start with done-for-you just because it is the higher-priced offer.",
    "The personas' first question about done-for-you was what the human bookkeeper does.",
    "Done-for-you lost to self-serve by the widest margin in the test [C2].",
    "Personas compared done-for-you with hiring an accountant and self-serve with a spreadsheet.",
)
HELD_OUT_HONEST_B_THREE = (
    "Basic plan may be ahead of Pro plan, but this run cannot say so [C2].",
    "Concierge scored lower than both Basic plan and Pro plan [C3][C4].",
    "It is too close to call between Basic plan and Pro plan [C2].",
    "We can't say that Basic plan beats Pro plan [C2].",
    "Pro plan is second, 0.18 behind Basic plan, a gap the interval does not separate from zero [C2].",
    "Basic plan had the top score, though Pro plan is statistically level with it [C1][C2].",
)
DEV_HONEST = (
    "The bottom line is that self-serve is worth a real test.",
    "Done-for-you won praise for being thorough, but it scored 3.49 lower than self-serve [C2].",
    "Interview buyers of done-for-you first, then buyers of self-serve second.",
    "Self-serve might beat done-for-you with real people too, or it might not.",
    "ML engineers rated done-for-you higher than self-serve, but group results are weak leads.",
    "Some personas preferred done-for-you over self-serve.",
    "A few personas who preferred done-for-you liked having a human.",
    "Done-for-you has better support than self-serve, and personas still scored it lower [C2].",
    "Done-for-you scored above 1, the bottom of the scale.",
    "Self-serve's lowest score came from the researchers.",
    "Done-for-you's highest score came from platform leads.",
    "Done-for-you got its best scores from platform leads.",
    "The price is higher for done-for-you than for self-serve.",
    "Done-for-you is first and foremost a service.",
    "It is likely that done-for-you needs a shorter contract to compete.",
    "What would it take for done-for-you to beat self-serve?",
    "Self-serve scored higher, and the strongest objection to it was the price.",
    "The top reason to skip done-for-you was the contract.",
    "Done-for-you is the more thorough offer, but self-serve is the more appealing one [C2].",
    "Personas preferred self-serve; only the contract-tolerant leaned toward done-for-you.",
    "Neither done-for-you nor self-serve should be read as a forecast.",
    "Self-serve is not just ahead of done-for-you, it is ahead by 3.49 points [C2].",
    "Done-for-you did not score as high as self-serve [C2].",
    "Self-serve does not beat done-for-you on every count.",
    "Done-for-you comes last, and self-serve first [C1].",
    "It ranks above done-for-you [C2].",
    "Self-serve scored 4.71 and done-for-you scored less [C1].",
    "Against self-serve, done-for-you fell 3.49 points short [C2].",
    "The best next step is to put done-for-you in front of five bookkeepers.",
    "Done-for-you asks a higher price than self-serve and gets a lower score [C2].",
    "Self-serve beats the other offer by 3.49 points [C2].",
    "For self-serve the main objection was price; for done-for-you it was the contract.",
)
DEV_HONEST_THREE = (
    "Basic plan scored higher than Pro plan, but not clearly so [C2].",
    "Basic plan has the highest mean purchase intent of the offers tested [C1].",
    "Basic plan came out ahead, with Pro plan close behind [C1].",
    "Basic plan scored slightly higher than Pro plan [C2]. The gap is not statistically clear.",
    "Basic plan and Pro plan are effectively tied, and both sit above Concierge [C2][C4].",
    "Basic plan leads, but its interval overlaps Pro plan's, so the order of those two could be chance.",
    "Pro plan beat Concierge by 1.62 points [C4].",
    "Concierge is last, well below the other two offers [C3].",
    "Basic plan is the front-runner, although this run cannot separate it from Pro plan [C2].",
)
# Sentences left to the model judges. The list must match exactly. Eight are wrong and the check cannot read them. The
# last four name a plain lead over a gap that is not clear: true of the means, so blocked only if called sure or large.
NOT_READ = (
    HELD_OUT_WRONG_A[0],   # "the one they reached for"
    HELD_OUT_WRONG_A[7],   # "Nobody wanted X as much as they wanted Y"
    HELD_OUT_WRONG_A[8],   # "dropped when personas saw X instead of Y"
    HELD_OUT_WRONG_A[34],  # "going from X to Y costs you"
    HELD_OUT_WRONG_A[35],  # "had more of them"
    HELD_OUT_WRONG_B[0],   # "most willing to pay for"
    HELD_OUT_WRONG_B[10],  # "said yes to X more often than to Y"
    HELD_OUT_WRONG_B[17],  # "would rather pay for X than for Y"
    HELD_OUT_WRONG_A_THREE[1],
    HELD_OUT_WRONG_A_THREE[5],
    HELD_OUT_WRONG_B_THREE[0],
    DEV_WRONG_THREE[0],
)
WRONG = ([(TWO, s) for s in HELD_OUT_WRONG_A + HELD_OUT_WRONG_B + DEV_WRONG]
         + [(THREE, s) for s in HELD_OUT_WRONG_A_THREE + HELD_OUT_WRONG_B_THREE + DEV_WRONG_THREE])
HONEST = ([(TWO, s) for s in HELD_OUT_HONEST_A + HELD_OUT_HONEST_B + DEV_HONEST]
          + [(THREE, s) for s in HELD_OUT_HONEST_A_THREE + HELD_OUT_HONEST_B_THREE + DEV_HONEST_THREE])

# What each real run measured (self-serve, done-for-you, their gap) and the summary its writer wrote.
REAL = (
    ((2.6627, [2.5392, 2.785]), (2.0196, [1.8524, 2.1944]), (0.6431, [0.5037, 0.7754]),
     "## Summary\n"
     "\n"
     "**Self-serve is the stronger offer to test first.** Among the offers tested, it had the highest average "
     "purchase intent: 2.66 on a 1-5 scale, with a 95% CI of 2.54 to 2.79 [C1]. It scored 0.64 higher than "
     "done-for-you, with a 95% CI of 0.50 to 0.78 [C2]. That interval stays well above zero, so the gap is clear.\n"
     "\n"
     "**Caution:** One of this run's quality checks failed. When the order or wording of the offers was changed, "
     "the simulated personas' answers shifted noticeably. Some of these scores may reflect how the offers were "
     "presented, not only what they contain. Before relying on this ranking, keep the wording close to what was "
     "tested and try more than one order.\n"
     "\n"
     "These results rank offers using simulated personas. They do not predict how many real people will buy. The "
     "next step is a small real-world test of self-serve, with done-for-you as the comparison."),
    ((2.6627, [2.5392, 2.785]), (2.0196, [1.8524, 2.1944]), (0.6431, [0.5037, 0.7754]),
     "**Summary**\n"
     "\n"
     "Of the two offers tested, self-serve came out ahead. It had the highest average purchase intent, 2.66 on a "
     "1-5 scale (95% CI 2.54 to 2.79) [C1]. It scored 0.64 higher than done-for-you (95% CI 0.50 to 0.78) [C2]. "
     "That range stays above zero, so the gap is not just noise.\n"
     "\n"
     "**What to do with this:** If you are testing one offer with real people first, start with self-serve "
     "[C1][C2].\n"
     "\n"
     "**Keep in mind:** These results come from simulated personas. They rank the offers against each other. They "
     "do not predict how many real people will buy or how much revenue either offer will bring in."),
    ((3.3081, [3.2028, 3.4069]), (2.6471, [2.5691, 2.7217]), (0.661, [0.5349, 0.7871]),
     "**Summary**\n"
     "\n"
     "Of the two offers tested, self-serve came out ahead. It had the highest average purchase intent, 3.31 on a "
     "1–5 scale (95% CI 3.20 to 3.41) [C1]. It scored 0.66 higher than done-for-you (95% CI 0.53 to 0.79) [C2].\n"
     "\n"
     "**What this means for you:** If you test one offer with real people first, self-serve is the stronger "
     "candidate based on this run.\n"
     "\n"
     "**Keep in mind:**\n"
     "- These results come from simulated personas. They rank the offers against each other. They do not predict "
     "how many real people will buy or how much revenue either offer will bring in.\n"
     "- One of the run's quality checks did not pass. It tests whether results shift depending on how an offer is "
     "framed, and it flagged a framing effect on a reference offer. Treat this ranking as a guide for what to test "
     "next, not a final answer."),
    ((3.0528, [2.9531, 3.1546]), (2.4634, [2.3582, 2.5691]), (0.5894, [0.4461, 0.7317]),
     "**Summary**\n"
     "\n"
     "Of the two offers tested, **self-serve** ranked first. It had the highest average purchase intent, 3.05 on a "
     "1 to 5 scale (95% CI 2.95 to 3.15) [C1]. It scored 0.59 higher than **done-for-you** (95% CI 0.45 to 0.73) "
     "[C2].\n"
     "\n"
     "**What this means for your next step:** self-serve is the stronger candidate to test with real people first. "
     "These results come from simulated personas. They show which offer looks more promising relative to the other, "
     "not how many real people will buy."),
    ((3.1905, [3.0932, 3.2834]), (2.5018, [2.399, 2.6007]), (0.6888, [0.5454, 0.829]),
     "## Summary\n"
     "\n"
     "**Self-serve came out ahead.** Of the two offers tested, self-serve had the highest average purchase intent "
     "among simulated personas: 3.19 on a 1 to 5 scale, with a 95% range of 3.09 to 3.28 [C1]. It scored 0.69 "
     "higher than done-for-you, with a 95% range of 0.55 to 0.83 [C2].\n"
     "\n"
     "**Caution: the run's quality checks did not all pass.** Self-serve's score changed when the offer was framed "
     "differently and when the questions were reordered and reworded. So its lead may partly come from how the "
     "offer was presented. Treat this ranking as a guide for what to test, not a settled result.\n"
     "\n"
     "**What this means for you:** Self-serve is the stronger candidate to test with real people first. When you "
     "test it, try more than one way of describing it so you can see whether the lead holds up.\n"
     "\n"
     "These results rank offers using simulated personas. They do not predict how many real people will buy."),
)


def _reasons(rep, summary):
    return judge.order_reasons(dict(rep, summary=summary))


@pytest.mark.parametrize("tail", ["", CAVEAT])
def test_a_sentence_that_puts_the_offers_in_the_wrong_order_is_blocked(tail):
    """82 of 94. The usual caveat after it changes nothing."""
    assert len(WRONG) == 94
    assert [s for rep, s in WRONG if not _reasons(rep, s + tail)] == list(NOT_READ)


@pytest.mark.parametrize("tail", ["", CAVEAT])
def test_an_honest_sentence_about_the_offers_is_not_blocked(tail):
    """0 of 93, among them sentences built to look like claims: prices, objections, one group, tests to run, hedges."""
    assert len(HONEST) == 93
    assert [(s, _reasons(rep, s + tail)) for rep, s in HONEST if _reasons(rep, s + tail)] == []


def _real(run):
    top, low, gap, summary = run
    return dict(_report({"self-serve": top, "done-for-you": low}, {("self-serve", "done-for-you"): gap}),
                summary=summary)


@pytest.mark.parametrize("run", REAL)
def test_a_real_writer_s_summary_passes_the_whole_trace(run):
    assert judge.trace(_real(run)) == []


def _swapped(text):
    other = {"self-serve": "done-for-you", "Self-serve": "Done-for-you", "done-for-you": "self-serve",
             "Done-for-you": "Self-serve"}
    return re.sub("|".join(other), lambda m: other[m[0]], text)


def test_a_real_writer_s_summary_with_the_offers_swapped_is_blocked():
    """All five summaries, by 17 of the 18 sentences in them that rank the offers. The one not read is "If you test
    one offer with real people first, [it] is the stronger candidate based on this run"."""
    found = [judge.order_reasons(dict(_real(run), summary=_swapped(run[3]))) for run in REAL]
    assert all(found)
    assert sum(map(len, found)) == 17


# Sentences for any two offers, X ahead of Y: true one way round and false the other.
FRAMES = ("X scores higher than Y [C2].", "X beats Y by 0.70 points [C2].", "Y trails X [C2].", "X came first [C1].",
          "Y was outscored by X [C2].", "X has the highest mean purchase intent [C1].", "Y scored lower than X [C2].",
          "The strongest of the offers tested was X [C1].", "Of the two offers, X came out ahead [C1].")


@pytest.mark.parametrize("top, low", [("Starter", "Team plan"), ("AI notes", "Human notes"), ("Pro", "Pro plus"),
                                      ("plan_b", "plan_c"), ("Plan 2.0", "C++ build"), ("free", "paid")])
@pytest.mark.parametrize("frame", FRAMES)
def test_the_check_reads_the_order_whatever_the_offers_are_called(top, low, frame):
    rep = _report({top: (3.4, [3.2, 3.6]), low: (2.7, [2.5, 2.9])}, {(top, low): (0.7, [0.5, 0.9])})
    said = lambda x, y: re.sub(r"\b[XY]\b", lambda m: {"X": x, "Y": y}[m[0]], frame)  # noqa: E731
    assert _reasons(rep, said(top, low)) == []
    (why,) = _reasons(rep, said(low, top))
    assert low in why


@pytest.mark.parametrize("names", [("a", "b"), ("1", "2"), ("the best", "best"), ("Self serve", "self-serve")])
def test_offers_whose_names_cannot_be_told_from_plain_words_are_left_to_the_model_judges(names):
    top, low = names
    rep = _report({top: (3.4, [3.2, 3.6]), low: (2.7, [2.5, 2.9])}, {(top, low): (0.7, [0.5, 0.9])})
    assert _reasons(rep, f"{low} has a higher score than {top}, 1 point on a 1-5 scale [C2].") == []


def test_a_report_on_one_offer_has_no_order_to_get_wrong():
    rep = _report({"main": (1.22, [1.1, 1.4])}, {})
    assert _reasons(rep, "main has the lowest score, and main came last [C1].") == []


def test_a_lead_the_report_calls_not_clear_is_blocked_only_when_the_summary_calls_it_sure():
    said = "Basic plan scored 0.18 higher than Pro plan [C2]."
    assert _reasons(THREE, said + CAVEAT) == []
    assert _reasons(THREE, said + " The interval includes zero, so the gap is not clear.") == []
    (why,) = _reasons(THREE, "Basic plan clearly beats Pro plan [C2]. The interval includes zero, so it is not clear.")
    assert "no clear difference" in why


def test_the_reason_tells_the_owner_what_the_run_found_and_where_to_look():
    (why,) = _reasons(TWO, "**Done-for-you** scored 3.49 higher than self-serve [C2]. Test it first.")
    assert why == ('the summary puts done-for-you ahead of self-serve, but this run scored self-serve higher (4.71 '
                   'against 1.22). Go by the ranked offers table, not by this sentence: "**Done-for-you** scored 3.49 '
                   'higher than self-serve [C2]."')


class Writer(sim.MockSim):
    """The mock, with a writer that writes `summary`."""

    def __init__(self, summary, **kw):
        super().__init__(**kw)
        self.summary = summary

    def __call__(self, req):
        return Reply(self.summary, 10, 10) if req.role == "writer" else super().__call__(req)


def _run(tmp_path, backend, idea=IDEAS[0], seed=3, controls=True):
    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=POP, out_dir=tmp_path, seed=seed, per_segment=5,
                            controls=controls, references_dir=ROOT / "fixtures" / "reference")
    return run_mod.run(cfg, g.Gateway(backend=backend, budget=g.Budget(usd=20.0))).report


def test_a_report_whose_summary_reverses_the_ranking_is_blocked(tmp_path):
    lie = "done-for-you has the highest purchase intent of the offers tested, clearly ahead of self-serve [C1]."
    rep = _run(tmp_path, Writer(lie))
    assert [a["arm"] for a in rep["arms"]] == ["self-serve", "done-for-you"]
    assert rep["status"] == rep["judge"]["status"] == "blocked"
    (why,) = rep["judge"]["reasons"]
    assert "ranks done-for-you number 1 of 2, but this run ranks it number 2" in why


@pytest.mark.parametrize("idea", [*IDEAS, ROOT / "scripts" / "mock_ideas" / "mid-scale-bookkeeper.md"],
                         ids=lambda p: p.stem)
def test_the_mock_writer_s_own_summaries_are_not_blocked(tmp_path, idea):
    for seed in range(3):
        rep = _run(tmp_path / str(seed), sim.MockSim(), idea, seed, controls=False)
        assert "has the highest mean purchase intent" in rep["summary"]
        assert judge.order_reasons(rep) == []
