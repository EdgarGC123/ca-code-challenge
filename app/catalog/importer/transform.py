"""Pure transforms from raw WordPress rows to typed records (DEC-035, DEC-036, DEC-039).

Inputs are the plain dicts that `source.py` returns. Each transform returns
`(records, warnings)`. Nothing here touches the database or imports Django
models, so every function can be tested with plain dicts.

Every input row produces exactly one record, with exceptions that are skipped and
reported because a required foreign key or value cannot be filled: a brand with
no industry term (DEC-037), and a review with a missing or bad rating or brand,
or with an author who has no user row (DEC-040).
"""

from collections.abc import Iterable, Mapping
from datetime import timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from ca_shared.identity import wp_user_uuid
from catalog.importer.records import Brand, ImportWarning, Industry, Review, SiteUser
from catalog.web_links import is_allowed_link

# Column limits from catalog/models.py. A value over the limit is cut and warned.
INDUSTRY_NAME_MAX = 200
INDUSTRY_SLUG_MAX = 200
USER_DISPLAY_NAME_MAX = 100
BRAND_SLUG_MAX = 200
BRAND_NAME_MAX = 255
BRAND_WEBSITE_URL_MAX = 200
BRAND_HEADQUARTERS_MAX = 255
BRAND_SEO_TITLE_MAX = 255
BRAND_SEO_DESCRIPTION_MAX = 500

FOUNDED_YEAR_MIN = 1800
FOUNDED_YEAR_MAX = 2100
RATING_MIN = Decimal("0")
RATING_MAX = Decimal("5")

# Brand postmeta (DEC-034). The four ACF data fields and two Yoast fields are mapped.
# The four underscore ACF rows only point at ACF field settings and are dropped.
ACF_DATA_KEYS = frozenset({"website_url", "founded_year", "headquarters", "average_rating"})
ACF_BOOKKEEPING_KEYS = frozenset(
    {"_website_url", "_founded_year", "_headquarters", "_average_rating"}
)
YOAST_TITLE_KEY = "_yoast_wpseo_title"
YOAST_DESCRIPTION_KEY = "_yoast_wpseo_metadesc"
MAPPED_META_KEYS = ACF_DATA_KEYS | {YOAST_TITLE_KEY, YOAST_DESCRIPTION_KEY}

# Review postmeta (DEC-035, DEC-040). The four data fields are mapped. The four
# underscore ACF reference keys are dropped silently, as for brands (DEC-034).
REVIEW_RATING_MIN = 1
REVIEW_RATING_MAX = 5
REVIEW_SLUG_MAX = 200
REVIEW_TITLE_MAX = 255
REVIEW_LOCATION_MAX = 255
REVIEW_DATA_KEYS = frozenset({"rating", "reviewer_name", "reviewer_location", "brand"})
REVIEW_BOOKKEEPING_KEYS = frozenset(
    {"_rating", "_reviewer_name", "_reviewer_location", "_brand"}
)
MAPPED_REVIEW_META_KEYS = REVIEW_DATA_KEYS


def _text(value: Any) -> str:
    """Return a stripped string. NULL becomes an empty string."""
    return "" if value is None else str(value).strip()


def _fit(
    value: str,
    max_length: int,
    *,
    entity: str,
    wp_id: int,
    field: str,
    warnings: list[ImportWarning],
) -> str:
    """Cut `value` to `max_length` and record a warning when that changes it."""
    if len(value) <= max_length:
        return value
    warnings.append(
        ImportWarning(
            entity=entity,
            wp_id=wp_id,
            code="truncated",
            detail=f"{field} is {len(value)} characters; cut to {max_length}",
        )
    )
    return value[:max_length]


def transform_industries(
    rows: Iterable[Mapping[str, Any]],
) -> tuple[list[Industry], list[ImportWarning]]:
    """Turn `industry` term rows (term_id, name, slug) into Industry records."""
    industries: list[Industry] = []
    warnings: list[ImportWarning] = []
    for row in rows:
        wp_id = int(row["term_id"])
        name = _fit(
            _text(row["name"]),
            INDUSTRY_NAME_MAX,
            entity="industry",
            wp_id=wp_id,
            field="name",
            warnings=warnings,
        )
        slug = _fit(
            _text(row["slug"]),
            INDUSTRY_SLUG_MAX,
            entity="industry",
            wp_id=wp_id,
            field="slug",
            warnings=warnings,
        )
        if not name:
            warnings.append(
                ImportWarning("industry", wp_id, "blank_name", "industry name is empty")
            )
        industries.append(Industry(wp_id=wp_id, name=name, slug=slug))
    return industries, warnings


def transform_users(
    rows: Iterable[Mapping[str, Any]],
) -> tuple[list[SiteUser], list[ImportWarning]]:
    """Turn `wp_users` rows (ID, user_login, display_name) into SiteUser records.

    Every row is kept, including the admin, with no role or password data
    (DEC-035). The id is `wp_user_uuid(ID)` from `ca_shared`, the same uuid5
    the auth importer computes (DEC-036). An empty display_name falls back to
    user_login and is warned. A display_name over the column limit is cut and
    warned.
    """
    users: list[SiteUser] = []
    warnings: list[ImportWarning] = []
    for row in rows:
        wp_id = int(row["ID"])
        display_name = _text(row["display_name"])
        if not display_name:
            fallback = _text(row["user_login"])
            warnings.append(
                ImportWarning(
                    entity="user",
                    wp_id=wp_id,
                    code="blank_display_name",
                    detail=(
                        "display_name is empty; used user_login"
                        if fallback
                        else "display_name and user_login are both empty"
                    ),
                )
            )
            display_name = fallback
        display_name = _fit(
            display_name,
            USER_DISPLAY_NAME_MAX,
            entity="user",
            wp_id=wp_id,
            field="display_name",
            warnings=warnings,
        )
        users.append(SiteUser(id=wp_user_uuid(wp_id), wp_id=wp_id, display_name=display_name))
    return users, warnings


def _meta_text(
    post_meta: Mapping[str, list[Any]],
    key: str,
    *,
    wp_id: int,
    warnings: list[ImportWarning],
    entity: str = "brand",
) -> str:
    """First value of a meta key, stripped. Absent or NULL is "". A repeated key is warned."""
    values = post_meta.get(key) or []
    if len(values) > 1:
        warnings.append(
            ImportWarning(
                entity=entity,
                wp_id=wp_id,
                code="duplicate_meta",
                detail=f"{key} has {len(values)} values; used the first",
            )
        )
    return _text(values[0]) if values else ""


def _allowed_website_url(raw: str, *, wp_id: int, warnings: list[ImportWarning]) -> str:
    """Keep `raw` only if it is an http or https link (F03, DEC-015). Empty stays empty.

    Anything else (`javascript:`, `data:`, a bare domain with no scheme) is
    blanked and reported as a warning, not an error, so the brand still imports.
    """
    if raw == "" or is_allowed_link(raw):
        return raw
    warnings.append(
        ImportWarning(
            entity="brand",
            wp_id=wp_id,
            code="bad_website_url",
            detail=f"website_url {raw!r} is not an http or https link; left empty",
        )
    )
    return ""


def _founded_year(raw: str, *, wp_id: int, warnings: list[ImportWarning]) -> int | None:
    """A year from 1800 to 2100, or None with an issue (DEC-034). Empty means not set."""
    if raw == "":
        return None
    if raw.isdecimal() and FOUNDED_YEAR_MIN <= int(raw) <= FOUNDED_YEAR_MAX:
        return int(raw)
    warnings.append(
        ImportWarning(
            entity="brand",
            wp_id=wp_id,
            code="bad_founded_year",
            detail=f"founded_year {raw!r} is not a year from 1800 to 2100; left empty",
        )
    )
    return None


def _legacy_rating(raw: str, *, wp_id: int, warnings: list[ImportWarning]) -> Decimal | None:
    """ACF average_rating as a Decimal from 0 to 5, or None with an issue (DEC-028).

    Empty means not set. The value is kept for audit only and never displayed.
    """
    if raw == "":
        return None
    try:
        rating = Decimal(raw)
    except InvalidOperation:
        rating = None
    if rating is not None and rating.is_finite() and RATING_MIN <= rating <= RATING_MAX:
        return rating
    warnings.append(
        ImportWarning(
            entity="brand",
            wp_id=wp_id,
            code="bad_rating",
            detail=f"average_rating {raw!r} is not a number from 0 to 5; left empty",
        )
    )
    return None


def transform_brands(
    rows: Iterable[Mapping[str, Any]],
    meta: Mapping[int, Mapping[str, list[Any]]],
    industry_terms: Iterable[Mapping[str, Any]],
) -> tuple[list[Brand], list[ImportWarning]]:
    """Turn published `brand` posts into Brand records (DEC-034, DEC-037, DEC-041, DEC-053).

    `rows` are `fetch_brands()` rows, `meta` is `fetch_postmeta()` output and
    `industry_terms` is `fetch_brand_industry_terms()` output.

    Meta keys outside the mapped set and the bookkeeping set are reported. The
    first industry term (lowest `term_order`) is used. A brand with several
    industry terms is imported and flagged. A brand with none is skipped and
    flagged. An empty excerpt becomes None, meaning the loader must not write
    `short_description`. Description is stored as imported (DEC-038), not trimmed.
    """
    terms_by_brand: dict[int, list[int]] = {}
    for link in sorted(
        industry_terms,
        key=lambda link: (link["object_id"], link["term_order"], link["term_id"]),
    ):
        terms_by_brand.setdefault(int(link["object_id"]), []).append(int(link["term_id"]))

    brands: list[Brand] = []
    warnings: list[ImportWarning] = []
    for row in rows:
        wp_id = int(row["ID"])
        terms = terms_by_brand.get(wp_id, [])
        if not terms:
            warnings.append(
                ImportWarning("brand", wp_id, "no_industry", "brand has no industry term; skipped")
            )
            continue
        if len(terms) > 1:
            warnings.append(
                ImportWarning(
                    "brand",
                    wp_id,
                    "multiple_industries",
                    f"brand has {len(terms)} industry terms; imported the first",
                )
            )

        post_meta = meta.get(wp_id, {})
        for key in post_meta:
            if key not in MAPPED_META_KEYS and key not in ACF_BOOKKEEPING_KEYS:
                warnings.append(
                    ImportWarning(
                        "brand", wp_id, "unknown_meta_key", f"meta key {key!r} is not mapped"
                    )
                )

        name = _fit(
            _text(row["post_title"]),
            BRAND_NAME_MAX,
            entity="brand",
            wp_id=wp_id,
            field="name",
            warnings=warnings,
        )
        slug = _fit(
            _text(row["post_name"]),
            BRAND_SLUG_MAX,
            entity="brand",
            wp_id=wp_id,
            field="slug",
            warnings=warnings,
        )
        website_url = _fit(
            _allowed_website_url(
                _meta_text(post_meta, "website_url", wp_id=wp_id, warnings=warnings),
                wp_id=wp_id,
                warnings=warnings,
            ),
            BRAND_WEBSITE_URL_MAX,
            entity="brand",
            wp_id=wp_id,
            field="website_url",
            warnings=warnings,
        )
        headquarters = _fit(
            _meta_text(post_meta, "headquarters", wp_id=wp_id, warnings=warnings),
            BRAND_HEADQUARTERS_MAX,
            entity="brand",
            wp_id=wp_id,
            field="headquarters",
            warnings=warnings,
        )
        founded_year = _founded_year(
            _meta_text(post_meta, "founded_year", wp_id=wp_id, warnings=warnings),
            wp_id=wp_id,
            warnings=warnings,
        )
        legacy_rating = _legacy_rating(
            _meta_text(post_meta, "average_rating", wp_id=wp_id, warnings=warnings),
            wp_id=wp_id,
            warnings=warnings,
        )
        seo_title = _fit(
            _meta_text(post_meta, YOAST_TITLE_KEY, wp_id=wp_id, warnings=warnings),
            BRAND_SEO_TITLE_MAX,
            entity="brand",
            wp_id=wp_id,
            field="seo_title",
            warnings=warnings,
        )
        seo_description = _fit(
            _meta_text(post_meta, YOAST_DESCRIPTION_KEY, wp_id=wp_id, warnings=warnings),
            BRAND_SEO_DESCRIPTION_MAX,
            entity="brand",
            wp_id=wp_id,
            field="seo_description",
            warnings=warnings,
        )

        excerpt = _text(row["post_excerpt"])
        brands.append(
            Brand(
                wp_id=wp_id,
                slug=slug,
                name=name,
                description=row["post_content"] or "",
                short_description=excerpt or None,
                industry_wp_id=terms[0],
                website_url=website_url,
                founded_year=founded_year,
                headquarters=headquarters,
                legacy_rating=legacy_rating,
                seo_title=seo_title,
                seo_description=seo_description,
                created_at=row["post_date_gmt"].replace(tzinfo=timezone.utc),
                updated_at=row["post_modified_gmt"].replace(tzinfo=timezone.utc),
            )
        )
    return brands, warnings


def _review_rating(raw: str, *, wp_id: int, warnings: list[ImportWarning]) -> int | None:
    """Rating as a whole number from 1 to 5, or None with an issue (review skipped)."""
    if raw == "":
        warnings.append(
            ImportWarning("review", wp_id, "missing_rating", "rating is empty; review skipped")
        )
        return None
    if raw.isdecimal() and REVIEW_RATING_MIN <= int(raw) <= REVIEW_RATING_MAX:
        return int(raw)
    warnings.append(
        ImportWarning(
            "review",
            wp_id,
            "bad_rating",
            f"rating {raw!r} is not a whole number from 1 to 5; review skipped",
        )
    )
    return None


def _review_brand(raw: str, *, wp_id: int, warnings: list[ImportWarning]) -> int | None:
    """Brand post ID from the `brand` meta, or None with an issue (review skipped)."""
    if raw == "":
        warnings.append(
            ImportWarning("review", wp_id, "missing_brand", "brand is empty; review skipped")
        )
        return None
    if raw.isdecimal() and int(raw) > 0:
        return int(raw)
    warnings.append(
        ImportWarning(
            "review",
            wp_id,
            "bad_brand",
            f"brand {raw!r} is not a post ID; review skipped",
        )
    )
    return None


def transform_reviews(
    rows: Iterable[Mapping[str, Any]],
    meta: Mapping[int, Mapping[str, list[Any]]],
    users: Iterable[Mapping[str, Any]],
) -> tuple[list[Review], list[ImportWarning]]:
    """Turn published `review` posts into Review records (DEC-035, DEC-040, DEC-041).

    `rows` are `fetch_reviews()` rows, `meta` is `fetch_postmeta()` output and
    `users` is `fetch_users()` output (ID, user_login, display_name).

    The reviewer is `post_author`. The `reviewer_name` meta is checked against
    that user's display_name: a mismatch is reported and the name is not stored,
    but the review is kept. An empty `reviewer_name` is not checked. A review
    with a missing or bad rating or brand, or an author with no user row, is
    skipped and reported, because the foreign key or required value cannot be
    filled. Meta keys outside the mapped set and the bookkeeping set are
    reported. `body` is stored as imported (DEC-038). `*_gmt` datetimes are
    tagged UTC (DEC-041).
    """
    display_names = {int(user["ID"]): _text(user["display_name"]) for user in users}

    reviews: list[Review] = []
    warnings: list[ImportWarning] = []
    for row in rows:
        wp_id = int(row["ID"])
        post_meta = meta.get(wp_id, {})
        for key in post_meta:
            if key not in MAPPED_REVIEW_META_KEYS and key not in REVIEW_BOOKKEEPING_KEYS:
                warnings.append(
                    ImportWarning(
                        "review", wp_id, "unknown_meta_key", f"meta key {key!r} is not mapped"
                    )
                )

        rating = _review_rating(
            _meta_text(post_meta, "rating", wp_id=wp_id, warnings=warnings, entity="review"),
            wp_id=wp_id,
            warnings=warnings,
        )
        brand_wp_id = _review_brand(
            _meta_text(post_meta, "brand", wp_id=wp_id, warnings=warnings, entity="review"),
            wp_id=wp_id,
            warnings=warnings,
        )
        reviewer_wp_id = int(row["post_author"])
        if reviewer_wp_id not in display_names:
            warnings.append(
                ImportWarning(
                    "review",
                    wp_id,
                    "unknown_reviewer",
                    f"author {reviewer_wp_id} has no user row; review skipped",
                )
            )
        if rating is None or brand_wp_id is None or reviewer_wp_id not in display_names:
            continue

        reviewer_name = _meta_text(
            post_meta, "reviewer_name", wp_id=wp_id, warnings=warnings, entity="review"
        )
        if reviewer_name and reviewer_name != display_names[reviewer_wp_id]:
            warnings.append(
                ImportWarning(
                    "review",
                    wp_id,
                    "reviewer_name_mismatch",
                    f"reviewer_name {reviewer_name!r} does not match the author's "
                    f"display_name {display_names[reviewer_wp_id]!r}; name not stored",
                )
            )

        slug = _fit(
            _text(row["post_name"]),
            REVIEW_SLUG_MAX,
            entity="review",
            wp_id=wp_id,
            field="slug",
            warnings=warnings,
        )
        title = _fit(
            _text(row["post_title"]),
            REVIEW_TITLE_MAX,
            entity="review",
            wp_id=wp_id,
            field="title",
            warnings=warnings,
        )
        reviewer_location = _fit(
            _meta_text(
                post_meta, "reviewer_location", wp_id=wp_id, warnings=warnings, entity="review"
            ),
            REVIEW_LOCATION_MAX,
            entity="review",
            wp_id=wp_id,
            field="reviewer_location",
            warnings=warnings,
        )
        reviews.append(
            Review(
                wp_id=wp_id,
                slug=slug,
                title=title,
                body=row["post_content"] or "",
                rating=rating,
                brand_wp_id=brand_wp_id,
                reviewer_wp_id=reviewer_wp_id,
                reviewer_location=reviewer_location,
                published_at=row["post_date_gmt"].replace(tzinfo=timezone.utc),
                updated_at=row["post_modified_gmt"].replace(tzinfo=timezone.utc),
            )
        )
    return reviews, warnings
