#!/usr/bin/env python3
"""Write the crates backtest's panel: Rust developers and engineering leads (owner answer 2, crates-frame.md).

Every share is the 2025 figure in the Rust project's own report on its 2025 State of Rust survey (github.com/
rust-lang/surveys, MIT OR Apache-2.0; page numbers are the PDF's; tests/rust_survey_report.py reads them off its
charts). The survey publishes one question at a time, so how two answers go together is not known: columns are drawn
apart from each other, then values are swapped between rows (which keeps every column's shares) until no row is a
person who could not exist.

Every row follows the survey's own role shares, so a segment that does not ask for managers gets as many as the survey
counted: 4.3% of respondents. The table is SURVEYED rows long for them, because managers in one domain are the
narrowest segment to expect, and a backtest asks 4 to 12 people a segment. Over 20 draws at each size (10 at 20,000):

    rows                                        480   5,000  10,000  20,000
    domains of 19 with under 4 managers        18.4     3.6     0.6       0
    domains of 19 with under 12 managers         19    15.8     8.8     1.4
    MB on disk                                 0.07     0.7     1.4     2.9
    MB in git, compressed                      0.01    0.05     0.1     0.2

A third filter on top of role and domain stays thin at any size worth keeping in git; plan.py asks who there is, once
each, and the report says so. Asking from a long table costs nothing.

Two limits come from the survey. The work, country and years-of-programming questions also went to the 8.3% of
respondents who do not use Rust (page 2), while every row here is a Rust user. The survey does not publish the split,
so nothing is corrected, and how far off the shares are is a guess. If those respondents are also 8.3% of the people
asked about Rust at work, then 43.4% of users use it for most of their coding, not 39.8%, and 21.7% never do, not
28.2%. If every one of them writes or manages software, they are 11.7% of the people asked, and it is 45.1% and 18.7%.
And people named several domains for one organisation, 3.8 on average, but a row holds one, so its column is named
one_of_the_orgs_rust_domains: the model reads a profile as "column: value", and must not take the one it sees for the
only one.

Usage: make_rust_developer_population.py [OUT.csv]   (default fixtures/grounding/rust_developer_population.csv; the
.meta.json sidecar is written next to it)
"""
import csv
import json
import random
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent.parent / "fixtures" / "grounding" / "rust_developer_population.csv"
SURVEY_COMMIT = "e8a4cb15260886c5becde1573bdf95455a973d51"
SURVEYED = 20_000  # rows, all in the survey's shares
NA = "not_applicable"
IC, LEAD, OTHER_JOB, NO_JOB = "writes_software", "manages_developers", "works_outside_software", "not_employed"

EMPLOYED = 74.9  # page 39
WORK_ROLE = {IC: 88.9 * EMPLOYED / 100, LEAD: 5.76 * EMPLOYED / 100, OTHER_JOB: 5.34 * EMPLOYED / 100,  # page 40
             NO_JOB: 25.1}
EVERYONE = {
    "rust_frequency": {"daily": 55.1, "weekly": 29.8, "monthly": 11.4, "rarely": 3.7},  # page 7
    "rust_expertise": {"productive": 56.8, "production_code_with_a_struggle": 23.3, "simple_programs": 18.2,
                       "cannot_write_rust": 1.8},  # page 8
    "learned_rust": {"2018_or_before": 15.9, "2019_or_2020": 13.1, "2021_or_2022": 20.1, "2023_or_2024": 23.6,
                     "2025": 10.3, "still_learning": 17.0},  # page 9
    "programming_years": {"over_10": 61.1, "5_to_10": 22.1, "3_to_5": 11.3, "1_to_3": 4.38, "under_1": 1.17},  # 56
    "targets_windows": {"yes": 43.3, "no": 56.7},  # this and the next two: page 15
    "targets_browser_webassembly": {"yes": 23.9, "no": 76.1},
    "targets_bare_metal": {"yes": 18.4, "no": 81.6},
    "country": {"united_states": 23.4, "germany": 13.4, "france": 6.03, "united_kingdom": 5.79, "china": 4.35,
                "canada": 3.61, "netherlands": 3.05, "australia": 2.54, "poland": 2.49, "japan": 2.41,
                "another_country": 32.93},  # page 57
}
AT_WORK = {
    "rust_at_work": {"for_most_coding": 39.8, "a_few_times_a_week": 13.2, "occasionally": 18.8, "no": 28.2},  # 41
    # page 42, without the 4.3% who work for no organisation or one that develops no software
    "org_rust_use": {"production": 48.8, "experimented": 14.8, "not_seriously_considered": 24.3, "not_sure": 7.7},
    "org_developers": {"under_10": 27.1, "11_to_49": 22.5, "50_to_99": 9.74, "100_to_500": 14.5, "500_to_1000": 7.0,
                       "1000_to_10000": 10.8, "over_10000": 8.36},  # page 47
}
ASKED = {"rust_at_work": {IC, LEAD}, "org_rust_use": {IC, LEAD, OTHER_JOB}, "org_developers": {IC, LEAD, OTHER_JOB}}
# Page 45: people ticked several, so each row holds one of its organisation's domains, drawn in proportion to the
# ticks. The ten smallest are one value, because the planner sees a column's first 20 values only.
ORG_DOMAIN = {"server_backend": 51.7, "cloud_applications": 25.7, "distributed_systems": 25.5, "networking": 23.8,
              "cloud_infrastructure": 22.9, "embedded_with_an_os": 21.7, "webassembly": 18.9, "security": 17.5,
              "embedded_bare_metal": 16.3, "data_science": 13.4, "languages_and_tools": 12.0, "web_frontend": 10.7,
              "desktop_frontend": 10.5, "databases": 10.5, "scientific_computing": 10.4, "machine_learning": 9.4,
              "iot": 9.0, "desktop_or_mobile_libraries": 9.0,
              "another_domain": 8.7 + 8.2 + 7.4 + 7.1 + 5.8 + 5.6 + 5.6 + 4.9 + 4.2 + 2.5}
LEARNED_YEARS_AGO = {"2018_or_before": 7, "2019_or_2020": 5, "2021_or_2022": 3, "2023_or_2024": 1}
PROGRAMMED_UP_TO = {"over_10": 99, "5_to_10": 10, "3_to_5": 5, "1_to_3": 3, "under_1": 1}


def impossible(r: dict) -> list[str]:
    """Why this row could not be one person; empty when it could."""
    regular = r["rust_at_work"] in ("for_most_coding", "a_few_times_a_week")
    at_work = regular or r["rust_at_work"] == "occasionally"
    rules = {
        "uses Rust at work every week where nobody has tried it":
            regular and r["org_rust_use"] == "not_seriously_considered",
        "uses Rust at work, yet is not sure whether anyone there does":
            at_work and r["org_rust_use"] == "not_sure",
        "uses Rust at work more often than at all":
            (r["rust_at_work"] == "for_most_coding" and r["rust_frequency"] != "daily")
            or (r["rust_at_work"] == "a_few_times_a_week" and r["rust_frequency"] not in ("daily", "weekly")),
        "cannot write Rust, yet uses it at work or has finished learning it":
            r["rust_expertise"] == "cannot_write_rust" and (at_work or r["learned_rust"] != "still_learning"),
        "does most of a job's coding in Rust, yet writes only simple programs":
            r["rust_at_work"] == "for_most_coding" and r["rust_expertise"] == "simple_programs",
        "is productive in Rust and still learning it":
            r["rust_expertise"] == "productive" and r["learned_rust"] == "still_learning",
        "learned Rust before learning to program":
            LEARNED_YEARS_AGO.get(r["learned_rust"], 0) >= PROGRAMMED_UP_TO[r["programming_years"]],
        "manages developers after less than three years of programming":
            r.get("work_role") == LEAD and r["programming_years"] in ("1_to_3", "under_1"),
    }
    return [why for why, broken in rules.items() if broken]


def _dealt(rng: random.Random, shares: dict, n: int) -> list[str]:
    """n values in the shares' proportions, each count within one of its exact share, in random order."""
    exact = {v: s / sum(shares.values()) * n for v, s in shares.items()}
    counts = {v: int(x) for v, x in exact.items()}
    for v in sorted(exact, key=lambda v: counts[v] - exact[v])[:n - sum(counts.values())]:
        counts[v] += 1
    out = [v for v, c in counts.items() for _ in range(c)]
    rng.shuffle(out)
    return out


def _deal(rng: random.Random, rows: list[dict], column: str, shares: dict, asked) -> None:
    group = [r for r in rows if asked(r)]
    for r in rows:
        r[column] = NA
    for r, v in zip(group, _dealt(rng, shares, len(group)), strict=True):
        r[column] = v


def _repair(rng: random.Random, rows: list[dict]) -> None:
    """Swap one column's values between two rows that were both asked it, until no row is impossible. A swap that would
    leave either row breaking more rules is undone, so a row that is fine stays fine, and one pass over the others is
    enough."""
    columns = [*EVERYONE, *AT_WORK]
    for a in [r for r in rows if impossible(r)]:
        while broken := len(impossible(a)):
            b, c = rng.choice(rows), rng.choice(columns)
            if NA in (a[c], b[c]):
                continue
            before = len(impossible(b))
            a[c], b[c] = b[c], a[c]
            if len(impossible(a)) > broken or len(impossible(b)) > before:
                a[c], b[c] = b[c], a[c]


def build(rng: random.Random) -> list[dict]:
    rows = [{"work_role": role} for role in _dealt(rng, WORK_ROLE, SURVEYED)]
    for column, shares in AT_WORK.items():
        _deal(rng, rows, column, shares, lambda r, c=column: r["work_role"] in ASKED[c])
    for column, shares in EVERYONE.items():
        _deal(rng, rows, column, shares, lambda r: True)
    _repair(rng, rows)
    _deal(rng, rows, "one_of_the_orgs_rust_domains", ORG_DOMAIN,
          lambda r: r["org_rust_use"] in ("production", "experimented"))
    return [{"id": f"r{i:05d}", **r} for i, r in enumerate(rows)]


def main(argv: list[str]) -> int:
    out = Path(argv[0]) if argv else DEFAULT
    rows = build(random.Random(20261221))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    out.with_suffix(".meta.json").write_text(json.dumps({
        "fidelity": "rows drawn from published survey shares, not real people; how the answers go together is assumed; "
                    "a row shows one of its organisation's Rust domains, where people named 3.8 on average; the "
                    "shares for work, country and years of programming also count the 8.3% of respondents who do not "
                    "use Rust, so the table may show a little too little Rust at work",
        "source": f"2025 State of Rust survey, rust-lang/surveys at {SURVEY_COMMIT[:7]}, "
                  "via scripts/make_rust_developer_population.py",
        "licence": "MIT OR Apache-2.0 (rust-lang/surveys)"}, indent=2) + "\n")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
