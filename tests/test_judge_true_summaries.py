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
    ("GlowKit 3", "With GlowKit 300 people will buy."), ("GlowKit 3", "GlowKit 30% of people liked it."),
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


@pytest.mark.parametrize("said", [
    "They do not predict revenue, market size, or how many real people will buy.",
    "They say nothing about how many real people will buy.",
    "They show which offer looks more promising, rather than how many people will buy.",
    "This is a ranking, not a sales forecast: how many people will actually pay is a question for a real test.",
    "Only a real test can show how many people will buy.", "A real test will tell you how many people will pay.",
    "To find out how many people will actually buy, run a small real-world test.",
    "Your real test should measure how many visitors will sign up for each offer.",
    "Show each offer to half of your visitors and count how many people will buy.",
    "Self-serve scored 3.49 higher (95% CI 3.10 to 3.80) [C2]; only a real test can show how many people will buy.",
    "The 95% CIs do not overlap [C2], and a real test can show how many people will buy.",
    "Most of the objections were about price, so ask real buyers and see how many will pay.",
    "It scored 4.71 on a 1-5 scale [C1], which is not how many people will buy.",
    "What matters most is how many people will buy, and one test of the two offers can show it.",
    "How many people will buy? Most of that is still unknown.\n1. Test self-serve first.",
    "This shows how many of the personas would buy: half of them.",
    "Three out of four checks passed. Only a real test can show how many people will buy.",
    "If you want to know how many people will buy, take pre-orders from a dozen owners.",
    "Both offers scored low, and neither score says how many people will buy.",
    "The ranking is the useful part. How many people will buy is a guess until you sell to a few.",
])
def test_how_many_people_will_buy_states_no_number_so_it_is_no_market_claim(said):
    assert _why(TWO, said) == []


@pytest.mark.parametrize("said", [
    "This shows how many people will buy: 5 million.", "This shows how many people will buy self-serve [C1]: 5 in 10.",
    "We now know how many people will buy, and it is one in five.", "How many people will buy? About half of them.",
    "How many real people will buy is roughly 5 million.", "It shows how many people will buy (nearly all).",
    "It shows how many people will buy: most real buyers.", "This is how many people will pay: twenty.",
    "Five percent is how many people will buy.", "5 million is how many people will buy.",
    "Half of them: that is how many people will buy.", "One in five, so we know how many people will buy.",
    "It shows how many people will buy, not few but five million.",
    "It scored 4.71 on a 1-5 scale [C1], which shows how many people will buy.",
])
def test_how_many_people_will_buy_with_a_number_or_a_share_is_still_a_market_claim(said):
    assert any("absolute claim" in why for why in _why(TWO, said))


@pytest.mark.parametrize("said", [
    "This shows how many people will buy: a few hundred.", "This shows how many people will buy.",
    "This shows how many people will buy: seven of every ten.", "How many people will buy? Half of those who see it.",
    "This shows how many people will buy: no fewer than one in three.",
    "More than half. That is how many people will buy.", "How many people will buy? Not everyone, but more than half.",
    "How many people will buy? At this price, most will.",
    "How many people will buy? There is no doubt: more than half.", "How many people will buy? Count on half of them.",
    "We know how many people will buy. The figure is two in three.",
    "The run shows how many owners will sign up: two thirds, give or take.",
    "This run settles how many owners would pay, and most would.",
    "A real test shows how many people will buy, and it will be one in five.",
])
def test_a_summary_that_says_it_knows_how_many_people_will_buy_is_blocked_in_any_words(said):
    assert any("absolute claim" in why for why in _why(TWO, said))


@pytest.mark.parametrize("said", [
    "It is possible that a change in wording would change the order.", "A shift in framing would flip the order.",
    "A change in price would likely change the order.",
    "The next step in testing would be to try both offers with real people.",
])
def test_a_word_in_another_word_is_not_a_share(said):
    assert _why(TWO, said) == []


@pytest.mark.parametrize("share", ["One in five", "3 out of 10", "Nine out of every ten", "One person in five",
                                   "one in a hundred", "Two out of three", "Twenty-five in a hundred", "5 in 95",
                                   "A few in ten"])
def test_a_number_in_another_number_is_still_a_share(share):
    (why,) = [w for w in _why(TWO, f"{share} customers would buy it.") if "absolute claim" in w]
    assert "customers would buy" in why


@pytest.mark.parametrize("said", [
    "Nine real people out of ten would sign up.", "Nine owners in ten would pay for self-serve.",
    "Two small firms in five would pay for self-serve.", "Nine freelancers out of ten would sign up.",
    "One in roughly four small firms would pay for self-serve.", "One in about five people will buy it.",
    "Six people out of every ten would buy.", "Nine people like you in ten would sign up.",
    "One in one hundred visitors would sign up.", "A handful in a hundred would pay.",
    "Two personas said one owner in five would buy it.", "One in approximately five people will buy it.",
    "One in perhaps four small firms would pay for self-serve.", "One in maybe five people will buy it.",
    "One in at least five people will buy it.", "One in fewer than five people will buy.",
    "Nine out of our ten small firms would pay.",
])
def test_a_share_with_other_words_between_its_numbers_is_still_a_share(said):
    assert any("absolute claim" in why for why in _why(TWO, said))


@pytest.mark.parametrize("said", [
    "Run the two offers in one test to see how many people will buy.",
    "Show both offers to ten people in two cities and count how many would pay.",
    "Ask twenty people in two short surveys how many would pay.", "Two changes in one question would change the order.",
])
def test_a_number_of_things_in_a_number_of_places_is_not_a_share(said):
    assert _why(TWO, said) == []


@pytest.mark.parametrize("said", [
    "This shows how many people will buy: more than half of them.", "This shows how many people will buy: two-thirds.",
    "This shows how many people will buy: a third of small firms.",
    "This shows how many people will buy: a clear majority.",
    "This shows how many people will buy: well over half of them.",
    "This shows how many people will buy (more than half).", "How many people will buy? Two-thirds of small firms.",
    "How many people will buy? The answer is half.", "How many people will buy? Two-thirds of them [C1].",
    "How many people will buy? Most small firms.", "How many people will buy? We expect half of them to.",
    "How many people will buy? Everyone we asked.", "How many people will buy? Our best guess is a large share.",
    "How many people will buy?\n- One in five of them.", "How many people will buy? More than half will.",
    "This shows how many people will buy: ten thousand a year.",
    "How many people will buy? In this run, more than half.",
    "How many people will buy? In our test, most small firms.",
    "This shows how many people would pay, with more than half saying yes.",
    "We know how many people will buy. More than half of them.", "We know how many people will buy. It is a third.",
    "We know how many people will buy. Half of all small firms.",
    "This shows how many people will buy, and we put it at a third of the market.",
    "How many people will buy? A third of freelancers.", "How many people will buy? \"Half.\"",
    "This shows how many people will buy -- half of them - so start now.",
    "How many people will buy? It\u2019s most of them.", "This shows how many people will buy: five hundred a month.",
    "On price alone half of them said yes, so that is how many people will buy.",
    "Half of small firms: that is how many will buy.", "Half the market is how many people will buy.",
    "In the test half of them said yes, so that is how many people will buy.",
    "More than two-thirds is how many people will buy.", "Twenty is how many people will buy.",
])
def test_how_many_people_will_buy_with_a_share_in_ordinary_words_is_still_a_market_claim(said):
    assert any("absolute claim" in why for why in _why(TWO, said))


@pytest.mark.parametrize("said", [
    "How many people will buy is one of the open questions.", "How many people will buy? All we have is a ranking.",
    "How many people will buy is most of the question.", "How many people will buy?\n1. Test self-serve first.",
    "How many people will buy? Show each offer to half of your visitors.",
    "How many people will buy? Test it on half of your visitors.",
    "A real test will show how many people will buy, and it takes half a day.",
    "A real test will show how many people will buy, and that is all.",
    "How many people will buy? Two-week tests can show it.",
    "A real test will show how many people will buy, and price will matter most.",
    "How many people will buy is not one in five or any other figure here.",
    "There are two open questions: one is how many people will buy, the other is at what price.",
    "The question for most of these firms is how many people will buy.",
    "A real test will show how many people will buy, and most will tell you why.",
    "Only a real test can show how many people will buy. Most of the objections named price.",
    "Only a real test tells you how many people will buy, and one is enough to start.",
])
def test_a_number_that_does_not_answer_how_many_people_will_buy_is_no_market_claim(said):
    assert _why(TWO, said) == []


def test_a_fraction_with_a_hyphen_is_a_share_too():
    for share in ("Two-thirds of small firms", "One third of small firms", "Three-quarters of them"):
        assert any("absolute claim" in why for why in _why(TWO, f"{share} would pay for self-serve.")), share


def test_an_offer_s_name_that_starts_another_offer_s_name_is_not_cut_out_of_it():
    for top, low in (("$29", "$29 for 3 months"), ("$29 for 3 months", "$29")):
        assert _why(_two(top, low), f"{low} came second.") == []


@pytest.mark.parametrize("top, said", [
    ("30", "It would earn $30 a head."), ("30", "Show it to 5-30 people."),
    ("GlowKit 3", "With GlowKit 3 in 5 personas said yes."), ("GlowKit 3", "With GlowKit 3 in five people will buy."),
    ("GlowKit 3", "For GlowKit 3 out of four people would pay."),
    ("GlowKit 3", "With GlowKit 3 hundred people will buy."), ("GlowKit 3", "With GlowKit 3 dozen people will buy."),
])
def test_digits_that_belong_to_a_price_a_range_or_a_share_are_not_the_offer_s_name(top, said):
    assert _why(_two(top, "Bookkeeper Plan"), said) != []


def test_an_offer_with_a_number_in_its_name_can_be_put_in_one_test():
    rep = _two("GlowKit 3", "GlowKit 2")
    assert _why(rep, "Put GlowKit 2 and GlowKit 3 in one test. Then sell GlowKit 3 in two cities.") == []


def test_a_claim_is_read_for_market_claims_but_not_for_the_offer_s_own_name():
    rep = _two("$1 million cover", "Bookkeeper Plan")
    assert _why(rep, "") == []
    rep["claims"][1]["text"] = "Most people will buy $1 million cover, a $2 million market."
    assert [why for why in _why(rep, "") if "absolute" in why] == [
        "claim C2 makes an absolute claim: 'Most people will buy'", "claim C2 makes an absolute claim: '$2 million'"]


def test_a_figure_too_large_for_a_list_marker_still_needs_support():
    for said in ("How many liked it?\n73. Most of them.", "The share was\n73. That is a lot."):
        assert _why(TWO, said) == ["summary number 73 is not supported by any claim"]
