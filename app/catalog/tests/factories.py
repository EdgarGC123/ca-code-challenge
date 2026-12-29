"""Plain factory functions for catalog tests. No factory library (DEC-080).

Each helper saves one row with valid defaults and accepts field overrides.
Slugs and names come from a counter so repeated calls do not collide.
Passing `brand=None` or `reviewer=None` builds a row without that parent.
"""

import itertools

from django.utils import timezone

from catalog.models import Brand, Industry, Review, SiteUser

_sequence = itertools.count(1)


def _next():
    return next(_sequence)


def make_industry(**overrides):
    n = _next()
    fields = {"name": f"Industry {n}", "slug": f"industry-{n}"}
    fields.update(overrides)
    return Industry.objects.create(**fields)


def make_site_user(**overrides):
    n = _next()
    fields = {"display_name": f"User {n}"}
    fields.update(overrides)
    return SiteUser.objects.create(**fields)


def make_brand(**overrides):
    n = _next()
    now = timezone.now()
    fields = {
        "slug": f"brand-{n}",
        "name": f"Brand {n}",
        "description": "Test description.",
        "created_at": now,
        "updated_at": now,
    }
    fields.update(overrides)
    if "industry" not in fields:
        fields["industry"] = make_industry()
    return Brand.objects.create(**fields)


def make_review(**overrides):
    n = _next()
    now = timezone.now()
    fields = {
        "slug": f"review-{n}",
        "title": f"Review {n}",
        "body": "Test body.",
        "rating": 3,
        "published_at": now,
        "updated_at": now,
    }
    fields.update(overrides)
    if "brand" not in fields:
        fields["brand"] = make_brand()
    if "reviewer" not in fields:
        fields["reviewer"] = make_site_user()
    return Review.objects.create(**fields)
