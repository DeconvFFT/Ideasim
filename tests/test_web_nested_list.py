"""The local page renders one level of nested list, so the line under a failed control sits under it (owner decision
O23, copy round 1). The renderer's guarantees hold for nested items as for any other: every character escaped before
a tag is added, no tag with an attribute, no link, image or script, every letter kept."""
import re

from hypothesis import given, settings, strategies as st

from ideasim import web
from test_web import FRAGMENT_TAGS, audit


def test_an_item_indented_two_columns_nests_under_the_item_before_it():
    md = "- a\n  - b\n  - c\n- d\n    - e\n"
    assert web.render_markdown(md) == ("<ul><li>a<ul><li>b</li><li>c</li></ul></li><li>d<ul><li>e</li></ul></li>"
                                       "</ul>")


def test_one_level_only_however_deep_the_indent():
    md = "- a\n  - b\n    - c\n      - d\n"
    assert web.render_markdown(md) == "<ul><li>a<ul><li>b</li><li>c</li><li>d</li></ul></li></ul>"


def test_one_column_of_indent_is_not_nesting():
    assert web.render_markdown("- a\n - b\n") == "<ul><li>a</li><li>b</li></ul>"


def test_a_list_that_starts_indented_nests_only_past_its_own_first_item():
    assert web.render_markdown("  - a\n  - b\n") == "<ul><li>a</li><li>b</li></ul>"
    assert web.render_markdown("  - a\n    - b\n") == "<ul><li>a<ul><li>b</li></ul></li></ul>"


def test_a_tab_counts_as_indent():
    assert web.render_markdown("- a\n\t- b\n") == "<ul><li>a<ul><li>b</li></ul></li></ul>"


def test_a_list_without_nesting_renders_as_before():
    assert web.render_markdown("- one\n- two\n") == "<ul><li>one</li><li>two</li></ul>"


def test_a_nested_item_is_escaped_bolded_and_carries_no_attribute_or_link():
    md = ("- framing_flip: FAIL.\n"
          "  - **Yes, could change a result:** <a href=\"javascript:x\">x</a> <img src=x onerror=alert(1)> "
          "<script>alert(1)</script> [l](http://e) `c`\n")
    frag = web.render_markdown(md)
    a = audit(frag)
    assert a.tags == ["ul", "li", "ul", "li", "strong", "code"]
    assert a.attrs == [] and a.nested_ok and not a.stack and not a.other
    assert "<script" not in frag and "<a " not in frag and "<img" not in frag
    assert "&lt;script&gt;" in frag and "Yes, could change a result:" in a.text


def test_the_report_line_sits_inside_its_control_s_item():
    md = ("## Controls\n\nCONTROLS: FAIL\n- framing_flip: FAIL. self-serve, own framing\n"
          "  - **No, failed but too small to change a result:** done-for-you's LEAN YES turns NO only if its score "
          "falls 0.24 points. Worst-case shift 0.22 points (self-serve, own framing).\n"
          "- known_bad_reference: pass.\n")
    frag = web.render_markdown(md)
    assert re.search(r"<li>framing_flip: FAIL\. self-serve, own framing<ul><li><strong>No, failed but too small to "
                     r"change a result:</strong> done-for-you&#x27;s LEAN YES .*?</li></ul></li>"
                     r"<li>known_bad_reference", frag), frag


nested = st.lists(st.tuples(st.sampled_from(["", " ", "  ", "   ", "    ", "\t", "      "]),
                            st.sampled_from(["- ", "* ", "-", "# ", "| ", ""]),
                            st.text(alphabet=st.sampled_from(list("*`<>&\"'= ab1/:;!\\[]()-|#")), max_size=20)),
                  max_size=12).map(lambda rows: "\n".join(i + m + t for i, m, t in rows))


@given(nested)
@settings(max_examples=400, deadline=None)
def test_property_nested_lists_emit_only_safe_tags_nest_properly_and_keep_every_letter(md):
    a = audit(web.render_markdown(md))
    assert set(a.tags) <= FRAGMENT_TAGS
    assert a.attrs == [] and a.nested_ok and not a.stack and not a.other
    keep = re.compile(r"[^A-Za-z0-9]")
    assert keep.sub("", a.text) == keep.sub("", md)
