"""Card text is plain text on output: no tags, entities decoded (DEC-139, CRITIQUE #3 and #18)."""

import pytest

from catalog.api.queries import attach_top_reviews, brand_list_queryset
from catalog.api.serializers import BrandCardSerializer
from catalog.tests.factories import make_brand, make_industry, make_review, make_site_user

pytestmark = pytest.mark.django_db

MARKUP = "<b>Acme</b> &amp; <i>Sons</i>"


def card_for(slug):
    brands = attach_top_reviews(brand_list_queryset())
    return next(card for card in BrandCardSerializer(brands, many=True).data if card["slug"] == slug)


def test_imported_name_and_industry_name_are_plain():
    industry = make_industry(name="Auto &amp; Home", slug="auto-home")
    make_brand(name=MARKUP, slug="plain-name", industry=industry)

    card = card_for("plain-name")

    assert card["name"] == "Acme & Sons"
    assert card["industry"]["name"] == "Auto & Home"


def test_imported_review_title_and_reviewer_name_are_plain():
    brand = make_brand(name="Reviewed", slug="reviewed")
    reviewer = make_site_user(display_name="Pat &amp; <em>Sam</em>")
    make_review(brand=brand, rating=4, title="Fast &amp; <strong>fair</strong>", slug="fast", reviewer=reviewer)

    top = card_for("reviewed")["top_review"]

    assert top["title"] == "Fast & fair"
    assert top["reviewer_name"] == "Pat & Sam"


def test_stored_short_description_with_markup_is_returned_plain():
    make_brand(name="Editor", slug="editor", short_description="<p>Quick &amp; <em>easy</em>.</p>")

    assert card_for("editor")["short_description"] == "Quick & easy."


def test_short_description_that_is_only_tags_falls_back_to_description():
    make_brand(
        name="Tags Only",
        slug="tags-only",
        short_description="<p></p>",
        description="<p>From the body.</p>",
    )

    assert card_for("tags-only")["short_description"] == "From the body."


def test_no_card_text_field_carries_a_tag_or_raw_entity():
    industry = make_industry(name="Insurance", slug="insurance")
    brand = make_brand(name=MARKUP, slug="all-text", industry=industry, short_description=MARKUP)
    reviewer = make_site_user(display_name="Pat &amp; Sam")
    make_review(brand=brand, rating=5, title=MARKUP, slug="all-text-review", reviewer=reviewer, body=MARKUP)

    card = card_for("all-text")
    texts = [
        card["name"],
        card["short_description"],
        card["top_review"]["title"],
        card["top_review"]["reviewer_name"],
        card["top_review"]["snippet"],
    ]
    for text in texts:
        assert "<" not in text, text
        assert "&amp;" not in text, text
