"""Inclusion rules I1 to I8 and the kind rule of the crates.io frame (frame section 2), fed hand-made records."""
import ast
import datetime as dt
import hashlib

import pytest

from crates_fakes import ENGLISH, detail, gh_item, readme_html, version
from crates_backtest import rules_v2 as R

L = dt.datetime(2026, 9, 20, 10, 0, tzinfo=dt.timezone.utc)


def test_rules_v2_imports_only_the_standard_library_so_its_hash_covers_its_behaviour():
    tree = ast.parse(R.RULES_PATH.read_text(encoding="utf-8"))
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "no relative imports in the frozen rules"
            mods.add(node.module.split(".")[0])
    assert mods <= {"re", "html", "datetime", "hashlib", "pathlib", "__future__"}, mods


def test_the_seen_list_is_pinned_by_hash_and_has_the_1100_crates_of_the_design():
    raw = R.SEEN_PATH.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == R.SEEN_SHA256
    seen = R.load_seen()
    assert len(seen) == 1100
    assert "a2l-parse" in seen and "fnet" in seen  # stored canonical: lower case, "_" as "-"


def test_a_changed_seen_list_is_refused(tmp_path):
    p = tmp_path / "seen_crates.txt"
    p.write_bytes(R.SEEN_PATH.read_bytes() + b"one-more\n")
    with pytest.raises(R.RulesError, match="sha256"):
        R.load_seen(p)


def test_first_version_is_the_earliest_created_yanked_or_not_whatever_the_list_order():
    vs = [version(num="0.2.0", created="2026-09-22T00:00:00Z", vid=3),
          version(num="0.1.0", created="2026-09-18T00:00:00Z", vid=2, yanked=True),
          version(num="0.1.1", created="2026-09-19T00:00:00Z", vid=4)]
    assert R.first_version(detail(versions=vs))["num"] == "0.1.0"


def test_a_record_missing_versions_is_refused_rather_than_misread():
    d = detail()
    d["crate"]["num_versions"] = 3
    with pytest.raises(R.RulesError, match="versions"):
        R.first_version(d)


@pytest.mark.parametrize("created, ok", [
    ("2026-09-17T00:00:00Z", True), ("2026-09-16T23:59:59.999999Z", False),
    ("2026-10-14T23:59:59Z", True), ("2026-10-15T00:00:00Z", False),
])
def test_i1_window_is_on_the_utc_date_of_the_first_publish(created, ok):
    v0 = version(created=created)
    assert R.i1("widget", v0, seen=frozenset())["ok"] is ok


def test_i1_extended_window_starts_on_2026_07_01():
    assert R.i1("widget", version(created="2026-07-01T00:00:00Z"), frozenset(), window=R.EXTENDED_WINDOW)["ok"]
    assert not R.i1("widget", version(created="2026-06-30T23:59:59Z"), frozenset(), window=R.EXTENDED_WINDOW)["ok"]
    assert R.EXTENDED_WINDOW[1] == R.CORE_WINDOW[1] == dt.date(2026, 10, 14)


@pytest.mark.parametrize("name", ["a2l-parse", "A2L_Parse", "a2l_parse"])
def test_i1_bars_seen_crates_whatever_their_case_or_separator(name):
    r = R.i1(name, version(), seen=R.load_seen())
    assert not r["ok"] and r["why"] == "seen during design"


@pytest.mark.parametrize("lic, ok", [
    ("MIT", True), ("MIT OR Apache-2.0", True), ("MIT/Apache-2.0", True), ("Apache-2.0 WITH LLVM-exception", True),
    ("MIT AND BSD-3-Clause", True), ("(MIT OR Apache-2.0) AND Zlib", True), ("BlueOak-1.0.0", True),
    ("0BSD OR CC0-1.0 OR MIT-0 OR BSL-1.0 OR Unlicense OR ISC OR BSD-2-Clause", True), ("mit or apache-2.0", True),
    ("(MIT OR Apache-2.0) AND Unicode-3.0", False), ("GPL-3.0-only", False), ("MPL-2.0", False), (None, False),
    ("", False), ("Apache-2.0 WITH Classpath-exception-2.0", False), ("Apache-2.0+", False),
])
def test_i2_every_spdx_identifier_must_be_on_the_permissive_list(lic, ok):
    assert R.i2(version(license=lic))["ok"] is ok


@pytest.mark.parametrize("name, repo, ok", [
    ("widget", "https://github.com/alice/widget", True),
    ("widget", "https://github.com/alice/widget.git", True),
    ("widget", "https://github.com/alice/widget/", True),
    ("widget", "https://www.github.com/alice/Widget", True),
    ("widget", "https://GitHub.com/alice/widget", True),
    ("my_tool", "https://github.com/bob/my-tool", True),
    ("widget", "https://github.com/alice/rust-widget", True),
    ("widget-rs", "https://github.com/alice/widget", True),
    ("widget", "https://github.com/alice/widget.rs", True),
    ("widget", "https://github.com/alice/widget-rust", True),
    ("widget", "https://github.com/alice/rs-widget", True),
    ("widget", "https://github.com/alice/gadget", False),
    ("widget", "https://gitlab.com/alice/widget", False),
    ("widget", None, False),
    ("widget-core", "https://github.com/alice/widget-core", False),
    ("widget_derive", "https://github.com/alice/widget_derive", False),
    ("widget-macros", "https://github.com/alice/widget-macros", False),
    ("widget-sys", "https://github.com/alice/widget-sys", False),
])
def test_i3_main_crate_of_its_own_github_repository(name, repo, ok):
    assert R.i3(name, version(crate=name, repo=repo))["ok"] is ok


def test_i3_reads_the_owner_and_repo():
    assert R.repo_of("https://github.com/Alice/widget.git") == ("Alice", "widget")
    assert R.repo_of("https://github.com/alice") is None


def test_i4_needs_a_readme_with_1000_prose_characters_and_a_description():
    v0 = version()
    assert R.i4(v0, 200, readme_html())["ok"]
    assert not R.i4(version(readme_path=None), 200, readme_html())["ok"]
    assert not R.i4(v0, 404, "")["ok"]
    assert not R.i4(version(desc="  "), 200, readme_html())["ok"]
    assert not R.i4(version(desc=None), 200, readme_html())["ok"]


def test_i4_prose_leaves_out_code_blocks_images_tags_and_urls():
    prose = "x" * 999
    assert R.prose_chars(readme_html(prose)) == len("Title ") + 999
    padded = readme_html(prose, code_lines=200, extra='<img src="a.png" alt="badge"> https://example.com/a/b/c ')
    assert R.prose_chars(padded) == R.prose_chars(readme_html(prose))
    assert R.i4(version(), 200, readme_html("y" * 994))["ok"]          # "Title " + 994 = 1000
    assert not R.i4(version(), 200, readme_html("y" * 993))["ok"]


def test_i4b_english_prose():
    assert R.i4b(readme_html())["ok"]
    assert not R.i4b(readme_html("这是一个用于查找过期文件的工具。" * 40))["ok"]
    assert not R.i4b(readme_html("The tool is fast and small."))["ok"]               # under 300 letters
    assert not R.i4b(readme_html("parser lexer tokenizer allocator buffer " * 40))["ok"]  # no stop words


def test_i4b_reads_the_markdown_form_so_code_blocks_do_not_count():
    code = "".join(f"<span>fn handler_{i}(request: Request) -> Response {{ todo!() }}</span>\n" for i in range(200))
    html = f"<p>{ENGLISH}</p><pre><code>{code}</code></pre>"
    assert R.i4b(html)["ok"]


@pytest.mark.parametrize("text", [
    "a fork of another crate", "Forked from somebody's project", "a mirror of the upstream tool", "re-upload of",
    "reupload", "formerly known as gadget", "previously called gadget", "previously published as gadget",
    "renamed from gadget", "this is a placeholder", "name reserved", "do not use", "homework", "my first crate",
    "for learning", "project template", "boilerplate", "starter kit", "dummy", "tutorial",
])
def test_i5_excludes_non_offers_in_the_description(text):
    r = R.i5("widget", version(desc=text), readme_html())
    assert not r["ok"] and r["hits"]


def test_i5_checks_the_name_and_only_the_first_600_prose_characters():
    assert not R.i5("dummy-widget", version(), readme_html())["ok"]
    late = readme_html(ENGLISH[:700] + " This is a fork of another crate.")
    assert R.i5("widget", version(), late)["ok"]
    early = readme_html("This is a fork of another crate. " + ENGLISH)
    assert not R.i5("widget", version(), early)["ok"]


def test_i5_without_a_readme_checks_name_and_description_only():
    assert R.i5("widget", version(), None)["ok"]
    assert not R.i5("widget", version(desc="A placeholder."), None)["ok"]


@pytest.mark.parametrize("num, loc, ok", [
    ("0.1.0", 100, True), ("0.1.0", 99, False), ("0.0.0", 500, False), ("0.0.0-alpha.1", 500, False),
    ("0.0.1", 500, True), ("0.1.0", None, False),
])
def test_i5b_not_a_name_reservation(num, loc, ok):
    assert R.i5b(version(num=num, loc=loc))["ok"] is ok


def test_i6_repository_created_from_2026_07_01_and_not_a_fork_unknown_kept_and_flagged():
    assert R.i6(gh_item("alice/widget", created="2026-07-01T00:00:00Z"))["ok"]
    assert not R.i6(gh_item("alice/widget", created="2026-06-30T23:59:59Z"))["ok"]
    assert not R.i6(gh_item("alice/widget", fork=True))["ok"]
    r = R.i6(None)
    assert r["ok"] and r["flag"] == "repo_unverified"


def test_i6_query_lists_up_to_8_repos_and_asks_for_forks():
    q = R.i6_query([("alice", "widget"), ("Bob", "gadget")])
    assert q == "repo:alice/widget repo:Bob/gadget fork:true"
    with pytest.raises(R.RulesError):
        R.i6_query([("o", f"r{i}") for i in range(9)])


def test_i7_one_item_per_owner_the_earliest_created_among_all_prefiltered():
    crates = [
        {"name": "b", "created_at": "2026-09-20T00:00:00Z", "repository": "https://github.com/Alice/b"},
        {"name": "a", "created_at": "2026-09-21T00:00:00Z", "repository": "https://github.com/alice/a"},
        {"name": "c", "created_at": "2026-09-19T00:00:00Z", "repository": "https://github.com/carol/c"},
        {"name": "d", "created_at": "2026-09-19T00:00:00Z", "repository": "https://github.com/carol/d"},
    ]
    assert R.i7_winners(crates) == {"b", "c"}   # same time: the lower name wins


def test_i8_bulk_publisher_counts_other_crates_in_the_30_days_before_launch():
    def crates(n, start):
        return [{"name": f"o{i}", "created_at": (start + dt.timedelta(hours=i)).isoformat()} for i in range(n)]
    v0 = version(pub_id=7)
    edge = L - dt.timedelta(days=30)
    assert R.i8("widget", v0, L, crates(9, edge))["ok"]
    r = R.i8("widget", v0, L, crates(10, edge))
    assert not r["ok"] and r["count"] == 10
    after = crates(9, edge) + [{"name": "later", "created_at": L.isoformat()}, {"name": "widget",
                                                                              "created_at": edge.isoformat()}]
    assert R.i8("widget", v0, L, after)["count"] == 9
    before = crates(9, edge) + [{"name": "old", "created_at": (edge - dt.timedelta(seconds=1)).isoformat()}]
    assert R.i8("widget", v0, L, before)["count"] == 9


def test_i8_without_a_publisher_fails():
    r = R.i8("widget", version(pub_id=None), L, [])
    assert not r["ok"] and r["why"] == "no publisher on the first version"


def test_kind_from_the_first_versions_bin_names():
    assert R.kind(version(bins=["widget"])) == "Developer tool (Rust CLI/app)"
    assert R.kind(version(bins=[])) == "Developer library (Rust)"
    v = version()
    v["bin_names"] = None
    assert R.kind(v) == "Developer library (Rust)"


def test_evaluate_a_full_record_runs_every_rule_and_names_the_kind():
    rec = {"name": "widget", "detail": detail(versions=[version(bins=["widget"])]),
           "readme_status": 200, "readme_html": readme_html(), "github": gh_item("alice/widget"),
           "user_crates": [], "i7_winner": True}
    out = R.evaluate(rec, seen=frozenset())
    assert out["eligible"] and out["kind"] == "Developer tool (Rust CLI/app)"
    assert list(out["rules"]) == ["I1", "I2", "I3", "I4", "I4b", "I5", "I5b", "I6", "I7", "I8"]
    rec["i7_winner"] = False
    assert not R.evaluate(rec, seen=frozenset())["eligible"]


def test_prefilter_is_i3_on_listing_name_and_current_repository():
    assert R.prefilter({"name": "widget", "repository": "https://github.com/alice/widget"})
    assert not R.prefilter({"name": "widget", "repository": None})
    assert not R.prefilter({"name": "widget-core", "repository": "https://github.com/alice/widget-core"})
