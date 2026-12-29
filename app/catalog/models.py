"""Catalog models: industries and the thin local mirror of WordPress users.

`wp_id` is the WordPress source key used for idempotent imports and
gap-day checks (DEC-039). It is nullable so rows created natively later
are possible.
"""

import uuid

from django.db import models
from django.db.models import Q

from catalog.web_links import is_allowed_link


class Industry(models.Model):
    wp_id = models.PositiveBigIntegerField(null=True, unique=True)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)


class SiteUser(models.Model):
    """Identity mirror of a WordPress user (DEC-035).

    Named `SiteUser` so it is not confused with `django.contrib.auth`.
    No email, password, role or permissions live here: those stay in the
    auth service. Migrated rows get their UUID from the importer
    (uuid5, DEC-036); the default only applies to rows created natively.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    display_name = models.CharField(max_length=100)
    wp_id = models.PositiveBigIntegerField(null=True, unique=True)


class Brand(models.Model):
    """A brand under review (PROPOSAL §3.2, DEC-034, DEC-037, DEC-040).

    `short_description` is never written by the importer unless the WordPress
    excerpt is non-empty (DEC-052, DEC-053). `legacy_rating` is the
    hand-typed WordPress average: stored for audit, never displayed or served
    (DEC-028). There is no stored average; it is derived from reviews.
    """

    wp_id = models.PositiveBigIntegerField(null=True, unique=True)
    slug = models.SlugField(max_length=200, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField()
    short_description = models.TextField(blank=True, default="")
    industry = models.ForeignKey(Industry, on_delete=models.PROTECT)
    website_url = models.URLField(blank=True)
    founded_year = models.PositiveSmallIntegerField(null=True)
    headquarters = models.CharField(max_length=255, blank=True)
    legacy_rating = models.DecimalField(max_digits=3, decimal_places=2, null=True)
    seo_title = models.CharField(max_length=255, blank=True)
    seo_description = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(founded_year__isnull=True)
                | Q(founded_year__range=(1800, 2100)),
                name="brand_founded_year_range",
            ),
        ]

    @property
    def safe_website_url(self) -> str:
        """`website_url` only when it is http or https, else "" (F03, defence in depth)."""
        return self.website_url if is_allowed_link(self.website_url) else ""


class Review(models.Model):
    """A customer review of a brand (PROPOSAL §3.4, DEC-037, DEC-040, DEC-041).

    Ordering and listing indexes follow the query shapes: a brand's reviews
    newest first, the site-wide recent list, and rating filters per brand.
    There is no stored average rating.
    """

    wp_id = models.PositiveBigIntegerField(null=True, unique=True)
    slug = models.SlugField(max_length=200, unique=True)
    title = models.CharField(max_length=255)
    body = models.TextField()
    rating = models.PositiveSmallIntegerField()
    brand = models.ForeignKey(Brand, on_delete=models.CASCADE)
    reviewer = models.ForeignKey(SiteUser, on_delete=models.PROTECT)
    reviewer_location = models.CharField(max_length=255, blank=True)
    published_at = models.DateTimeField()
    updated_at = models.DateTimeField()

    class Meta:
        indexes = [
            models.Index(
                fields=["brand", "-published_at", "-id"],
                name="review_brand_pub_idx",
            ),
            models.Index(fields=["-published_at", "-id"], name="review_pub_idx"),
            models.Index(fields=["brand", "rating"], name="review_brand_rating_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="review_rating_range",
            ),
        ]
