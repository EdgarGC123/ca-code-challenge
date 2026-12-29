"""Pure tests for `transform_brands` (DEC-034, DEC-037, DEC-041, DEC-053).

No database: the transform takes plain dicts, so these run without Postgres
or MariaDB.
"""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from catalog.importer.transform import transform_brands

NAIVE_DATE = datetime(2026, 1, 5, 9, 30, 0)
ONE_INDUSTRY = [{"object_id": 7, "term_id": 3, "term_order": 0}]

FULL_META = {
    "website_url": ["  https://acme.example  "],
    "founded_year": ["1998"],
    "headquarters": ["Chicago, IL"],
    "average_rating": ["4.2"],
    "_website_url": ["field_brand_website_url"],
    "_founded_year": ["field_brand_founded_year"],
    "_headquarters": ["field_brand_headquarters"],
    "_average_rating": ["field_brand_average_rating"],
    "_yoast_wpseo_title": ["Acme | Reviews"],
    "_yoast_wpseo_metadesc": ["Acme reviews."],
}


def run(post_meta=None, industry_terms=None, **row_overrides):
    row = {
        "ID": 7,
        "post_name": "acme-insurance",
        "post_title": "Acme Insurance Co.",
        "post_content": "<p>Long text.</p>",
        "post_excerpt": "",
        "post_date_gmt": NAIVE_DATE,
        "post_modified_gmt": NAIVE_DATE,
    }
    row.update(row_overrides)
    terms = ONE_INDUSTRY if industry_terms is None else industry_terms
    return transform_brands([row], {7: post_meta or {}}, terms)


def codes(warnings):
    return [warning.code for warning in warnings]


def test_maps_all_fields_and_drops_bookkeeping_silently():
    brands, warnings = run(FULL_META)

    assert warnings == []
    assert len(brands) == 1
    brand = brands[0]
    assert (brand.wp_id, brand.slug, brand.name) == (7, "acme-insurance", "Acme Insurance Co.")
    assert brand.description == "<p>Long text.</p>"
    assert brand.industry_wp_id == 3
    assert brand.website_url == "https://acme.example"
    assert brand.founded_year == 1998
    assert brand.headquarters == "Chicago, IL"
    assert brand.legacy_rating == Decimal("4.2")
    assert (brand.seo_title, brand.seo_description) == ("Acme | Reviews", "Acme reviews.")
    assert brand.short_description is None


def test_unknown_meta_key_is_reported_and_brand_kept():
    brands, warnings = run({"_edit_lock": ["1"]})

    assert len(brands) == 1
    assert codes(warnings) == ["unknown_meta_key"]


@pytest.mark.parametrize("raw", ["abc", "1998.0", "1799", "2101", "-1", "1_998"])
def test_bad_founded_year_becomes_none_with_issue(raw):
    brands, warnings = run({"founded_year": [raw]})

    assert brands[0].founded_year is None
    assert codes(warnings) == ["bad_founded_year"]


@pytest.mark.parametrize(("raw", "expected"), [("1800", 1800), ("2100", 2100)])
def test_founded_year_bounds_are_inclusive(raw, expected):
    brands, warnings = run({"founded_year": [raw]})

    assert brands[0].founded_year == expected
    assert warnings == []


def test_empty_founded_year_is_unset_without_issue():
    brands, warnings = run({"founded_year": [""]})

    assert brands[0].founded_year is None
    assert warnings == []


@pytest.mark.parametrize("raw", ["6", "-0.5", "abc", "NaN"])
def test_bad_rating_becomes_none_with_issue(raw):
    brands, warnings = run({"average_rating": [raw]})

    assert brands[0].legacy_rating is None
    assert codes(warnings) == ["bad_rating"]


def test_brand_without_industry_is_skipped_with_issue():
    brands, warnings = run(FULL_META, industry_terms=[])

    assert brands == []
    assert codes(warnings) == ["no_industry"]


def test_multiple_industries_import_first_and_flag():
    terms = [
        {"object_id": 7, "term_id": 5, "term_order": 1},
        {"object_id": 7, "term_id": 3, "term_order": 0},
    ]
    brands, warnings = run(FULL_META, industry_terms=terms)

    assert brands[0].industry_wp_id == 3
    assert codes(warnings) == ["multiple_industries"]


def test_non_empty_excerpt_is_trimmed_into_short_description():
    brands, warnings = run(FULL_META, post_excerpt="  Short summary.  ")

    assert brands[0].short_description == "Short summary."
    assert warnings == []


def test_blank_excerpt_is_none_meaning_do_not_write():
    brands, _ = run(FULL_META, post_excerpt="   ")

    assert brands[0].short_description is None


def test_gmt_datetimes_are_tagged_utc():
    brands, _ = run(FULL_META)

    expected = datetime(2026, 1, 5, 9, 30, 0, tzinfo=timezone.utc)
    assert brands[0].created_at == expected
    assert brands[0].updated_at == expected
    assert brands[0].created_at.tzinfo is timezone.utc


def test_repeated_meta_key_is_flagged_and_first_value_used():
    brands, warnings = run({"headquarters": ["Chicago, IL", "Boston, MA"]})

    assert brands[0].headquarters == "Chicago, IL"
    assert codes(warnings) == ["duplicate_meta"]
