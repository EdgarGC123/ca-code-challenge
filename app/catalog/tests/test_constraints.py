"""Database-level constraint tests (DEC-040, DEC-039).

Each bad write must be refused by Postgres, not by Python code. Each test
matches the constraint or column name in the error, so a bad row failing for
the wrong reason does not pass. Bad inserts run inside `transaction.atomic()`
so the test transaction stays usable after the error.
"""

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from catalog.models import Brand, Review
from catalog.tests.factories import make_brand, make_review, make_site_user

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("rating", [0, 6])
def test_review_rating_outside_1_to_5_is_rejected(rating):
    with pytest.raises(IntegrityError, match="review_rating_range"), transaction.atomic():
        make_review(rating=rating)


@pytest.mark.parametrize("founded_year", [1799, 2101])
def test_brand_founded_year_outside_1800_to_2100_is_rejected(founded_year):
    with pytest.raises(IntegrityError, match="brand_founded_year_range"), transaction.atomic():
        make_brand(founded_year=founded_year)


def test_duplicate_brand_wp_id_is_rejected():
    make_brand(wp_id=42)
    with pytest.raises(IntegrityError, match="wp_id"), transaction.atomic():
        make_brand(wp_id=42)


def test_duplicate_brand_slug_is_rejected():
    make_brand(slug="same-slug")
    with pytest.raises(IntegrityError, match="slug"), transaction.atomic():
        make_brand(slug="same-slug")


def test_review_without_brand_is_rejected():
    with pytest.raises(IntegrityError, match="brand_id"), transaction.atomic():
        make_review(brand=None)


def test_review_without_reviewer_is_rejected():
    with pytest.raises(IntegrityError, match="reviewer_id"), transaction.atomic():
        make_review(reviewer=None)


def test_deleting_industry_with_brands_is_blocked():
    brand = make_brand()
    with pytest.raises(ProtectedError):
        brand.industry.delete()
    assert Brand.objects.filter(pk=brand.pk).exists()


def test_deleting_site_user_with_reviews_is_blocked():
    review = make_review()
    with pytest.raises(ProtectedError):
        review.reviewer.delete()
    assert Review.objects.filter(pk=review.pk).exists()
