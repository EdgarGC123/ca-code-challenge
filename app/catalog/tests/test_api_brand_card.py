"""Brand card serializer (B30): card shape, rounding, summary fallback, top review."""

import pytest

from catalog.api.queries import attach_top_reviews, brand_list_queryset
from catalog.api.serializers import BrandCardSerializer
from catalog.tests.factories import make_brand, make_industry, make_review, make_site_user

pytestmark = pytest.mark.django_db


def cards():
    """Serialized cards keyed by brand name, built the way the list view will."""
    brands = attach_top_reviews(brand_list_queryset())
    return {card["name"]: card for card in BrandCardSerializer(brands, many=True).data}


def test_card_has_exactly_the_agreed_fields():
    make_brand(name="Only")
    assert set(cards()["Only"]) == {
        "name",
        "slug",
        "industry",
        "average_rating",
        "review_count",
        "short_description",
        "top_review",
    }


def test_industry_is_a_slug_and_name_pair():
    industry = make_industry(name="Insurance", slug="insurance")
    make_brand(name="Acme", industry=industry)
    assert cards()["Acme"]["industry"] == {"slug": "insurance", "name": "Insurance"}


def test_average_rating_rounds_half_up_to_one_decimal():
    brand = make_brand(name="Half")
    for rating in (4, 4, 4, 5):  # mean 4.25: banker's rounding would give 4.2
        make_review(brand=brand, rating=rating)
    card = cards()["Half"]
    assert card["average_rating"] == 4.3
    assert card["review_count"] == 4


def test_average_rating_is_null_and_count_zero_without_reviews():
    make_brand(name="Empty")
    card = cards()["Empty"]
    assert card["average_rating"] is None
    assert card["review_count"] == 0
    assert card["top_review"] is None


def test_stored_short_description_is_returned_as_stored():
    make_brand(name="Stored", short_description="Editor summary.", description="<p>Other.</p>")
    assert cards()["Stored"]["short_description"] == "Editor summary."


def test_blank_short_description_falls_back_to_first_paragraph_text():
    make_brand(
        name="Fallback",
        short_description="",
        description="<p>First <strong>paragraph</strong> here.</p><p>Second one.</p>",
    )
    assert cards()["Fallback"]["short_description"] == "First paragraph here."


def test_fallback_skips_a_blank_first_paragraph():
    make_brand(
        name="Blank",
        short_description="",
        description="<p>&nbsp;</p><p>Real summary.</p>",
    )
    assert cards()["Blank"]["short_description"] == "Real summary."


def test_fallback_without_paragraph_tags_uses_the_whole_text():
    make_brand(name="Plain", short_description="", description="Just words, no tags.")
    assert cards()["Plain"]["short_description"] == "Just words, no tags."


def test_fallback_is_trimmed_to_about_200_characters():
    make_brand(name="Long", short_description="", description="<p>" + "word " * 200 + "</p>")
    summary = cards()["Long"]["short_description"]
    assert summary.endswith("…")
    assert len(summary) <= 200


def test_top_review_has_the_agreed_shape_and_reviewer_name():
    brand = make_brand(name="Rated")
    reviewer = make_site_user(display_name="Pat Example")
    make_review(brand=brand, rating=2, title="Meh", slug="meh", reviewer=reviewer)
    make_review(
        brand=brand,
        rating=5,
        title="Great",
        slug="great",
        reviewer=reviewer,
        body="<p>Fast <strong>claims</strong>.</p>",
    )
    top = cards()["Rated"]["top_review"]
    assert top == {
        "title": "Great",
        "rating": 5,
        "reviewer_name": "Pat Example",
        "slug": "great",
        "snippet": "Fast claims.",
    }


def test_top_review_snippet_is_capped_at_about_160_characters():
    brand = make_brand(name="Wordy")
    make_review(brand=brand, rating=5, body="<p>" + "word " * 100 + "</p>")
    snippet = cards()["Wordy"]["top_review"]["snippet"]
    assert snippet.endswith("…")
    assert len(snippet) <= 160
