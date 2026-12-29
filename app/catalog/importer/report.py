"""Import report and reconciliation (DEC-028, DEC-037, DEC-046, PROPOSAL §5).

Two kinds of issue, and only the first changes the exit status:

- error: the record was not imported (a transform or the loader skipped it).
  Any error makes `import_wp` exit non-zero.
- warning: the record was imported, but a value was changed or could not be
  checked (for example a reviewer name mismatch). Warnings never fail the run.

`build_report` queries the database, so call it inside the transaction that
holds the import, before a dry run rolls back. Otherwise the counts and the
rating table would describe an empty database.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Avg, Count

from catalog import models
from catalog.importer.load import ENTITIES, EntityCounts, LoadResult
from catalog.importer.records import ImportWarning

# Warning codes that mean the transform did not import the record (DEC-037, DEC-040).
ERROR_CODES = {
    "brand": {"no_industry"},
    "review": {"missing_rating", "bad_rating", "missing_brand", "bad_brand", "unknown_reviewer"},
}

CENTS = Decimal("0.01")
MODELS = {
    "industry": models.Industry,
    "user": models.SiteUser,
    "brand": models.Brand,
    "review": models.Review,
}


@dataclass(frozen=True)
class ReconRow:
    entity: str
    from_source: int  # rows read from WordPress
    expected: int  # from_source minus the rows not imported
    in_postgres: int

    @property
    def ok(self) -> bool:
        return self.in_postgres == self.expected


@dataclass(frozen=True)
class RatingRow:
    slug: str
    reviews: int
    legacy_rating: Decimal | None  # hand-typed, audit only (DEC-028)
    computed: Decimal | None  # mean of imported review ratings, 2 dp

    @property
    def gap(self) -> Decimal | None:
        if self.legacy_rating is None or self.computed is None:
            return None
        return self.legacy_rating - self.computed


@dataclass
class Report:
    dry_run: bool
    counts: dict[str, EntityCounts]
    warnings: list[ImportWarning]
    skipped_by_status: list[dict]
    reconciliation: list[ReconRow]
    ratings: list[RatingRow]

    @property
    def errors(self) -> list[ImportWarning]:
        return [w for w in self.warnings if w.code in ERROR_CODES.get(w.entity, ())]

    @property
    def other_warnings(self) -> list[ImportWarning]:
        return [w for w in self.warnings if w.code not in ERROR_CODES.get(w.entity, ())]

    @property
    def error_count(self) -> int:
        """Every record not imported, from the transforms and from the loader."""
        return sum(c.skipped_total for c in self.counts.values())


def _round_cents(value) -> Decimal | None:
    """Round only for display, half up (DEC-028). Python's round() is banker's rounding."""
    if value is None:
        return None
    return Decimal(str(value)).quantize(CENTS, rounding=ROUND_HALF_UP)


def build_report(
    *,
    load_result: LoadResult,
    warnings: list[ImportWarning],
    skipped_by_status: list[dict],
    dry_run: bool,
) -> Report:
    counts = load_result.counts
    reconciliation = [
        ReconRow(
            entity=name,
            from_source=counts[name].read,
            expected=counts[name].read - counts[name].skipped_total,
            in_postgres=MODELS[name].objects.count(),
        )
        for name in ENTITIES
    ]
    brands = models.Brand.objects.annotate(
        review_count=Count("review"), avg_rating=Avg("review__rating")
    ).order_by("slug")
    ratings = [
        RatingRow(
            slug=b.slug,
            reviews=b.review_count,
            legacy_rating=b.legacy_rating,
            computed=_round_cents(b.avg_rating),
        )
        for b in brands
    ]
    return Report(
        dry_run=dry_run,
        counts=counts,
        warnings=warnings,
        skipped_by_status=skipped_by_status,
        reconciliation=reconciliation,
        ratings=ratings,
    )


def _grouped(issues: list[ImportWarning]):
    groups: dict[str, list[ImportWarning]] = defaultdict(list)
    for issue in issues:
        groups[issue.code].append(issue)
    for code in sorted(groups):
        yield code, groups[code]


def _issue_lines(issues: list[ImportWarning]) -> list[str]:
    lines = []
    for code, group in _grouped(issues):
        lines.append(f"  {code} ({len(group)})")
        for issue in group:
            lines.append(f"    {issue.entity} wp_id={issue.wp_id}: {issue.detail}")
    return lines


def _money(value: Decimal | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def format_report(report: Report) -> list[str]:
    lines = ["DRY RUN: nothing was written." if report.dry_run else "Import finished.", ""]

    lines.append("Per entity")
    for name in ENTITIES:
        c = report.counts[name]
        reasons = ", ".join(f"{code}={n}" for code, n in sorted(c.skipped.items()))
        line = (
            f"  {name:<9} read={c.read} created={c.created} updated={c.updated} "
            f"unchanged={c.unchanged} skipped={c.skipped_total}"
        )
        if reasons:
            line += f" ({reasons})"
        if c.missing_from_source:
            line += f" missing_from_source={c.missing_from_source}"
        lines.append(line)

    lines += ["", "Skipped by status (WordPress posts that are not published)"]
    if report.skipped_by_status:
        for row in report.skipped_by_status:
            lines.append(f"  {row['post_type']} {row['post_status']}: {row['post_count']}")
    else:
        lines.append("  none")

    errors = report.errors
    lines += ["", f"Errors (records not imported): {report.error_count}"]
    lines += _issue_lines(errors)
    load_skips = report.error_count - len(errors)
    if load_skips:
        lines.append(f"  plus {load_skips} skipped while loading (see the per-entity counts)")

    other = report.other_warnings
    lines += ["", f"Warnings (imported; a value was changed or not checked): {len(other)}"]
    lines += _issue_lines(other) or ["  none"]

    lines += ["", "Reconciliation (expected from source vs present in Postgres)"]
    lines.append(f"  {'entity':<9} {'source':>6} {'expected':>8} {'postgres':>8}  status")
    for r in report.reconciliation:
        status = "OK" if r.ok else "MISMATCH"
        lines.append(f"  {r.entity:<9} {r.from_source:>6} {r.expected:>8} {r.in_postgres:>8}  {status}")

    lines += ["", "Reviews per brand and legacy rating (DEC-028: legacy is never displayed)"]
    lines.append(f"  {'brand':<24} {'reviews':>7} {'legacy':>7} {'computed':>9} {'gap':>7}")
    for row in report.ratings:
        gap = "-" if row.gap is None else f"{row.gap:+.2f}"
        lines.append(
            f"  {row.slug:<24} {row.reviews:>7} {_money(row.legacy_rating):>7} "
            f"{_money(row.computed):>9} {gap:>7}"
        )

    lines += ["", f"Result: {report.error_count} error(s)."]
    return lines
