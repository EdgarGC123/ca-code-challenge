import re
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone
from rest_framework import serializers

from catalog.models import Brand, Industry, Review
from catalog.sanitize import plain_text, to_plain_text

# Mirrors the theme's one-decimal rating display (DEC-091, DEC-095).
ONE_DECIMAL = Decimal("0.1")
# Read-time fallback for a blank short_description (DEC-052).
SHORT_DESCRIPTION_LIMIT = 200
# Top-review snippet length (DEC-051).
SNIPPET_LIMIT = 160
# Longest editor-written short_description accepted by PATCH (DEC-052). Enforced here, not in the DB.
SHORT_DESCRIPTION_MAX_LENGTH = 300

_PARAGRAPH = re.compile(r"<p\b[^>]*>(.*?)</p\s*>", re.IGNORECASE | re.DOTALL)


class PlainTextField(serializers.CharField):
    """Read-only text that is plain on output: tags stripped, entities decoded (DEC-139).

    Imported WordPress text can hold markup or escaped entities. The API never returns
    it raw, so no client has to trust the stored string to be safe or unescaped.
    """

    def __init__(self, **kwargs):
        kwargs["read_only"] = True
        super().__init__(**kwargs)

    def to_representation(self, value):
        return to_plain_text(value)


class IndustrySerializer(serializers.ModelSerializer):
    # Supplied by the view's annotate(Count(...)); never written by a client.
    brand_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Industry
        fields = ["slug", "name", "brand_count"]


class IndustryRefSerializer(serializers.ModelSerializer):
    """The `{slug, name}` pair a brand card carries (no brand count)."""

    name = PlainTextField()

    class Meta:
        model = Industry
        fields = ["slug", "name"]


def _first_paragraph_text(html):
    """Plain text of the first non-blank <p> in `html`.

    Falls back to the whole value when there is no <p> element; trimming to the
    summary length happens in the caller.
    """
    for match in _PARAGRAPH.finditer(html or ""):
        text = plain_text(match.group(1), SHORT_DESCRIPTION_LIMIT)
        if text:
            return text
    return plain_text(html, SHORT_DESCRIPTION_LIMIT)


class TopReviewSerializer(serializers.ModelSerializer):
    """The brand's top review inside a card (DEC-051)."""

    title = PlainTextField()
    reviewer_name = PlainTextField(source="reviewer.display_name")
    snippet = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ["title", "rating", "reviewer_name", "slug", "snippet"]

    def get_snippet(self, review: Review) -> str:
        return plain_text(review.body, SNIPPET_LIMIT)


class BrandCardSerializer(serializers.ModelSerializer):
    """One row of GET /api/brands/: the card shape for `<BrandList />` (DEC-049 to DEC-053).

    Expects the queryset from `catalog.api.queries` (annotations plus
    `attach_top_reviews`). Nothing here is written by a client.
    """

    name = PlainTextField()
    industry = IndustryRefSerializer(read_only=True)
    # Annotated by the queryset: Avg is a float, Count an int.
    average_rating = serializers.SerializerMethodField()
    review_count = serializers.IntegerField(read_only=True)
    short_description = serializers.SerializerMethodField()
    top_review = TopReviewSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Brand
        fields = [
            "name",
            "slug",
            "industry",
            "average_rating",
            "review_count",
            "short_description",
            "top_review",
        ]

    def get_average_rating(self, brand: Brand) -> float | None:
        if brand.average_rating is None:
            return None
        rounded = Decimal(str(brand.average_rating)).quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)
        return float(rounded)

    def get_short_description(self, brand: Brand) -> str:
        stored = to_plain_text(brand.short_description)
        if stored:
            return stored
        return _first_paragraph_text(brand.description)


class BrandShortDescriptionSerializer(serializers.ModelSerializer):
    """Input for PATCH /api/brands/<slug>/: `short_description` is the only writable field (DEC-052).

    Trimmed and capped at SHORT_DESCRIPTION_MAX_LENGTH. Blank is allowed and clears the
    stored value, so the card falls back to the read-time summary again. Any other key in
    the body is rejected with 400 instead of being ignored, so a client cannot believe a
    change to `name` or `slug` was saved.
    """

    short_description = serializers.CharField(
        max_length=SHORT_DESCRIPTION_MAX_LENGTH,
        trim_whitespace=True,
        allow_blank=True,
        required=False,
    )

    class Meta:
        model = Brand
        fields = ["short_description"]

    def validate_short_description(self, value):
        # Stored as plain text, the same as what GET returns (DEC-139).
        return to_plain_text(value)

    def update(self, instance, validated_data):
        # A successful edit bumps updated_at (DEC-142). Set explicitly, not auto_now, so the
        # importer's WordPress timestamps are still written as they are.
        instance.short_description = validated_data.get("short_description", instance.short_description)
        instance.updated_at = timezone.now()
        instance.save(update_fields=["short_description", "updated_at"])
        return instance

    def to_internal_value(self, data):
        if isinstance(data, Mapping):
            read_only = [key for key in data if key not in self.fields]
            if read_only:
                raise serializers.ValidationError({key: ["This field is not editable."] for key in read_only})
        return super().to_internal_value(data)
