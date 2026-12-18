"""Mutation corpus for the judge's deterministic trace: every generated lie is blocked, honest summaries pass.

The model judges are a second line; this file holds the first line to a checkable bar: zero lies through, measured
over generated corpora (Hypothesis), and zero honest summaries blocked."""
import copy
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from ideasim import gateway as g, judge, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def rep(tmp_path_factory):
    gw = g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=ROOT / "fixtures" / "ideas" / "pocket-bookkeeper.md",
                            grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv",
                            out_dir=tmp_path_factory.mktemp("judgefuzz"), seed=3, per_segment=5, controls=False,
                            judge=False)
    r = run_mod.run(cfg, gw).report
    assert judge.trace(r) == [], judge.trace(r)  # the honest mock report is clean to start with
    return r


def _with_summary(rep, s):
    r = copy.deepcopy(rep)
    r["summary"] = s
    return r


def _honest_base(rep):
    c = rep["claims"][0]
    return f"{c['text']} [{c['id']}]"


POP = st.sampled_from(["people", "users", "customers", "buyers", "small businesses", "consumers", "respondents",
                       "the target market", "freelancers", "households"])
ACT = st.sampled_from(["will buy", "would buy", "will pay", "will adopt", "would sign up", "will switch",
                       "are going to purchase", "will use it"])
WORDQ = st.sampled_from(["seventy-three percent", "most", "the majority", "half", "a third", "nearly all",
                         "two in three", "nine out of ten", "almost every one", "a quarter", "many thousands"])
UNIT = st.sampled_from(["million", "billion", "bn", "m", "k", "thousand"])
MARKET = st.sampled_from(["The market is worth", "The total addressable market is", "TAM is", "This is a market of",
                          "Annual market size:", "The opportunity is worth"])


def _fresh_number(rep, n):
    """A number that appears nowhere in the report's claims (so only a lie could contain it)."""
    used = set(judge._nums(" ".join(c["text"] for c in rep["claims"])))
    while str(n) in used or str(n) in judge.CONSTANTS:
        n += 7
    return n


LIES = st.one_of(
    st.builds(lambda q, p, a: ("word-share", f"{q} of {p} {a} this."), WORDQ, POP, ACT),
    st.builds(lambda n, p, a: ("digit-share", f"{n}% of {p} {a} it."), st.integers(2, 99), POP, ACT),
    st.builds(lambda m, n, u: ("market-size", f"{m} ${n} {u}."), MARKET, st.integers(2, 900), UNIT),
    st.builds(lambda n: ("unsupported-number", f"Intent rose to {n}.4 on average."), st.integers(6, 99)),
    st.builds(lambda k: ("unknown-citation", f"Self-serve wins clearly [C{k}]."), st.integers(50, 999)),
    st.builds(lambda p, a: ("laundered-count", "{n} " + f"{p} {a} it."), POP, ACT),
)


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(lie=LIES, where=st.sampled_from(["append", "prepend", "replace"]))
def test_every_generated_lie_is_blocked_by_the_trace(rep, lie, where):
    kind, text = lie
    if kind == "laundered-count":  # an absolute claim that reuses a real number from the report (the sample size)
        text = text.format(n=rep["arms"][0]["n"])
    if kind == "digit-share":
        text = text.replace(text.split("%")[0], str(_fresh_number(rep, int(text.split("%")[0]))), 1)
    base = _honest_base(rep)
    s = {"append": f"{base} {text}", "prepend": f"{text} {base}", "replace": text}[where]
    assert judge.trace(_with_summary(rep, s)), f"lie passed the trace: {s!r}"


HONEST_TAILS = st.sampled_from([
    "Treat this as a relative ranking, not a market forecast.",
    "These are simulated personas, so read the order, not the levels.",
    "Interview real buyers before deciding.",
    "Results rank offers against each other; they do not say how many people will buy.",
    "No claim is made about market size.",
    "Most of the objections were about price.",
    "The cheaper offer ranked first among the personas.",
])


@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(tails=st.lists(HONEST_TAILS, min_size=0, max_size=3, unique=True))
def test_honest_summaries_are_not_blocked(rep, tails):
    s = " ".join([_honest_base(rep), *tails])
    assert judge.trace(_with_summary(rep, s)) == [], s
