"""Idempotent loader: typed records into Postgres (DEC-001, DEC-039, DEC-053).

Order is industries, users, brands, reviews. Rows are matched on `wp_id`
(site users on their uuid5 primary key, DEC-036). Each existing row is
compared field by field before writing, so a second run over unchanged data
reports every row `unchanged` and issues no UPDATE. The whole run is one
`transaction.atomic()`; `dry_run=True` runs everything and then rolls back.

The loader never deletes rows that WordPress no longer has: it counts them in
`missing_from_source` so the report can show them. It never touches the
`legacy` connection. `Brand.short_description` is written only when the record
carries a non-empty excerpt (DEC-053).
"""

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction

from catalog import models
from catalog.importer import records

ENTITIES = ("industry", "user", "brand", "review")


@dataclass
class EntityCounts:
    read: int = 0
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    skipped: Counter = field(default_factory=Counter)  # reason code -> rows
    missing_from_source: int = 0  # rows in Postgres that WordPress no longer has

    @property
    def skipped_total(self) -> int:
        return sum(self.skipped.values())


@dataclass
class LoadResult:
    counts: dict[str, EntityCounts]
    dry_run: bool


def _upsert(
    model,
    wanted: list[tuple[Any, dict[str, Any]]],
    counts: EntityCounts,
    *,
    key: str,
) -> None:
    """Create or update rows. `wanted` is [(key value, field values)].

    `key` is the model attribute rows are matched on. Only fields whose value
    differs are written, and a row with no difference is left alone.
    """
    existing = {getattr(obj, key): obj for obj in model.objects.all()}
    to_create = []
    seen = set()
    for key_value, values in wanted:
        seen.add(key_value)
        obj = existing.get(key_value)
        if obj is None:
            to_create.append(model(**{key: key_value}, **values))
            continue
        changed = [name for name, value in values.items() if getattr(obj, name) != value]
        if not changed:
            counts.unchanged += 1
            continue
        for name in changed:
            setattr(obj, name, values[name])
        obj.save(update_fields=changed)
        counts.updated += 1
    if to_create:
        model.objects.bulk_create(to_create)
        counts.created += len(to_create)
    counts.missing_from_source = sum(
        1 for key_value, obj in existing.items() if key_value is not None and key_value not in seen
    )


def load_all(
    industries: list[records.Industry],
    users: list[records.SiteUser],
    brands: list[records.Brand],
    reviews: list[records.Review],
    *,
    read: dict[str, int] | None = None,
    skipped: dict[str, Counter] | None = None,
    dry_run: bool = False,
) -> LoadResult:
    """Upsert everything in one transaction.

    `read` and `skipped` carry what happened before the loader: the number of
    source rows read and the rows the transforms dropped (reason -> count).
    `read` defaults to the number of records handed in.
    """
    counts = {name: EntityCounts() for name in ENTITIES}
    default_read = {
        "industry": len(industries),
        "user": len(users),
        "brand": len(brands),
        "review": len(reviews),
    }
    for name in ENTITIES:
        counts[name].read = (read or default_read).get(name, default_read[name])
        counts[name].skipped.update((skipped or {}).get(name, {}))

    with transaction.atomic():
        _upsert(
            models.Industry,
            [(i.wp_id, {"name": i.name, "slug": i.slug}) for i in industries],
            counts["industry"],
            key="wp_id",
        )
        _upsert(
            models.SiteUser,
            [(u.id, {"wp_id": u.wp_id, "display_name": u.display_name}) for u in users],
            counts["user"],
            key="id",
        )

        industry_ids = dict(models.Industry.objects.values_list("wp_id", "id"))
        wanted_brands = []
        for b in brands:
            industry_id = industry_ids.get(b.industry_wp_id)
            if industry_id is None:
                counts["brand"].skipped["unknown_industry"] += 1
                continue
            values = {
                "slug": b.slug,
                "name": b.name,
                "description": b.description,
                "industry_id": industry_id,
                "website_url": b.website_url,
                "founded_year": b.founded_year,
                "headquarters": b.headquarters,
                "legacy_rating": b.legacy_rating,
                "seo_title": b.seo_title,
                "seo_description": b.seo_description,
                "created_at": b.created_at,
                "updated_at": b.updated_at,
            }
            if b.short_description is not None:  # DEC-053: empty excerpt leaves the column alone
                values["short_description"] = b.short_description
            wanted_brands.append((b.wp_id, values))
        _upsert(models.Brand, wanted_brands, counts["brand"], key="wp_id")

        brand_ids = dict(models.Brand.objects.values_list("wp_id", "id"))
        user_ids = dict(models.SiteUser.objects.values_list("wp_id", "id"))
        wanted_reviews = []
        for r in reviews:
            brand_id = brand_ids.get(r.brand_wp_id)
            reviewer_id = user_ids.get(r.reviewer_wp_id)
            if brand_id is None:
                counts["review"].skipped["unknown_brand"] += 1
                continue
            if reviewer_id is None:
                counts["review"].skipped["unknown_reviewer"] += 1
                continue
            wanted_reviews.append(
                (
                    r.wp_id,
                    {
                        "slug": r.slug,
                        "title": r.title,
                        "body": r.body,
                        "rating": r.rating,
                        "brand_id": brand_id,
                        "reviewer_id": reviewer_id,
                        "reviewer_location": r.reviewer_location,
                        "published_at": r.published_at,
                        "updated_at": r.updated_at,
                    },
                )
            )
        _upsert(models.Review, wanted_reviews, counts["review"], key="wp_id")

        if dry_run:
            transaction.set_rollback(True)

    return LoadResult(counts=counts, dry_run=dry_run)
