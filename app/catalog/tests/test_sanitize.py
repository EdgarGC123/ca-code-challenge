"""Tests for the render-time sanitizer and plain-text helper (DEC-038). Pure: no database."""

from django.utils.safestring import SafeString

from catalog.sanitize import clean_html, plain_text, to_plain_text
from catalog.templatetags.catalog_tags import clean_html_filter


def test_allowed_formatting_is_kept():
    html_in = "<p>Fast <strong>claims</strong> and <em>clear</em> steps.</p><br>"
    out = clean_html(html_in)
    assert "<p>" in out
    assert "<strong>claims</strong>" in out
    assert "<em>clear</em>" in out
    assert "<br" in out


def test_lists_are_kept():
    out = clean_html("<ul><li>one</li></ul><ol><li>two</li></ol>")
    assert "<ul><li>one</li></ul>" in out
    assert "<ol><li>two</li></ol>" in out


def test_https_link_keeps_href():
    out = clean_html('<a href="https://example.com/x">site</a>')
    assert 'href="https://example.com/x"' in out
    assert ">site</a>" in out


def test_http_link_is_kept():
    out = clean_html('<a href="http://example.com/">site</a>')
    assert 'href="http://example.com/"' in out


def test_script_tag_and_its_content_are_removed():
    out = clean_html("<p>Hi</p><script>alert(1)</script>")
    assert "<script" not in out
    assert "alert(1)" not in out
    assert "<p>Hi</p>" in out


def test_event_handler_attributes_are_removed():
    out = clean_html('<p onclick="steal()">text</p><a href="https://x.test" onmouseover="bad()">l</a>')
    assert "onclick" not in out
    assert "onmouseover" not in out
    assert "steal()" not in out
    assert "<p>text</p>" in out


def test_javascript_url_is_removed():
    out = clean_html('<a href="javascript:alert(1)">click</a>')
    assert "javascript:" not in out
    assert "alert(1)" not in out
    assert "click" in out


def test_other_url_schemes_are_removed():
    out = clean_html('<a href="data:text/html,hi">d</a><a href="ftp://x.test/">f</a>')
    assert "data:" not in out
    assert "ftp:" not in out


def test_disallowed_tags_are_stripped_but_text_is_kept():
    out = clean_html("<div><h1>Title</h1><iframe src='https://x.test'></iframe>body</div>")
    assert "<div" not in out
    assert "<h1" not in out
    assert "<iframe" not in out
    assert "Title" in out
    assert "body" in out


def test_clean_html_returns_safe_string():
    out = clean_html("<p>ok</p>")
    assert isinstance(out, SafeString)


def test_clean_html_handles_empty_and_none():
    assert clean_html("") == ""
    assert clean_html(None) == ""


def test_template_filter_uses_the_same_rules():
    out = clean_html_filter("<p>x</p><script>bad()</script>")
    assert isinstance(out, SafeString)
    assert "<script" not in out
    assert "<p>x</p>" in out


def test_plain_text_strips_tags_and_collapses_whitespace():
    text = plain_text("<p>Fast   claims</p>\n\n<p>  and\tclear </p>", 200)
    assert text == "Fast claims and clear"


def test_plain_text_unescapes_entities():
    assert plain_text("<p>Tom &amp; Jerry</p>", 200) == "Tom & Jerry"


def test_plain_text_drops_script_content():
    assert plain_text("<p>Hi</p><script>alert(1)</script>", 200) == "Hi"


def test_plain_text_under_limit_is_unchanged():
    assert plain_text("<p>Short text</p>", 50) == "Short text"


def test_plain_text_trims_on_word_boundary_with_ellipsis():
    text = plain_text("<p>one two three four five</p>", 12)
    assert text.endswith("…")
    assert len(text) <= 12
    assert text == "one two…"


def test_plain_text_never_exceeds_limit():
    source = "<p>" + "word " * 100 + "</p>"
    for limit in (1, 5, 10, 37):
        assert len(plain_text(source, limit)) <= limit


def test_plain_text_hard_cuts_when_no_space_fits():
    text = plain_text("<p>supercalifragilistic</p>", 10)
    assert text.endswith("…")
    assert len(text) <= 10


def test_plain_text_zero_limit_is_empty():
    assert plain_text("<p>anything</p>", 0) == ""


def test_to_plain_text_strips_tags_decodes_entities_and_keeps_full_length():
    text = to_plain_text("<p>Tom &amp; Jerry</p> " + "word " * 80)
    assert text.startswith("Tom & Jerry word")
    assert text.endswith("word")
    assert "<" not in text


def test_to_plain_text_empty_and_none_are_empty():
    assert to_plain_text(None) == ""
    assert to_plain_text("<p></p>") == ""
