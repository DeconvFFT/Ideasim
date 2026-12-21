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
from ideasim import plan  # noqa: E402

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
])
def test_each_rule_catches_its_own_case(change):
    fine = {"rust_at_work": "no", "org_rust_use": "production", "rust_frequency": "daily", "learned_rust":
            "2018_or_before", "programming_years": "over_10", "rust_expertise": "productive"}
    assert not gen.impossible(fine)
    assert len(gen.impossible({**fine, **change})) == 1


def test_the_planner_sees_every_value_and_the_report_says_what_the_table_is():
    assert max(len(v) for v in TABLE.columns.values()) <= 20  # planner_prompt shows a column's first 20 values
    meta = json.loads(gen.DEFAULT.with_suffix(".meta.json").read_text())
    assert "published survey shares" in TABLE.fidelity and "not real people" in TABLE.fidelity
    assert "rust-lang/surveys" in TABLE.source and gen.SURVEY_COMMIT[:7] in TABLE.source
    assert "MIT" in meta["licence"]
