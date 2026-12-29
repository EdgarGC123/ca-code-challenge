"""Brand detail page (B24): 404, SEO fields, computed rating, review order, sanitizing."""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.tests.factories import make_brand, make_review, make_site_user

pytestmark = pytest.mark.django_db

BASE_TIME = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)


def _page(client, brand):
    return client.get(reverse("catalog:brand_detail", args=[brand.slug])).content.decode()


def test_unknown_slug_returns_404(client):
    response = client.get(reverse("catalog:brand_detail", args=["no-such-brand"]))
    assert response.status_code == 404


def test_title_uses_seo_title_when_set(client):
    brand = make_brand(name="Acme Insurance", seo_title="Acme | Reviews")
    assert "<title>Acme | Reviews</title>" in _page(client, brand)


def test_title_falls_back_to_name(client):
    brand = make_brand(name="Acme Insurance", seo_title="")
    assert "<title>Acme Insurance</title>" in _page(client, brand)


def test_meta_description_uses_seo_description_when_set(client):
    brand = make_brand(seo_description="Acme reviews from real customers.")
    assert '<meta name="description" content="Acme reviews from real customers.">' in _page(
        client, brand
    )


def test_average_is_computed_from_reviews_never_legacy_rating(client):
    brand = make_brand(legacy_rating=Decimal("4.90"))
    make_review(brand=brand, rating=2)
    make_review(brand=brand, rating=3)
    html = _page(client, brand)
    assert '<span class="rating-value">2.5</span>' in html
    assert "4.90" not in html


def test_average_rounds_half_up_for_display(client):
    # 17 / 4 = 4.25 exactly. Half up gives 4.3; banker's rounding would give 4.2.
    brand = make_brand()
    for rating in (4, 4, 4, 5):
        make_review(brand=brand, rating=rating)
    assert '<span class="rating-value">4.3</span>' in _page(client, brand)


def test_review_count_is_singular_and_plural(client):
    brand = make_brand()
    make_review(brand=brand)
    assert "(1 review)" in _page(client, brand)
    make_review(brand=brand)
    assert "(2 reviews)" in _page(client, brand)


def test_reviews_listed_newest_first_with_id_tiebreak(client):
    brand = make_brand()
    old = make_review(brand=brand, title="Old", published_at=BASE_TIME)
    tied_a = make_review(brand=brand, title="Tied A", published_at=BASE_TIME + timedelta(days=5))
    tied_b = make_review(brand=brand, title="Tied B", published_at=BASE_TIME + timedelta(days=5))
    html = _page(client, brand)
    positions = [
        html.index(f'<a href="/review/{r.slug}/">{r.title}</a>') for r in (tied_b, tied_a, old)
    ]
    assert positions == sorted(positions)


def test_other_brands_reviews_are_not_listed(client):
    brand = make_brand()
    other = make_brand(slug="other-brand")
    make_review(brand=other, title="Not for this brand")
    html = _page(client, brand)
    assert "Not for this brand" not in html
    assert "No reviews yet." in html


def test_empty_state_shows_no_reviews_and_dash_rating(client):
    brand = make_brand()
    html = _page(client, brand)
    assert "No reviews yet." in html
    assert "(0 reviews)" in html
    assert '<span class="rating-value">-</span>' in html


def test_description_is_sanitized_and_script_removed(client):
    brand = make_brand(description="<p>Kept</p><script>alert(1)</script><p>Also kept</p>")
    html = _page(client, brand)
    assert "<p>Kept</p>" in html
    assert "<p>Also kept</p>" in html
    assert "<script>alert(1)</script>" not in html


def test_review_body_is_sanitized(client):
    brand = make_brand()
    make_review(brand=brand, body='<p>Good</p><img src=x onerror="alert(1)">')
    html = _page(client, brand)
    assert "<p>Good</p>" in html
    assert "onerror" not in html


def test_hq_founded_and_website_shown(client):
    brand = make_brand(
        headquarters="Austin, TX",
        founded_year=1999,
        website_url="https://www.acme.example/path",
    )
    html = _page(client, brand)
    assert "Austin, TX" in html
    assert "1999" in html
    assert 'href="https://www.acme.example/path"' in html
    assert ">www.acme.example</a>" in html


@pytest.mark.parametrize(
    "unsafe_url",
    ["javascript:alert(1)", "data:text/html,<script>alert(1)</script>"],
)
def test_unsafe_website_url_is_not_linked(client, unsafe_url):
    brand = make_brand(website_url=unsafe_url)
    html = _page(client, brand)
    assert "Website:" not in html
    assert "javascript:" not in html
    assert "data:text/html" not in html


def test_review_shows_reviewer_name_and_location(client):
    reviewer = make_site_user(display_name="Jane Doe")
    brand = make_brand()
    make_review(brand=brand, reviewer=reviewer, reviewer_location="Austin, TX")
    html = _page(client, brand)
    assert "Jane Doe, Austin, TX" in html
