"""Server-rendered catalog pages (PROPOSAL §3, DEC-044)."""

from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlsplit

from django.shortcuts import get_object_or_404, render

from catalog.models import Brand, Review
from catalog.sanitize import plain_text

# Mirrors front-page.php: `posts_per_page => 6` on the review post type.
RECENT_REVIEW_COUNT = 6

# Mirrors the theme: cr_stars() shows one decimal place.
ONE_DECIMAL = Decimal("0.1")
# Fallback meta description length (the usual search-snippet budget).
META_DESCRIPTION_LIMIT = 160


def home(request):
    # Same ordering as the theme's get_posts() default (newest first), with
    # `-id` as the tie-breaker. select_related keeps the card to one query.
    recent_reviews = (
        Review.objects.select_related("brand", "reviewer")
        .order_by("-published_at", "-id")[:RECENT_REVIEW_COUNT]
    )
    return render(
        request,
        "catalog/home.html",
        {"recent_reviews": recent_reviews},
    )


def brand_detail(request, slug):
    """Brand page at /brand/<slug>/ (single-brand.php, DEC-044)."""
    brand = get_object_or_404(Brand.objects.select_related("industry"), slug=slug)
    # Newest first, as the theme's get_posts() does; `-id` breaks ties.
    reviews = list(
        Review.objects.filter(brand=brand)
        .select_related("reviewer")
        .order_by("-published_at", "-id")
    )

    # The customer average is computed from reviews only, never legacy_rating
    # (DEC-028). Exact Decimal math, rounded half up for display only.
    rating = None
    if reviews:
        total = sum(review.rating for review in reviews)
        rating = (Decimal(total) / Decimal(len(reviews))).quantize(
            ONE_DECIMAL, rounding=ROUND_HALF_UP
        )

    # Only http/https links reach the page (F03); anything else is not linked.
    website_url = brand.safe_website_url
    website_host = urlsplit(website_url).hostname if website_url else None

    # Fallback when no seo_description is set: the plain-text summary.
    meta_description = brand.seo_description or plain_text(
        brand.short_description or brand.description, META_DESCRIPTION_LIMIT
    )

    return render(
        request,
        "catalog/brand_detail.html",
        {
            "brand": brand,
            "reviews": reviews,
            "review_count": len(reviews),
            "rating": rating,
            "full_stars": int(rating) if rating is not None else 0,
            "website_url": website_url,
            "website_host": website_host,
            "meta_description": meta_description,
        },
    )


def review_detail(request, slug):
    """Review page at /review/<slug>/ (single-review.php, DEC-044)."""
    review = get_object_or_404(
        Review.objects.select_related("brand", "reviewer"), slug=slug
    )
    return render(
        request,
        "catalog/review_detail.html",
        {
            "review": review,
            "meta_description": plain_text(review.body, META_DESCRIPTION_LIMIT),
        },
    )
