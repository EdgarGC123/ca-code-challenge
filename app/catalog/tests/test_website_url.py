"""Website links are http or https only (F03, DEC-015).

Pure tests: no database. The importer drops anything else with a warning,
never an error, so the brand still imports.
"""

from datetime import datetime

import pytest

from catalog.importer.transform import transform_brands
from catalog.web_links import is_allowed_link

NAIVE_DATE = datetime(2026, 1, 5, 9, 30, 0)
ONE_INDUSTRY = [{"object_id": 7, "term_id": 3, "term_order": 0}]


def import_website(raw):
    row = {
        "ID": 7,
        "post_name": "acme-insurance",
        "post_title": "Acme Insurance Co.",
        "post_content": "<p>Long text.</p>",
        "post_excerpt": "",
        "post_date_gmt": NAIVE_DATE,
        "post_modified_gmt": NAIVE_DATE,
    }
    meta = {7: {"website_url": [raw]}}
    return transform_brands([row], meta, ONE_INDUSTRY)


@pytest.mark.parametrize(
    "raw",
    [
        "https://acme.example",
        "http://acme.example/path?q=1",
        "HTTPS://ACME.EXAMPLE",
    ],
)
def test_http_and_https_links_are_kept_without_warning(raw):
    brands, warnings = import_website(raw)

    assert brands[0].website_url == raw
    assert warnings == []


@pytest.mark.parametrize(
    "raw",
    [
        "javascript:alert(1)",
        "JaVaScRiPt:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://acme.example/file",
        "acme.example",
        "http://[::1",
    ],
)
def test_other_schemes_are_blanked_with_warning_and_brand_kept(raw):
    brands, warnings = import_website(raw)

    assert len(brands) == 1
    assert brands[0].website_url == ""
    assert [w.code for w in warnings] == ["bad_website_url"]


def test_empty_website_is_blank_without_warning():
    brands, warnings = import_website("")

    assert brands[0].website_url == ""
    assert warnings == []


@pytest.mark.parametrize(
    ("value", "allowed"),
    [
        ("https://acme.example", True),
        ("http://acme.example", True),
        ("javascript:alert(1)", False),
        ("data:text/html,x", False),
        ("", False),
        ("//acme.example", False),
    ],
)
def test_is_allowed_link(value, allowed):
    assert is_allowed_link(value) is allowed
