"""Pure tests for the review and user transforms (DEC-035, DEC-036, DEC-040, DEC-041).

Brand transform cases (founded_year, rating, industry, excerpt, UTC, unknown meta)
are in `test_transform_brands.py` (B14). No database: the transforms take plain
dicts shaped like the WordPress dump.
"""

import uuid
from datetime import datetime, timezone

import pytest
from ca_shared.identity import WP_USER_NAMESPACE, wp_user_uuid

from catalog.importer.transform import transform_reviews, transform_users

NAIVE_DATE = datetime(2026, 1, 5, 9, 30, 0)
USERS = [
    {"ID": 1, "user_login": "admin", "display_name": "Site Admin"},
    {"ID": 2, "user_login": "jane", "display_name": "Jane Doe"},
]
# Pinned identity from DEC-036 / DEC-075: uuid5(namespace, "wp-user:1").
ADMIN_UUID_PIN = "764511ba-166d-5055-9720-446d32d3567c"

BASE_META = {
    "rating": ["4"],
    "reviewer_name": ["Jane Doe"],
    "reviewer_location": ["Austin, TX"],
    "brand": ["7"],
}


def review_row(**overrides):
    row = {
        "ID": 40,
        "post_name": "jane-on-acme",
        "post_title": "Solid service",
        "post_content": "<p>Fast claims.</p>",
        "post_author": 2,
        "post_date_gmt": NAIVE_DATE,
        "post_modified_gmt": NAIVE_DATE,
    }
    row.update(overrides)
    return row


def run_review(**meta_overrides):
    meta = {**BASE_META, **meta_overrides}
    return transform_reviews([review_row()], {40: meta}, USERS)


def codes(warnings):
    return [warning.code for warning in warnings]


def test_happy_path_review_maps_fields():
    reviews, warnings = run_review()

    assert warnings == []
    assert len(reviews) == 1
    review = reviews[0]
    assert (review.wp_id, review.slug, review.title) == (40, "jane-on-acme", "Solid service")
    assert review.body == "<p>Fast claims.</p>"
    assert review.rating == 4
    assert review.brand_wp_id == 7
    assert review.reviewer_wp_id == 2
    assert review.reviewer_location == "Austin, TX"
    expected = datetime(2026, 1, 5, 9, 30, 0, tzinfo=timezone.utc)
    assert review.published_at == expected
    assert review.updated_at == expected


@pytest.mark.parametrize("raw", ["0", "6", "abc"])
def test_bad_review_rating_skips_review_with_issue(raw):
    reviews, warnings = run_review(rating=[raw])

    assert reviews == []
    assert codes(warnings) == ["bad_rating"]


@pytest.mark.parametrize("raw", ["1", "5"])
def test_review_rating_bounds_are_inclusive(raw):
    reviews, warnings = run_review(rating=[raw])

    assert len(reviews) == 1
    assert reviews[0].rating == int(raw)
    assert warnings == []


def test_users_use_uuid5_from_identity_contract():
    users, warnings = transform_users(USERS)

    assert warnings == []
    assert [user.wp_id for user in users] == [1, 2]
    assert users[0].id == uuid.uuid5(WP_USER_NAMESPACE, "wp-user:1")
    assert users[1].id == wp_user_uuid(2)
    assert all(isinstance(user.id, uuid.UUID) and user.id.version == 5 for user in users)


def test_user_uuid_matches_pinned_value_and_is_stable():
    first, _ = transform_users(USERS)
    second, _ = transform_users(USERS)

    assert str(first[0].id) == ADMIN_UUID_PIN
    assert [user.id for user in first] == [user.id for user in second]
