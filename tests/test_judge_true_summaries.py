"""True summaries the judge's trace once blocked: the owner had paid for the run, and lost the report. Each kind has
the near-by false sentence next to it, which must still be blocked."""
import pytest
from test_judge_order import TWO, Writer, _report, _run

from ideasim import judge, sim

LEAD = "{} had the highest average purchase intent of the offers tested [C1]. "


def _two(top, low):
    return _report({top: (3.19, [3.09, 3.28]), low: (2.50, [2.40, 2.60])}, {(top, low): (0.69, [0.55, 0.83])})


def _why(rep, text, lead=None):
    return judge.trace(dict(rep, summary=LEAD.format(lead or rep["arms"][0]["arm"]) + text))


NUMBERED = [("30-day trial", "Bookkeeper Plan"), ("GlowKit 3", "GlowKit 2"), ("TaxPrep 360", "20-pack"),
            ("1-on-1 Coaching", "Plan 2.0"), ("$29", "$49 a month"), ("Pro 3", "Pro 3 Plus")]


@pytest.mark.parametrize("top, low", NUMBERED)
def test_a_number_in_an_offer_s_own_name_is_not_a_figure(top, low):
    rep = _two(top, low)
    assert _why(rep, f"It scored 0.69 higher than {low} [C2]. **{top}** is the one to test first, then {low}.") == []
    assert _why(_two(low, top), f"{top} scored lower. Buyers of {low} would pay more.") == []


@pytest.mark.parametrize("said", ["30 day trial", "30-Day Trial", "30\u2011day trial", "30-day trial's",
                                  "30-day trials", "_30-day trial_", "30-day  trial"])
def test_an_offer_s_name_is_known_however_the_writer_spells_it(said):
    assert _why(_two("30-day trial", "Bookkeeper Plan"), f"Start with the {said}.") == []


@pytest.mark.parametrize("top, said", [
    ("30-day trial", "30% of personas liked it."), ("30-day trial", "It won over 30 of the personas."),
    ("30-day trial", "30 people would try the 30-day trial."), ("30-day trial", "Try the 30-day trial for 30 days."),
    ("30-day trial", "It rose by 1.30-day trial or not."), ("GlowKit 3", "GlowKit 3.5 is next."),
    ("GlowKit 3", "With GlowKit 3 million people will buy."), ("GlowKit 3", "Demand for GlowKit 3% higher."),
    ("30", "30% of people like it."), ("30", "30 people will buy it."), ("$30", "A $30 billion market."),
])
def test_the_same_digits_outside_the_name_still_need_support(top, said):
    assert _why(_two(top, "Bookkeeper Plan"), "") == []
    assert _why(_two(top, "Bookkeeper Plan"), said) != []


def test_a_claim_s_own_figures_are_still_checked_beside_a_numbered_name():
    rep = _two("30-day trial", "GlowKit 3")
    rep["claims"][1]["text"] = "30-day trial scores higher than GlowKit 3 by 3.00 (30 personas)."
    assert _why(rep, "") == ["claim C2 number 3.00 is not in its evidence", "claim C2 number 30 is not in its evidence"]


def test_a_run_on_offers_with_numbers_in_their_names_is_not_blocked(tmp_path):
    idea = tmp_path / "numbered.md"
    idea.write_text("Bookkeeping help for small firms.\n\n## Arm: 30-day trial\nA simple app that sorts receipts and "
                    "saves hours.\n\n## Arm: GlowKit 3\nA person sorts your receipts by hand. $400 a month.\n")
    rep = _run(tmp_path / "out", sim.MockSim(), idea)
    assert rep["judge"]["reasons"] == [] and rep["status"] != "blocked"
    assert any("30-day trial" in c["text"] for c in rep["claims"])


@pytest.mark.parametrize("steps", [
    "\n1. Test self-serve first [C1].\n2. Keep done-for-you as the comparison [C2].\n3. Then decide.",
    "\n1) Test self-serve first.\n2) Keep done-for-you.", "\n(1) Test self-serve first.\n(2) Keep done-for-you.",
    "\n**2. Keep done-for-you.** It is the comparison.", "\n**2.** Keep done-for-you.", "\n   - 3. Then decide.",
    "\n10. Then decide.",
])
def test_the_marker_of_a_numbered_list_is_not_a_figure(steps):
    assert _why(TWO, steps) == []


@pytest.mark.parametrize("said", ["The mean was 2. That is low.", "\n2.50 is the mean.", "\n2 of the checks failed.",
                                  "\n2. It scored 2.50.", "\n73 personas liked it.", "The mean was:\n2.",
                                  "\n100. That many liked it."])
def test_a_figure_that_only_looks_like_a_list_marker_still_needs_support(said):
    assert _why(TWO, said) != []
