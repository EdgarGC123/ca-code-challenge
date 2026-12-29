"""Loader tests: idempotency, mutation detection, dry-run and the short_description rule.

Records are built in the test as plain dataclasses, so no WordPress or legacy
MariaDB is needed (DEC-001, DEC-039). The idempotency and dry-run rules come
from DEC-039 and DEC-053; the excerpt rule is DEC-052 as revised by DEC-053.
"""

import uuid
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from catalog import models
from catalog.importer import records
from catalog.importer.load import load_all

pytestmark = pytest.mark.django_db

NOW = datetime(2024, 5, 1, 12, 0, tzinfo=timezone.utc)


def _records():
    """One industry, one user, two brands and two reviews: six rows in all."""
    industries = [records.Industry(wp_id=1, name="Insurance", slug="insurance")]
    users = [
        records.SiteUser(
            id=uuid.uuid5(uuid.NAMESPACE_URL, "test-user:10"),
            wp_id=10,
            display_name="Alice",
        )
    ]
    brands = [
        records.Brand(
            wp_id=100 + i,
            slug=f"brand-{i}",
            name=f"Brand {i}",
            description="Description.",
            short_description=None,  # empty excerpt: do not write (DEC-053)
            industry_wp_id=1,
            website_url="https://example.com",
            founded_year=1999,
            headquarters="Boston",
            legacy_rating=None,
            seo_title="",
            seo_description="",
            created_at=NOW,
            updated_at=NOW,
        )
        for i in range(2)
    ]
    reviews = [
        records.Review(
            wp_id=200 + i,
            slug=f"review-{i}",
            title=f"Review {i}",
            body="Body.",
            rating=4,
            brand_wp_id=100 + i,
            reviewer_wp_id=10,
            reviewer_location="",
            published_at=NOW,
            updated_at=NOW,
        )
        for i in range(2)
    ]
    return industries, users, brands, reviews


def _load(data, **kwargs):
    return load_all(*data, **kwargs)


def _table_counts():
    return {
        "industry": models.Industry.objects.count(),
        "user": models.SiteUser.objects.count(),
        "brand": models.Brand.objects.count(),
        "review": models.Review.objects.count(),
    }


def test_first_load_creates_every_row():
    result = _load(_records())

    assert {name: c.created for name, c in result.counts.items()} == {
        "industry": 1,
        "user": 1,
        "brand": 2,
        "review": 2,
    }
    assert _table_counts() == {"industry": 1, "user": 1, "brand": 2, "review": 2}


def test_second_load_of_same_data_creates_and_updates_nothing():
    _load(_records())

    result = _load(_records())

    for name, count in result.counts.items():
        assert count.created == 0, name
        assert count.updated == 0, name
        assert count.unchanged == count.read, name
        assert count.missing_from_source == 0, name
    assert _table_counts() == {"industry": 1, "user": 1, "brand": 2, "review": 2}


def test_changing_one_title_updates_exactly_one_row():
    _load(_records())
    industries, users, brands, reviews = _records()
    reviews[0] = replace(reviews[0], title="Edited title")

    result = _load((industries, users, brands, reviews))

    assert result.counts["review"].updated == 1
    assert result.counts["review"].unchanged == 1
    for name in ("industry", "user", "brand"):
        assert result.counts[name].updated == 0, name
    assert models.Review.objects.get(wp_id=200).title == "Edited title"


def test_dry_run_plans_writes_but_leaves_tables_empty():
    result = _load(_records(), dry_run=True)

    assert result.dry_run is True
    assert result.counts["brand"].created == 2
    assert _table_counts() == {"industry": 0, "user": 0, "brand": 0, "review": 0}


def test_editor_short_description_survives_reimport_when_excerpt_is_empty():
    _load(_records())
    brand = models.Brand.objects.get(wp_id=100)
    brand.short_description = "Written by an editor"
    brand.save()

    result = _load(_records())

    assert models.Brand.objects.get(wp_id=100).short_description == "Written by an editor"
    assert result.counts["brand"].updated == 0


def test_non_empty_excerpt_is_imported_over_existing_short_description():
    _load(_records())
    industries, users, brands, reviews = _records()
    brands[0] = replace(brands[0], short_description="Excerpt from WordPress")

    result = _load((industries, users, brands, reviews))

    assert models.Brand.objects.get(wp_id=100).short_description == "Excerpt from WordPress"
    assert result.counts["brand"].updated == 1
