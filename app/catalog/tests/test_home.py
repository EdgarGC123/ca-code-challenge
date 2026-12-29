"""Homepage view (B23): hero, recent reviews, ordering, links and query count."""

from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.urls import reverse

from catalog.tests.factories import make_brand, make_review, make_site_user

pytestmark = pytest.mark.django_db

BASE_TIME = datetime(2026, 1, 1, tzinfo=dt_timezone.utc)


def test_home_renders_hero_and_recent_section(client):
    response = client.get(reverse("catalog:home"))
    assert response.status_code == 200
    html = response.content.decode()
    assert "Honest reviews of consumer brands" in html
    assert "Recent Reviews" in html


def test_home_shows_six_newest_reviews_with_id_tiebreak(client):
    # Eight reviews: five distinct dates, then three sharing one timestamp.
    created = []
    for day in range(5):
        created.append(
            make_review(title=f"Day {day}", published_at=BASE_TIME + timedelta(days=day))
        )
    tied_time = BASE_TIME + timedelta(days=10)
    for n in range(3):
        created.append(make_review(title=f"Tied {n}", published_at=tied_time))

    html = client.get(reverse("catalog:home")).content.decode()

    # Newest first: the three tied rows, higher id first, then Day 4 and Day 3.
    # Day 0-2 are beyond the six-row cap and must not appear.
    expected_titles = ["Tied 2", "Tied 1", "Tied 0", "Day 4", "Day 3", "Day 2"]
    positions = [html.index(f"<a href=\"/review/{r.slug}/\">{r.title}</a>") for r in
                 sorted(created, key=lambda r: (r.published_at, r.id), reverse=True)[:6]]
    assert positions == sorted(positions)
    for title in expected_titles:
        assert f">{title}</a>" in html
    assert ">Day 1</a>" not in html
    assert ">Day 0</a>" not in html


def test_review_card_links_to_review_and_brand(client):
    brand = make_brand(slug="acme-insurance", name="Acme Insurance")
    review = make_review(brand=brand, slug="acme-great", title="Great", rating=4)
    html = client.get(reverse("catalog:home")).content.decode()
    assert 'href="/review/acme-great/"' in html
    assert 'href="/brand/acme-insurance/"' in html
    assert "Acme Insurance" in html
    assert review.title in html


def test_review_card_shows_reviewer_and_location(client):
    reviewer = make_site_user(display_name="Jane Doe")
    make_review(reviewer=reviewer, reviewer_location="Austin, TX")
    html = client.get(reverse("catalog:home")).content.decode()
    assert "Jane Doe" in html
    assert "Austin, TX" in html


def test_home_query_count_does_not_grow_with_reviews(client, django_assert_num_queries):
    make_review()
    # Session, user and page queries are fixed. Each extra review must add no query.
    with django_assert_num_queries(1):
        client.get(reverse("catalog:home"))
    for _ in range(5):
        make_review()
    with django_assert_num_queries(1):
        client.get(reverse("catalog:home"))
