"""The backtest's panel (owner answer 2 in notes/backtest/crates-frame.md: Rust developers and engineering leads)
follows the 2025 State of Rust survey's published shares, and holds no person who could not exist."""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import make_rust_developer_population as gen  # noqa: E402
from ideasim import backtest as bt, plan  # noqa: E402

TABLE = plan.Grounding.load(gen.DEFAULT)
SURVEYED = TABLE.rows[:gen.SURVEYED]
NA = "not_applicable"


def _off_by(rows, column, shares):
    """The largest gap, in rows, between a column and its published shares."""
    seen, total = Counter(r[column] for r in rows), sum(shares.values())
    assert set(seen) <= set(shares)
    return max(abs(seen[v] - s / total * len(rows)) for v, s in shares.items())


def test_the_generator_writes_the_committed_table_byte_for_byte(tmp_path):
    out = tmp_path / gen.DEFAULT.name
    subprocess.run([sys.executable, gen.__file__, str(out)], check=True, capture_output=True)
    for a in (gen.DEFAULT, gen.DEFAULT.with_suffix(".meta.json")):
        assert (tmp_path / a.name).read_bytes() == a.read_bytes()


@pytest.mark.parametrize("column", sorted(gen.EVERYONE))
def test_a_question_asked_of_everyone_keeps_its_published_shares(column):
    assert _off_by(SURVEYED, column, gen.EVERYONE[column]) < 1


@pytest.mark.parametrize("column", sorted(gen.AT_WORK))
def test_a_question_about_work_keeps_its_published_shares_among_those_asked(column):
    asked = [r for r in SURVEYED if r["work_role"] in gen.ASKED[column]]
    assert _off_by(asked, column, gen.AT_WORK[column]) < 1
    assert all(r[column] == NA for r in SURVEYED if r not in asked)


def test_the_roles_keep_their_published_shares_and_the_rest_of_the_table_is_leads():
    assert _off_by(SURVEYED, "work_role", gen.WORK_ROLE) < 1
    extra = TABLE.rows[gen.SURVEYED:]
    assert len(extra) >= 60 and {r["work_role"] for r in extra} == {"manages_developers"}


def test_no_row_is_a_person_who_could_not_exist():
    assert not [(r["id"], why) for r in TABLE.rows for why in gen.impossible(r)]


@pytest.mark.parametrize("change", [
    {"rust_at_work": "for_most_coding", "org_rust_use": "not_seriously_considered"},
    {"rust_at_work": "for_most_coding", "rust_frequency": "rarely"},
    {"learned_rust": "2018_or_before", "programming_years": "1_to_3"},
    {"learned_rust": "2021_or_2022", "rust_expertise": "cannot_write_rust"},
    {"learned_rust": "still_learning", "rust_expertise": "productive"},
    {"rust_at_work": "occasionally", "rust_expertise": "cannot_write_rust", "learned_rust": "still_learning"},
    {"rust_at_work": "occasionally", "org_rust_use": "not_sure"},
    {"rust_at_work": "for_most_coding", "rust_expertise": "simple_programs"},
    {"work_role": "manages_developers", "programming_years": "1_to_3", "learned_rust": "2025"},
    {"work_role": "manages_developers", "programming_years": "under_1", "learned_rust": "2025"},
])
def test_each_rule_catches_its_own_case(change):
    fine = {"rust_at_work": "no", "org_rust_use": "production", "rust_frequency": "daily", "learned_rust":
            "2018_or_before", "programming_years": "over_10", "rust_expertise": "productive"}
    assert not gen.impossible(fine)
    assert len(gen.impossible({**fine, **change})) == 1


@pytest.mark.parametrize("change", [
    {"rust_at_work": "occasionally", "rust_expertise": "simple_programs", "org_rust_use": "not_seriously_considered"},
    {"rust_at_work": "a_few_times_a_week", "rust_expertise": "simple_programs", "rust_frequency": "weekly"},
    {"rust_at_work": "no", "org_rust_use": "not_sure"},
    {"work_role": "manages_developers", "programming_years": "3_to_5", "learned_rust": "2025"},
    {"work_role": "writes_software", "programming_years": "1_to_3", "learned_rust": "2025"},
])
def test_the_rules_leave_the_nearest_believable_person_alone(change):
    fine = {"work_role": "writes_software", "rust_at_work": "no", "org_rust_use": "production", "rust_frequency":
            "daily", "learned_rust": "2018_or_before", "programming_years": "over_10", "rust_expertise": "productive"}
    assert not gen.impossible({**fine, **change})


@pytest.mark.parametrize("name, where", [
    ("everyone", {}),
    ("people who write Rust at work", {"rust_at_work": ["for_most_coding", "a_few_times_a_week"]}),
])
def test_a_segment_that_does_not_ask_for_managers_gets_the_survey_s_share_of_them(name, where):
    # 5.76 managers to 88.9 individual contributors, and 4.3% of all respondents (pages 39 and 40)
    asked = {r["work_role"] for r in TABLE.rows if all(r[c] in v for c, v in where.items())}
    share = gen.WORK_ROLE[gen.LEAD] / sum(gen.WORK_ROLE[role] for role in asked)
    seg = {"segments": [{"name": name, "filter": where, "n_weight": 1}]}
    drawn = [p["traits"]["work_role"] for p in plan.sample_personas(seg, TABLE, 2000, seed=1)]
    assert abs(drawn.count(gen.LEAD) / len(drawn) - share) < 0.015


def test_a_segment_of_leads_in_any_one_domain_can_be_filled():
    # The narrowest filter to expect: managers, 4.3% of the table, in one of 19 domains. A backtest asks 4 people for
    # each point of a segment's weight.
    column = _domain_column()
    leads = Counter(r[column] for r in TABLE.rows if r["work_role"] == gen.LEAD)
    assert min(leads[d] for d in gen.ORG_DOMAIN) >= bt.BacktestConfig.per_segment


def _domain_column() -> str:
    (column,) = (c for c, values in TABLE.columns.items() if "server_backend" in values)
    return column


def test_a_domain_is_shown_as_one_of_the_organisation_s_and_keeps_its_share_of_the_ticks():
    column = _domain_column()
    assert "one_of" in column  # the model reads a profile as "column: value"
    users = [r for r in TABLE.rows if r["org_rust_use"] in ("production", "experimented")]
    assert _off_by(users, column, gen.ORG_DOMAIN) < 1
    assert all(r[column] == NA for r in TABLE.rows if r not in users)


def test_the_report_s_grounding_line_says_what_the_shares_leave_out():
    assert "one of" in TABLE.fidelity and "domains" in TABLE.fidelity
    assert "do not use Rust" in TABLE.fidelity and "8.3%" in TABLE.fidelity
    assert "do not use Rust" in " ".join(gen.__doc__.split())


def test_the_planner_sees_every_value_and_the_report_says_what_the_table_is():
    assert max(len(v) for v in TABLE.columns.values()) <= 20  # planner_prompt shows a column's first 20 values
    meta = json.loads(gen.DEFAULT.with_suffix(".meta.json").read_text())
    assert "published survey shares" in TABLE.fidelity and "not real people" in TABLE.fidelity
    assert "rust-lang/surveys" in TABLE.source and gen.SURVEY_COMMIT[:7] in TABLE.source
    assert "MIT" in meta["licence"]
