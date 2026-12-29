"""Brand listing queryset (B29): annotations, industry filter, sort, top review."""

from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from catalog.api.queries import attach_top_reviews, brand_list_queryset
from catalog.tests.factories import make_brand, make_industry, make_review

pytestmark = pytest.mark.django_db


def names(queryset):
    return [b.name for b in queryset]


def rated(name, *ratings, **brand_fields):
    brand = make_brand(name=name, **brand_fields)
    for rating in ratings:
        make_review(brand=brand, rating=rating)
    return brand


def test_annotates_average_rating_and_review_count():
    rated("A", 5, 4)
    rated("B")
    by_name = {b.name: b for b in brand_list_queryset()}
    assert by_name["A"].average_rating == 4.5
    assert by_name["A"].review_count == 2
    assert by_name["B"].average_rating is None
    assert by_name["B"].review_count == 0


def test_default_sort_is_rating_desc_nulls_last_then_name():
    rated("Zed", 4)
    rated("Amy", 4)
    rated("None")
    rated("Top", 5)
    assert names(brand_list_queryset()) == ["Top", "Amy", "Zed", "None"]


def test_rating_ascending_still_puts_unreviewed_last():
    rated("Low", 2)
    rated("High", 5)
    rated("None")
    assert names(brand_list_queryset(sort="average_rating")) == ["Low", "High", "None"]


def test_review_count_and_name_sorts():
    rated("B", 3)
    rated("A", 3, 3)
    rated("C")
    assert names(brand_list_queryset(sort="-review_count")) == ["A", "B", "C"]
    assert names(brand_list_queryset(sort="review_count")) == ["C", "B", "A"]
    assert names(brand_list_queryset(sort="name")) == ["A", "B", "C"]
    assert names(brand_list_queryset(sort="-name")) == ["C", "B", "A"]


def test_equal_names_tiebreak_on_id():
    first = rated("Same", 3)
    second = rated("Same", 3)
    assert [b.id for b in brand_list_queryset(sort="name")] == [first.id, second.id]


@pytest.mark.parametrize("bad", ["rating", "legacy_rating", "--name", "-", "NAME", "name,review_count"])
def test_unknown_sort_raises_validation_error(bad):
    with pytest.raises(ValidationError):
        brand_list_queryset(sort=bad)


def test_industry_filter_single_multiple_and_blank_items():
    a = make_industry(slug="a")
    b = make_industry(slug="b")
    c = make_industry(slug="c")
    rated("InA", industry=a)
    rated("InB", industry=b)
    rated("InC", industry=c)
    assert names(brand_list_queryset(industry="a", sort="name")) == ["InA"]
    assert names(brand_list_queryset(industry="a,c", sort="name")) == ["InA", "InC"]
    assert names(brand_list_queryset(industry=" a, ,,b,", sort="name")) == ["InA", "InB"]
    assert names(brand_list_queryset(industry=",", sort="name")) == ["InA", "InB", "InC"]
    assert names(brand_list_queryset(industry="nope")) == []


def test_top_review_prefers_rating_then_newest_then_id(django_assert_num_queries):
    now = timezone.now()
    brand = make_brand(name="X")
    make_review(brand=brand, rating=3, published_at=now)
    old_five = make_review(brand=brand, rating=5, published_at=now - timedelta(days=5))
    new_five = make_review(brand=brand, rating=5, published_at=now - timedelta(days=1))
    other = make_brand(name="Y")
    only = make_review(brand=other, rating=2)
    make_brand(name="Z")

    with django_assert_num_queries(2):
        brands = attach_top_reviews(brand_list_queryset(sort="name"))
        tops = {b.name: b.top_review for b in brands}
        assert tops["X"].reviewer.display_name  # reviewer preloaded: no extra query

    assert tops["X"] == new_five != old_five
    assert tops["Y"] == only
    assert tops["Z"] is None
