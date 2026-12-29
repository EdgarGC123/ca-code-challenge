"""Review detail page (B25): 404, header fields, brand link, sanitized body."""

from datetime import datetime, timezone as dt_timezone

import pytest
from django.urls import reverse

from catalog.tests.factories import make_brand, make_review, make_site_user

pytestmark = pytest.mark.django_db

PUBLISHED = datetime(2026, 1, 5, 12, 0, tzinfo=dt_timezone.utc)


def _page(client, review):
    return client.get(reverse("catalog:review_detail", args=[review.slug])).content.decode()


def test_unknown_slug_returns_404(client):
    response = client.get(reverse("catalog:review_detail", args=["no-such-review"]))
    assert response.status_code == 404


def test_title_and_heading_show_review_title(client):
    review = make_review(title="Great claims handling")
    html = _page(client, review)
    assert "<title>Great claims handling</title>" in html
    assert "<h1>Great claims handling</h1>" in html


def test_rating_shown_as_stars_with_one_decimal(client):
    review = make_review(rating=4)
    html = _page(client, review)
    assert 'aria-label="Rating: 4 out of 5"' in html
    assert '<span class="rating-value">4.0</span>' in html
    assert html.count('class="star-full"') == 4
    assert html.count('class="star-empty"') == 1


def test_byline_shows_reviewer_name_location_and_date(client):
    reviewer = make_site_user(display_name="Jane Doe")
    review = make_review(
        reviewer=reviewer, reviewer_location="Austin, TX", published_at=PUBLISHED
    )
    html = _page(client, review)
    assert "Jane Doe, Austin, TX" in html
    assert "January 5, 2026" in html


def test_brand_link_points_back_to_brand(client):
    brand = make_brand(name="Acme Insurance", slug="acme-insurance")
    review = make_review(brand=brand)
    html = _page(client, review)
    assert '<a href="/brand/acme-insurance/">&larr; Acme Insurance</a>' in html


def test_body_is_sanitized_and_script_removed(client):
    review = make_review(body="<p>Kept</p><script>alert(1)</script><img src=x onerror=\"alert(2)\">")
    html = _page(client, review)
    assert "<p>Kept</p>" in html
    assert "<script>alert(1)</script>" not in html
    assert "onerror" not in html


def test_meta_description_comes_from_body(client):
    review = make_review(body="<p>Fast and fair service.</p>")
    html = _page(client, review)
    assert '<meta name="description" content="Fast and fair service.">' in html
