"""Typed records the importer passes from transform to loader (DEC-037, DEC-039).

Each record is a frozen dataclass of plain values, shaped after the Django
models in `catalog/models.py`. `wp_id` is the WordPress source key (DEC-039).
Relations are held by WordPress ID (`industry_wp_id`, `brand_wp_id`,
`reviewer_wp_id`), not by model instance, so transforms never touch the
database. The loader resolves those IDs to foreign keys.

`ImportWarning` is the issue type. Transforms return one for every value they
had to change or could not check, and the import report lists them (DEC-037).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class ImportWarning:
    entity: str  # "industry", "user", "brand" or "review"
    wp_id: int | None
    code: str  # short machine-readable label, e.g. "truncated"
    detail: str  # human-readable line for the import report


@dataclass(frozen=True)
class Industry:
    wp_id: int
    name: str
    slug: str


@dataclass(frozen=True)
class SiteUser:
    """Identity mirror of a WordPress user (DEC-035). `id` is the uuid5 from DEC-036."""

    id: uuid.UUID
    wp_id: int
    display_name: str


@dataclass(frozen=True)
class Brand:
    wp_id: int
    slug: str
    name: str
    description: str
    short_description: str | None  # None means do not write (DEC-053)
    industry_wp_id: int
    website_url: str
    founded_year: int | None
    headquarters: str
    legacy_rating: Decimal | None  # stored for audit only (DEC-028)
    seo_title: str
    seo_description: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Review:
    wp_id: int
    slug: str
    title: str
    body: str
    rating: int
    brand_wp_id: int
    reviewer_wp_id: int
    reviewer_location: str
    published_at: datetime
    updated_at: datetime
