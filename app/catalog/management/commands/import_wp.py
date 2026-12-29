"""Import the WordPress catalog into Postgres (DEC-001, DEC-045, DEC-046).

Reads from the read-only `legacy` connection (SELECT only), transforms, then
loads in one transaction. Safe to re-run: unchanged rows are left alone.
`--dry-run` does everything and rolls the transaction back.

The report (catalog/importer/report.py) is built inside the transaction, before
any rollback. The command exits non-zero when any record was not imported; plain
warnings never change the exit status (DEC-046). A real run with any error rolls
back the whole import, so nothing is written (DEC-141).
"""

from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.importer import source, transform
from catalog.importer.load import ENTITIES, load_all
from catalog.importer.report import ERROR_CODES, build_report, format_report


class Command(BaseCommand):
    help = (
        "Import industries, users, brands and reviews from WordPress (re-runnable). "
        "Prints a report and exits non-zero if any record was not imported. "
        "A real run with any error writes nothing (rolled back)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Run the whole import, then roll it back. Nothing is written.",
        )

    def handle(self, *args, dry_run=False, **options):
        industry_rows = source.fetch_industries()
        user_rows = source.fetch_users()
        brand_rows = source.fetch_brands()
        review_rows = source.fetch_reviews()
        meta = source.fetch_postmeta(
            [row["ID"] for row in brand_rows] + [row["ID"] for row in review_rows]
        )
        skipped_by_status = source.fetch_skipped_by_status()

        industries, warnings = transform.transform_industries(industry_rows)
        users, found = transform.transform_users(user_rows)
        warnings += found
        brands, found = transform.transform_brands(
            brand_rows, meta, source.fetch_brand_industry_terms()
        )
        warnings += found
        reviews, found = transform.transform_reviews(review_rows, meta, user_rows)
        warnings += found

        skipped = {name: Counter() for name in ENTITIES}
        for warning in warnings:
            if warning.code in ERROR_CODES.get(warning.entity, ()):
                skipped[warning.entity][warning.code] += 1

        read = {
            "industry": len(industry_rows),
            "user": len(user_rows),
            "brand": len(brand_rows),
            "review": len(review_rows),
        }
        # The whole run sits in one outer transaction. load_all's own atomic block
        # becomes a savepoint inside it, so the report can read the loaded rows.
        # --dry-run rolls the outer block back after the report is built.
        # A real run with any error is rolled back too, so nothing is written (DEC-141).
        with transaction.atomic():
            result = load_all(
                industries, users, brands, reviews, read=read, skipped=skipped
            )
            report = build_report(
                load_result=result,
                warnings=warnings,
                skipped_by_status=skipped_by_status,
                dry_run=dry_run,
            )
            rolled_back = report.error_count > 0 and not dry_run
            if dry_run or rolled_back:
                transaction.set_rollback(True)

        lines = format_report(report)
        if rolled_back:
            lines.append(
                f"Rolled back: {report.error_count} error(s); nothing was written."
            )
        self.stdout.write("\n".join(lines))
        if report.error_count:
            raise CommandError(
                f"{report.error_count} record(s) were not imported; see Errors in the report."
            )
