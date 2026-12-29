"""Import report and exit status (DEC-028, DEC-037, DEC-046).

The command tests swap the legacy SELECT readers for in-memory rows, so no
WordPress or legacy MariaDB is needed. The rating test builds records directly.
"""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from catalog import models
from catalog.importer import records, source
from catalog.importer.load import load_all
from catalog.importer.report import build_report, format_report

pytestmark = pytest.mark.django_db

NAIVE = datetime(2026, 1, 5, 9, 30)
NOW = datetime(2026, 1, 5, 9, 30, tzinfo=timezone.utc)

USERS = [{"ID": 2, "user_login": "jane", "display_name": "Jane Doe"}]
# One review with rating 9: the transform skips it as bad_rating (an error).
BAD_REVIEW = {
    "ID": 40,
    "post_name": "bad-rating",
    "post_title": "Bad rating",
    "post_content": "Body.",
    "post_author": 2,
    "post_date_gmt": NAIVE,
    "post_modified_gmt": NAIVE,
}
BAD_META = {
    40: {
        "rating": ["9"],
        "reviewer_name": ["Jane Doe"],
        "reviewer_location": ["Austin, TX"],
        "brand": ["7"],
    }
}


def _use_legacy(monkeypatch, *, users, reviews, meta):
    """Replace the SELECT readers with in-memory rows (no legacy database)."""
    monkeypatch.setattr(source, "fetch_industries", lambda: [])
    monkeypatch.setattr(source, "fetch_users", lambda: users)
    monkeypatch.setattr(source, "fetch_brands", lambda: [])
    monkeypatch.setattr(source, "fetch_reviews", lambda: reviews)
    monkeypatch.setattr(source, "fetch_postmeta", lambda post_ids: meta)
    monkeypatch.setattr(source, "fetch_brand_industry_terms", lambda: [])
    monkeypatch.setattr(
        source,
        "fetch_skipped_by_status",
        lambda: [{"post_type": "review", "post_status": "draft", "post_count": 1}],
    )


def test_injected_bad_row_is_reported_and_sets_error_exit(monkeypatch):
    _use_legacy(monkeypatch, users=USERS, reviews=[BAD_REVIEW], meta=BAD_META)
    out = StringIO()

    with pytest.raises(CommandError):
        call_command("import_wp", stdout=out)

    text = out.getvalue()
    assert "Errors (records not imported): 1" in text
    assert "bad_rating (1)" in text
    assert "review wp_id=40" in text
    assert "skipped=1 (bad_rating=1)" in text
    assert "review draft: 1" in text  # skipped-by-status line
    assert models.Review.objects.count() == 0


def test_real_run_with_one_bad_record_writes_nothing(monkeypatch):
    # The good user is imported before the bad review is found, so the rollback must undo it.
    _use_legacy(monkeypatch, users=USERS, reviews=[BAD_REVIEW], meta=BAD_META)
    out = StringIO()

    with pytest.raises(CommandError):
        call_command("import_wp", stdout=out)

    assert models.SiteUser.objects.count() == 0
    assert models.Review.objects.count() == 0
    assert "Rolled back: 1 error(s); nothing was written." in out.getvalue()


def test_clean_real_run_commits_and_rerun_writes_nothing(monkeypatch):
    _use_legacy(monkeypatch, users=USERS, reviews=[], meta={})
    call_command("import_wp", stdout=StringIO())
    assert models.SiteUser.objects.count() == 1

    out = StringIO()
    call_command("import_wp", stdout=out)  # must not raise

    text = out.getvalue()
    assert "Rolled back" not in text
    assert "Errors (records not imported): 0" in text
    assert "unchanged=1" in text
    assert models.SiteUser.objects.count() == 1


def test_warnings_alone_do_not_set_error_exit(monkeypatch):
    ghost = [{"ID": 3, "user_login": "ghost", "display_name": ""}]
    _use_legacy(monkeypatch, users=ghost, reviews=[], meta={})
    out = StringIO()

    call_command("import_wp", stdout=out)  # must not raise

    text = out.getvalue()
    assert "Errors (records not imported): 0" in text
    assert "blank_display_name (1)" in text
    assert "Result: 0 error(s)." in text
    assert models.SiteUser.objects.count() == 1


def test_dry_run_reports_planned_rows_and_writes_nothing(monkeypatch):
    _use_legacy(monkeypatch, users=USERS, reviews=[], meta={})
    out = StringIO()

    call_command("import_wp", "--dry-run", stdout=out)

    text = out.getvalue()
    assert "DRY RUN: nothing was written." in text
    assert "created=1" in text
    assert models.SiteUser.objects.count() == 0


def test_rating_table_shows_legacy_gap_against_computed_average():
    industry = records.Industry(wp_id=1, name="Insurance", slug="insurance")
    user = records.SiteUser(
        id=uuid.uuid5(uuid.NAMESPACE_URL, "test-user:10"), wp_id=10, display_name="Alice"
    )
    brand = records.Brand(
        wp_id=100,
        slug="acme",
        name="Acme",
        description="",
        short_description=None,
        industry_wp_id=1,
        website_url="https://example.com",
        founded_year=1999,
        headquarters="",
        legacy_rating=Decimal("4.20"),
        seo_title="",
        seo_description="",
        created_at=NOW,
        updated_at=NOW,
    )
    reviews = [
        records.Review(
            wp_id=200 + i,
            slug=f"review-{i}",
            title="Title",
            body="Body.",
            rating=rating,
            brand_wp_id=100,
            reviewer_wp_id=10,
            reviewer_location="",
            published_at=NOW,
            updated_at=NOW,
        )
        for i, rating in enumerate([4, 5, 5])
    ]
    result = load_all([industry], [user], [brand], reviews)

    report = build_report(
        load_result=result, warnings=[], skipped_by_status=[], dry_run=False
    )
    text = "\n".join(format_report(report))

    # Mean of 4, 5, 5 is 4.666..., which rounds half up to 4.67 (DEC-028).
    assert report.ratings[0].computed == Decimal("4.67")
    assert "4.20" in text
    assert "4.67" in text
    assert "-0.47" in text
    assert report.error_count == 0
    assert all(row.ok for row in report.reconciliation)
