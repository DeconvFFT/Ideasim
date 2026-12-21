"""The verdict against the reference ideas can say yes as well as no (audit-1).

Every fixture idea gets a NO on the mock, so a controls.py that always said "below known-good median" passed the suite,
and the test that "catches" the bad idea proved nothing about telling it from a good one. Here one idea has to come out
above the median beside the bad one that has to come out below.

No fixture idea can do it. The mock answers on five levels: (advantages - drawbacks) / (both + 1) over the words it
knows, less 0.2 when the offer names a dollar amount and the persona is price sensitive, a little more for early
adopters and those with money to spend, and give or take 0.25 for each persona. The known-good ideas score three to six
advantages, no drawback and no dollar amount, so nearly every persona gives them the top answer. Pocket Bookkeeper
scores six and no drawback, but it says "$12 a month", and that costs it a level with some price-sensitive personas.

So the strong idea is Pocket Bookkeeper with its price described as the known-good ideas describe theirs, without an
amount. Not one word the mock counts as an advantage is added. It earns the top answer from every persona: 6 / 7 less
the worst 0.25 is still on the top level, which the four known-good ideas with five advantages or fewer can just miss.

The seeds are the five of 0 to 39 at which the known-good median is below the most these personas can give. At the
other 35 it sits on that ceiling and no idea can be above it, which is a limit of the mock and not of the verdict."""
from __future__ import annotations

from pathlib import Path

import pytest

from ideasim import gateway as g, run as run_mod, sim

ROOT = Path(__file__).resolve().parent.parent
IDEAS = ROOT / "fixtures" / "ideas"
ROOM = (2, 15, 21, 25, 31)
YES, NO = "above known-good median", "below known-good median"


def _run(tmp_path, idea: Path, seed: int) -> tuple[dict, str]:
    gw = g.Gateway(backend=sim.MockSim(), budget=g.Budget(usd=20.0))
    cfg = run_mod.RunConfig(idea_path=idea, grounding_path=ROOT / "fixtures" / "grounding" / "demo_population.csv",
                            out_dir=tmp_path / idea.stem, seed=seed, per_segment=5, controls=True,
                            references_dir=ROOT / "fixtures" / "reference")
    res = run_mod.run(cfg, gw)
    text = (tmp_path / idea.stem / res.report["run_id"] / "report.md").read_text()
    return {v["arm"]: v for v in res.report["verdicts"]}, text


@pytest.fixture
def strong(tmp_path) -> Path:
    text = (IDEAS / "pocket-bookkeeper.md").read_text()
    assert text.count("then $12 a month") == 1
    path = tmp_path / "strong.md"
    path.write_text(text.replace("then $12 a month", "then one flat monthly price"))
    return path


@pytest.mark.parametrize("seed", ROOM)
def test_a_strong_idea_gets_a_yes_where_the_bad_one_gets_a_no(tmp_path, strong, seed):
    good, good_md = _run(tmp_path, strong, seed)
    bad, bad_md = _run(tmp_path, IDEAS / "wifi-juicer.md", seed)
    assert good["self-serve"]["verdict"] == YES and good["self-serve"]["mean"] > good["self-serve"]["good_median"]
    assert "- self-serve: **LEAN YES**." in good_md
    assert good["done-for-you"]["verdict"] == NO and "- done-for-you: **NO**." in good_md  # one report can say both
    assert bad["main"]["verdict"] == NO and bad["main"]["mean"] < bad["main"]["good_median"]
    assert "- main: **NO**." in bad_md and "LEAN YES" not in bad_md


def test_the_bad_idea_is_marked_below_the_known_bad_median_only_when_it_is(tmp_path, strong):
    """The bad idea is about as bad as the known-bad ones, so it falls on either side of their median: 1.10 against 1.17
    at seed 21, and 1.22 against 1.10 at seed 2."""
    lower, lower_md = _run(tmp_path, IDEAS / "wifi-juicer.md", 21)
    assert lower["main"]["mean"] < lower["main"]["bad_median"]
    assert lower["main"]["below_bad_median"] is True and "also below the known-bad median" in lower_md
    higher, higher_md = _run(tmp_path, IDEAS / "wifi-juicer.md", 2)
    assert higher["main"]["mean"] > higher["main"]["bad_median"]
    assert higher["main"]["below_bad_median"] is False and "also below the known-bad median" not in higher_md
    assert _run(tmp_path, strong, 21)[0]["self-serve"]["below_bad_median"] is False
