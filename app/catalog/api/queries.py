"""Queryset behind GET /api/brands/ (DEC-028, DEC-050, DEC-051).

`brand_list_queryset` filters by industry slug(s), annotates the derived
average rating and review count, and applies the `sort` allow-list.
`attach_top_reviews` adds each brand's top review with one extra query
(no N+1): the queryset carries a `top_review_id` Subquery, and the reviews
are then fetched together.
"""

from django.db.models import Avg, Count, F, OuterRef, Subquery
from rest_framework.exceptions import ValidationError

from catalog.models import Brand, Review

DEFAULT_SORT = "-average_rating"
SORT_FIELDS = ("average_rating", "review_count", "name")


def _parse_industries(value):
    if not value:
        return []
    return [slug for slug in (part.strip() for part in value.split(",")) if slug]


def _order_by(sort):
    """Turn a validated `sort` value into order_by expressions.

    Rating sorts put brands with no reviews last in both directions.
    The tiebreak is name, then id.
    """
    descending = sort.startswith("-")
    field = sort[1:] if descending else sort
    if field not in SORT_FIELDS:
        allowed = ", ".join(f"{f}, -{f}" for f in SORT_FIELDS)
        raise ValidationError({"sort": [f"Unknown sort '{sort}'. Allowed: {allowed}."]})
    expression = F(field)
    if field == "average_rating":
        primary = expression.desc(nulls_last=True) if descending else expression.asc(nulls_last=True)
    else:
        primary = expression.desc() if descending else expression.asc()
    return [primary, F("name").asc(), F("id").asc()]


def brand_list_queryset(industry=None, sort=None):
    """Brands with `average_rating`, `review_count` and `top_review_id`.

    `industry`: one slug or comma-separated slugs; blank items are ignored.
    `sort`: `average_rating`, `review_count` or `name`, optional `-` prefix;
    anything else raises a DRF ValidationError (HTTP 400).
    """
    order = _order_by(sort or DEFAULT_SORT)
    top_review = (
        Review.objects.filter(brand=OuterRef("pk"))
        .order_by("-rating", "-published_at", "-id")
        .values("id")[:1]
    )
    queryset = (
        Brand.objects.select_related("industry")
        .annotate(
            average_rating=Avg("review__rating"),
            review_count=Count("review"),
            top_review_id=Subquery(top_review),
        )
        .order_by(*order)
    )
    slugs = _parse_industries(industry)
    if slugs:
        queryset = queryset.filter(industry__slug__in=slugs)
    return queryset


def attach_top_reviews(brands):
    """Set `brand.top_review` (a Review or None) on each brand: one query."""
    brands = list(brands)
    ids = [b.top_review_id for b in brands if b.top_review_id is not None]
    reviews = Review.objects.select_related("reviewer").in_bulk(ids) if ids else {}
    for brand in brands:
        brand.top_review = reviews.get(brand.top_review_id)
    return brands
