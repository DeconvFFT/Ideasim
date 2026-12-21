"""Every share the Rust panel is drawn from is the 2025 one of the answer it stands for.

tests/data/rust_survey_2025.json holds what the survey's report draws, by page, answer and year. rust_survey_report.py
reads it off the charts (a bar's colour gives its year), so another year's number for the same answer fails here."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import make_rust_developer_population as gen  # noqa: E402

PAGES = json.loads((ROOT / "tests" / "data" / "rust_survey_2025.json").read_text())["pages"]
ANSWERS = {  # column: (page, {value: the survey's answer, or answers, it stands for})
    "rust_frequency": (7, {"daily": "Daily or nearly so", "weekly": "Weekly or nearly so",
                           "monthly": "Monthly or nearly so", "rarely": "Rarely"}),
    "rust_expertise": (8, {
        "productive": "I am productive writing Rust",
        "production_code_with_a_struggle": "I can write useful, production-ready code, but it is a struggle",
        "simple_programs": "I can write simple programs in Rust", "cannot_write_rust": "I can't write Rust code"}),
    "learned_rust": (9, {"2018_or_before": "During 2018 or before", "2019_or_2020": "During 2019 or 2020",
                         "2021_or_2022": "During 2021 or 2022", "2023_or_2024": "During 2023 or 2024",
                         "2025": "During 2025", "still_learning": "I'm still actively trying to learn Rust"}),
    "programming_years": (56, {"over_10": "> 10 years", "5_to_10": "< 10 years", "3_to_5": "< 5 years",
                               "1_to_3": "< 3 years", "under_1": "< 1 year"}),
    "targets_windows": (15, {"yes": "Windows"}),
    "targets_browser_webassembly": (15, {"yes": "WebAssembly (for browsers)"}),
    "targets_bare_metal": (15, {"yes": "Embedded platforms (bare metal)"}),
    "country": (57, {"united_states": "United States of America", "germany": "Germany", "france": "France",
                     "united_kingdom": "United Kingdom of Great Britain and Northern Ireland", "china": "China",
                     "canada": "Canada", "netherlands": "Netherlands", "australia": "Australia", "poland": "Poland",
                     "japan": "Japan"}),
    "rust_at_work": (41, {"for_most_coding": "Yes, for the majority of my coding", "no": "No",
                          "a_few_times_a_week": "Yes, a few times per week on average",
                          "occasionally": "Yes, but I only use it occasionally"}),
    "org_rust_use": (42, {
        "production": "My organisation makes non-trivial use of Rust (e.g., used in production or in significant "
                      "tooling)",
        "experimented": "My organisation has experimented with Rust or is considering using it",
        "not_seriously_considered": "My organisation has not seriously considered Rust for any use",
        "not_sure": "I am unsure whether my organisation has considered using or currently uses Rust"}),
    "org_developers": (47, {"under_10": "Under 10", "11_to_49": "11-49", "50_to_99": "50-99", "100_to_500": "100-500",
                            "500_to_1000": "500-1,000", "1000_to_10000": "1,000-10,000",
                            "over_10000": "Over 10,000"}),
}
DOMAINS = {
    "server_backend": 'Server-side or "backend" application', "cloud_applications": "Cloud computing applications",
    "distributed_systems": "Distributed systems", "networking": "Computer networking",
    "cloud_infrastructure": "Cloud computing infrastructure or utilities",
    "embedded_with_an_os": "Embedded devices (with operating systems)", "webassembly": "WebAssembly",
    "security": "Computer security", "embedded_bare_metal": "Embedded devices (bare metal)",
    "data_science": "Data science", "languages_and_tools": "Programming languages and related tools",
    "web_frontend": "Web application frontend", "desktop_frontend": "Desktop computer application frontend",
    "databases": "Database implementation", "scientific_computing": "Scientific and/or numerical computing",
    "machine_learning": "Machine learning", "iot": "IoT (Internet of Things)",
    "desktop_or_mobile_libraries": "Desktop computer or mobile phone libraries or services",
}
REST = {"no", "another_country"}  # what is left of 100% after the answers named above


def _of_2025(page: int, answers: dict) -> dict:
    return {value: PAGES[str(page)][answer]["2025"] for value, answer in answers.items()}


@pytest.mark.parametrize("column", sorted([*gen.EVERYONE, *gen.AT_WORK]))
def test_every_share_is_the_2025_one_of_its_answer(column):
    shares = {**gen.EVERYONE, **gen.AT_WORK}[column]
    want = _of_2025(*ANSWERS[column])
    rest = set(shares) - set(want)
    assert rest <= REST
    want.update({v: 100 - sum(want.values()) for v in rest})
    assert shares == pytest.approx(want)


def test_the_domain_shares_are_the_2025_ones_with_the_smallest_ten_added_up():
    want = _of_2025(45, DOMAINS)
    others = set(PAGES["45"]) - set(DOMAINS.values())
    assert len(others) == 10 and "Other" in others
    want["another_domain"] = sum(PAGES["45"][a]["2025"] for a in others)
    assert gen.ORG_DOMAIN == pytest.approx(want)


def test_the_role_shares_are_the_2025_ones_of_everyone_asked_about_work():
    employed, role = PAGES["39"], PAGES["40"]
    want = {gen.IC: "Yes, primarily as an individual contributor (i.e., non-manager)",
            gen.LEAD: "I primarily manage others who do", gen.OTHER_JOB: "No"}
    assert gen.WORK_ROLE == pytest.approx({
        **{v: role[a]["2025"] * employed["Yes"]["2025"] / 100 for v, a in want.items()},
        gen.NO_JOB: employed["No"]["2025"]})


def test_the_generator_s_figures_for_people_who_do_not_use_rust_follow_from_the_survey():
    """The survey does not say how many of the people asked about Rust at work do not use Rust, so the docstring gives
    figures for two guesses: as many as of all respondents, or every one of them. 7,319 people answered page 39 and
    5,473 answered page 40."""
    doc, at_work = " ".join(gen.__doc__.split()), gen.AT_WORK["rust_at_work"]
    not_users = 100 - PAGES["2"]["Yes, I use Rust"]["2025"]
    asked = 5473 * (1 - PAGES["40"]["No"]["2025"] / 100)
    for share in (not_users, not_users * 7319 / asked):
        assert f"{share:.1f}% of the people asked" in doc
        assert f"{at_work['for_most_coding'] / (1 - share / 100):.1f}%" in doc
        assert f"{(at_work['no'] - share) / (1 - share / 100):.1f}%" in doc
