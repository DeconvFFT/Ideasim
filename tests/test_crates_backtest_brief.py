"""The brief of frame section 6, ported from the pilot's reg/bin/brief.py with its rules unchanged.

All README text here is made up for the tests."""
import re

import pytest

from crates_fakes import ENGLISH
from crates_backtest import brief as B
from crates_backtest import rules_v2 as R
from ideasim import idea


def make(html, desc="Finds stale files in a project.", kind=R.KIND_TOOL):
    return B.make_brief("widget", "0.1.0", desc, kind, html)


def test_the_brief_opens_with_front_matter_the_main_arm_and_the_first_line():
    b = make(f"<h1>widget</h1><p>{ENGLISH}</p>", desc="  Finds stale files in a project. ")
    head = ("---\ntitle: widget\ncategory: Developer tool (Rust CLI/app)\n---\n\n## Arm: main\n\n"
            "**widget 0.1.0** (Rust crate, first release on crates.io). Finds stale files in a project.\n\n")
    assert b.text.startswith(head) and b.text.endswith("\n") and b.dropped == []
    parsed = idea.parse(b.text)
    assert (parsed.title, parsed.category, [a.name for a in parsed.arms]) == ("widget", R.KIND_TOOL, ["main"])
    assert "## widget" in b.text  # an h1 becomes a level-2 heading, as in the pilot


def test_code_blocks_are_cut_to_12_lines_and_images_badges_and_urls_are_removed():
    code = "".join(f"line {i}\n" for i in range(20))
    html = (f"<p>Intro text. See https://example.invalid/docs for more.</p>"
            f"<p><img src=\"https://img.shields.io/crates/d/widget.svg\" alt=\"downloads\"></p>"
            f"<pre><code>{code}</code></pre><p>After &amp; done.</p>")
    t = make(html).text
    assert "line 11\n...\n```" in t and "line 12" not in t
    assert "shields" not in t and "<img" not in t and "https://" not in t
    assert "After & done." in t


def test_traction_sentences_are_dropped_and_logged_but_code_is_left_alone():
    html = ("<p>It parses logs fast. It has 2,000 GitHub stars and is trending. It runs offline.</p>"
            "<pre><code>// 5k downloads in this comment stay\n</code></pre>")
    b = make(html)
    assert "It parses logs fast. It runs offline." in b.text
    assert "GitHub stars" not in b.text.split("```")[0]
    assert b.dropped == ["It has 2,000 GitHub stars and is trending."]
    assert "5k downloads in this comment stay" in b.text


def test_the_text_is_capped_at_6000_characters_at_a_line_boundary():
    html = "".join(f"<p>Paragraph {i}. {ENGLISH[:300]}</p>" for i in range(60))
    t = make(html).text
    body = t.split("crates.io). Finds stale files in a project.\n\n", 1)[1]
    assert body.endswith("\n\n[README truncated]\n")
    kept = body.removesuffix("\n\n[README truncated]\n")
    assert len(kept) <= 6000 and 6000 - len(kept) < 400  # the frame's 6,000 characters
    assert re.search(r"Paragraph \d+\.", kept.splitlines()[-1])


def test_the_markdown_is_the_same_function_rule_i4b_reads():
    assert B.html_to_md is R.html_to_md


@pytest.mark.parametrize("extra, truncated", [(0, False), (1, True)])
def test_the_cap_is_exactly_6000_characters(monkeypatch, extra, truncated):
    md = ("x" * 99 + "\n") * 60 + "y" * extra  # 6,000 characters, then one more
    monkeypatch.setattr(B, "html_to_md", lambda html: md)
    t = make("<p>stand-in</p>").text
    assert ("[README truncated]" in t) is truncated
    assert ("x" * 99 + "\n") * 59 + "x" * 99 + ("\n\n[README truncated]\n" if truncated else "\n") in t
