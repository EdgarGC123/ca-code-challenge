"""Cross-page checks for the three public pages (B26).

Page-specific detail lives in test_home.py, test_brand_detail.py and
test_review_detail.py. These tests cover the status codes, the 404 template,
sanitizing across all three pages, and bounded query counts.
"""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.tests.factories import make_brand, make_review, make_site_user

pytestmark = pytest.mark.django_db

BASE_TIME = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)


def _get(client, name, *args):
    return client.get(reverse(name, args=list(args)))


def test_home_returns_200_with_recent_reviews_newest_first(client):
    make_review(title="Oldest", published_at=BASE_TIME)
    make_review(title="Middle", published_at=BASE_TIME + timedelta(days=1))
    make_review(title="Newest", published_at=BASE_TIME + timedelta(days=2))

    response = _get(client, "catalog:home")

    assert response.status_code == 200
    html = response.content.decode()
    shown = list(response.context["recent_reviews"])
    assert [r.title for r in shown] == ["Newest", "Middle", "Oldest"]
    positions = [html.index(f'<a href="/review/{r.slug}/">{r.title}</a>') for r in shown]
    assert positions == sorted(positions)


def test_brand_page_returns_200_with_computed_average_and_count(client):
    brand = make_brand(legacy_rating=Decimal("4.90"))
    for rating in (1, 2, 5):
        make_review(brand=brand, rating=rating)

    response = _get(client, "catalog:brand_detail", brand.slug)

    assert response.status_code == 200
    html = response.content.decode()
    # (1 + 2 + 5) / 3 = 2.67 -> 2.7 for display. The stored 4.90 is never shown.
    assert '<span class="rating-value">2.7</span>' in html
    assert "(3 reviews)" in html
    assert "4.90" not in html


def test_review_page_returns_200(client):
    review = make_review(title="Solid claims handling")

    response = _get(client, "catalog:review_detail", review.slug)

    assert response.status_code == 200
    assert "<h1>Solid claims handling</h1>" in response.content.decode()


def test_unknown_brand_slug_returns_404_with_custom_page(client):
    response = _get(client, "catalog:brand_detail", "no-such-brand")

    assert response.status_code == 404
    html = response.content.decode()
    assert "<h1>Page not found</h1>" in html
    assert 'href="/"' in html


def test_unknown_review_slug_returns_404_with_custom_page(client):
    response = _get(client, "catalog:review_detail", "no-such-review")

    assert response.status_code == 404
    assert "<h1>Page not found</h1>" in response.content.decode()


def test_unknown_path_returns_404_with_custom_page(client):
    response = client.get("/no/such/page/")

    assert response.status_code == 404
    assert "<h1>Page not found</h1>" in response.content.decode()


def test_script_tag_in_brand_description_does_not_reach_html(client):
    brand = make_brand(description="<p>Kept</p><script>alert(1)</script>")

    html = _get(client, "catalog:brand_detail", brand.slug).content.decode()

    assert "<p>Kept</p>" in html
    assert "<script" not in html.lower()


def test_script_tag_in_review_body_does_not_reach_review_page(client):
    review = make_review(body="<p>Kept</p><script>alert(1)</script>")

    html = _get(client, "catalog:review_detail", review.slug).content.decode()

    assert "<p>Kept</p>" in html
    assert "<script" not in html.lower()


def test_script_tag_in_review_body_does_not_reach_homepage(client):
    make_review(body="<p>Kept</p><script>alert(1)</script>")

    html = _get(client, "catalog:home").content.decode()

    # The page has its own <script> for the BrandList island (B47), so check the injected tag.
    # The sanitizer strips the tag but keeps its text, so "alert(1)" may appear as plain text.
    assert "<script>alert(1)" not in html


def test_home_query_count_is_bounded(client, django_assert_max_num_queries):
    for _ in range(6):
        make_review()
    with django_assert_max_num_queries(1):
        response = client.get(reverse("catalog:home"))
    assert response.status_code == 200


def test_brand_page_query_count_does_not_grow_with_reviews(client, django_assert_max_num_queries):
    brand = make_brand()
    make_review(brand=brand)
    # One query for the brand (with industry) and one for its reviews (with reviewer).
    with django_assert_max_num_queries(2):
        response = client.get(reverse("catalog:brand_detail", args=[brand.slug]))
    assert response.status_code == 200

    for _ in range(5):
        make_review(brand=brand, reviewer=make_site_user())
    with django_assert_max_num_queries(2):
        response = client.get(reverse("catalog:brand_detail", args=[brand.slug]))
    assert response.status_code == 200


def test_review_page_query_count_is_bounded(client, django_assert_max_num_queries):
    review = make_review()
    with django_assert_max_num_queries(1):
        response = client.get(reverse("catalog:review_detail", args=[review.slug]))
    assert response.status_code == 200
