"""GET /api/brands/ (B32): the public contract, checked over HTTP.

Queryset and serializer details are unit-tested in test_api_brand_queries.py
and test_api_brand_card.py. These tests pin what a client sees: filters,
sort order, paging, the card shape, top review, snippets, and query count.
"""

from datetime import timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from catalog.tests.factories import make_brand, make_industry, make_review, make_site_user

pytestmark = pytest.mark.django_db

URL = reverse("catalog_api:brand_list")


def get_page(client, **params):
    response = client.get(URL, params)
    assert response.status_code == 200, response.content
    return response.json()


def names(client, **params):
    return [b["name"] for b in get_page(client, **params)["results"]]


def slugs(client, **params):
    return [b["slug"] for b in get_page(client, **params)["results"]]


def card(client, slug):
    for brand in get_page(client, page_size=50)["results"]:
        if brand["slug"] == slug:
            return brand
    raise AssertionError(f"no card for {slug}")


def rated(name, *ratings, **fields):
    brand = make_brand(name=name, **fields)
    for rating in ratings:
        make_review(brand=brand, rating=rating)
    return brand


def test_envelope_and_default_order_is_rating_desc_nulls_last(client):
    rated("Mid", 4)
    rated("Top", 5)
    rated("Unrated")

    data = get_page(client)

    assert set(data) == {"count", "next", "previous", "results"}
    assert data["count"] == 3
    assert [b["name"] for b in data["results"]] == ["Top", "Mid", "Unrated"]


@pytest.fixture
def sortable_brands():
    rated("Bravo", 3, 3)  # average 3.0, 2 reviews
    rated("Alpha", 5)  # average 5.0, 1 review
    rated("Charlie", 1, 2, 3, 4, 5)  # average 3.0, 5 reviews
    rated("Delta")  # no reviews


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("name", ["Alpha", "Bravo", "Charlie", "Delta"]),
        ("-name", ["Delta", "Charlie", "Bravo", "Alpha"]),
        ("review_count", ["Delta", "Alpha", "Bravo", "Charlie"]),
        ("-review_count", ["Charlie", "Bravo", "Alpha", "Delta"]),
        # Ties on average (Bravo and Charlie, both 3.0) fall back to name.
        ("average_rating", ["Bravo", "Charlie", "Alpha", "Delta"]),
        ("-average_rating", ["Alpha", "Bravo", "Charlie", "Delta"]),
    ],
)
def test_each_sort_in_both_directions(client, sortable_brands, sort, expected):
    assert names(client, sort=sort) == expected


def test_rating_sorts_put_unreviewed_brands_last_in_both_directions(client, sortable_brands):
    assert names(client, sort="average_rating")[-1] == "Delta"
    assert names(client, sort="-average_rating")[-1] == "Delta"


def test_equal_names_tiebreak_on_id_in_both_directions(client):
    first = rated("Twin", 4)
    second = rated("Twin", 4)
    assert slugs(client, sort="name") == [first.slug, second.slug]
    assert slugs(client, sort="-name") == [first.slug, second.slug]


@pytest.mark.parametrize("bad", ["rating", "-", "name,review_count", "NAME"])
def test_unknown_sort_is_a_400(client, bad):
    response = client.get(URL, {"sort": bad})
    assert response.status_code == 400
    assert "sort" in response.json()


def test_single_and_multi_industry_filter(client):
    a = make_industry(name="A", slug="ind-a")
    b = make_industry(name="B", slug="ind-b")
    c = make_industry(name="C", slug="ind-c")
    rated("InA", industry=a)
    rated("InB", industry=b)
    rated("InC", industry=c)

    assert names(client, industry="ind-a", sort="name") == ["InA"]
    assert names(client, industry="ind-a,ind-c", sort="name") == ["InA", "InC"]


def test_unmatched_industry_is_an_empty_200(client):
    rated("Somewhere", industry=make_industry(slug="real"))

    data = get_page(client, industry="no-such-industry")

    assert data["count"] == 0
    assert data["results"] == []


def test_page_size_is_capped_at_50(client):
    industry = make_industry()
    for i in range(51):
        make_brand(industry=industry, name=f"Bulk {i:02d}")

    data = get_page(client, page_size=500)

    assert len(data["results"]) == 50
    assert data["count"] == 51
    assert data["next"] is not None


def test_page_size_and_page_select_the_right_slice(client):
    for name in ["P1", "P2", "P3", "P4", "P5"]:
        rated(name)

    assert names(client, sort="name", page_size=2, page=2) == ["P3", "P4"]


def test_top_review_is_highest_rating_then_newest(client):
    now = timezone.now()
    brand = make_brand(name="Pick")
    make_review(brand=brand, rating=5, title="Old five", published_at=now - timedelta(days=5))
    make_review(brand=brand, rating=5, title="New five", published_at=now - timedelta(days=1))
    make_review(brand=brand, rating=4, title="Newest four", published_at=now)

    assert card(client, brand.slug)["top_review"]["title"] == "New five"


def test_full_tie_on_rating_and_date_picks_higher_id(client):
    when = timezone.now()
    brand = make_brand(name="Tie")
    make_review(brand=brand, rating=5, title="First", published_at=when)
    make_review(brand=brand, rating=5, title="Second", published_at=when)

    assert card(client, brand.slug)["top_review"]["title"] == "Second"


def test_top_review_has_the_agreed_shape(client):
    brand = make_brand(name="Shape")
    reviewer = make_site_user(display_name="Pat")
    review = make_review(brand=brand, rating=4, title="Solid", reviewer=reviewer)

    top = card(client, brand.slug)["top_review"]

    assert set(top) == {"title", "rating", "reviewer_name", "slug", "snippet"}
    assert top["title"] == "Solid"
    assert top["rating"] == 4
    assert top["reviewer_name"] == "Pat"
    assert top["slug"] == review.slug


def test_snippet_has_no_html(client):
    brand = make_brand(name="Markup")
    make_review(
        brand=brand,
        rating=4,
        body='<p>Great <strong>service</strong> and <a href="https://example.com">fast</a>.</p>',
    )

    snippet = card(client, brand.slug)["top_review"]["snippet"]

    assert snippet == "Great service and fast."
    assert "<" not in snippet and ">" not in snippet


def test_stored_short_description_wins_and_blank_falls_back(client):
    make_brand(
        slug="stored",
        name="Stored",
        description="<p>Long body text.</p>",
        short_description="Editor summary.",
    )
    make_brand(
        slug="blank",
        name="Blank",
        description="<p>First paragraph here.</p><p>Second.</p>",
        short_description="",
    )

    assert card(client, "stored")["short_description"] == "Editor summary."
    assert card(client, "blank")["short_description"] == "First paragraph here."


def test_brand_without_reviews_has_null_rating_and_top_review(client):
    make_brand(slug="lonely", name="Lonely", description="<p>Hi.</p>")

    brand = card(client, "lonely")

    assert brand["average_rating"] is None
    assert brand["review_count"] == 0
    assert brand["top_review"] is None


def _query_count(client, page_size):
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(URL, {"page_size": page_size})
    assert response.status_code == 200
    return len(ctx.captured_queries)


def test_query_count_does_not_grow_with_page_size(client):
    for i in range(5):
        brand = make_brand(industry=make_industry(), name=f"Q{i}")
        make_review(brand=brand, rating=i + 1)
        make_review(brand=brand, rating=2)

    small = _query_count(client, page_size=2)
    large = _query_count(client, page_size=50)

    assert small == large
    assert small > 0
