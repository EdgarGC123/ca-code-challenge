"""Render-time HTML sanitizing for brand and review text (DEC-038).

Stored text is kept as imported. Every render path that shows it as HTML goes
through `clean_html`, which allow-lists tags and URL schemes with nh3 and only
then marks the result safe. `plain_text` is for API snippets: it strips every
tag and returns text only.
"""

import html
import re

import nh3
from django.utils.safestring import mark_safe

ALLOWED_TAGS = {"p", "br", "strong", "em", "ul", "ol", "li", "a"}
ALLOWED_ATTRIBUTES = {"a": {"href", "rel"}}
ALLOWED_URL_SCHEMES = {"http", "https"}

_WHITESPACE = re.compile(r"\s+")


def clean_html(value):
    """Return allow-list sanitized HTML, marked safe for templates."""
    cleaned = nh3.clean(
        value or "",
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_URL_SCHEMES,
        link_rel=None,  # nh3 rejects an allowed "rel" unless we manage it ourselves
    )
    return mark_safe(cleaned)


def to_plain_text(value):
    """Strip all tags, decode entities, collapse whitespace. No length limit.

    Used for every text field the API returns and for editor writes (DEC-139),
    so stored and returned values are plain text whether they were imported or PATCHed.
    """
    text = nh3.clean(value or "", tags=set())
    return _WHITESPACE.sub(" ", html.unescape(text)).strip()


def plain_text(value, limit):
    """Strip all tags, collapse whitespace, and trim to `limit` characters.

    A trimmed result ends with an ellipsis and is cut at the last word boundary
    that fits, so the output is at most `limit` characters long.
    """
    if limit <= 0:
        return ""
    text = to_plain_text(value)
    if len(text) <= limit:
        return text
    budget = limit - 1  # room for the ellipsis
    cut = text[:budget]
    space = cut.rfind(" ")
    if space > 0:
        cut = cut[:space]
    return cut.rstrip() + "…"
