"""Permalink parity check (DEC-044, PROPOSAL §10 S5).

Reads the published brand and review slugs from WordPress through the importer's
read-only source functions (SELECT only, on the `legacy` alias). Requests each
/brand/<slug>/ and /review/<slug>/ with Django's test Client against the imported
data, prints the totals, lists every permalink that does not return 200, and
exits non-zero if any fails.
"""

from urllib.parse import quote

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.test import Client
from django.test.utils import override_settings

from catalog.importer import source

# The test Client sends requests to host "testserver". Outside the test runner
# that host is not in ALLOWED_HOSTS, so it is added for this command only.
TEST_HOST = "testserver"


class Command(BaseCommand):
    help = (
        "Request every published WordPress brand and review permalink against the "
        "imported data. Exits non-zero if any does not return 200."
    )

    def handle(self, *args, **options):
        paths = [
            f"/brand/{quote(row['post_name'], safe='')}/" for row in source.fetch_brands()
        ] + [
            f"/review/{quote(row['post_name'], safe='')}/" for row in source.fetch_reviews()
        ]

        failures = []
        # raise_request_exception=False turns a view crash into a counted failure
        # instead of aborting the run with a traceback.
        with override_settings(ALLOWED_HOSTS=[*settings.ALLOWED_HOSTS, TEST_HOST]):
            client = Client(raise_request_exception=False)
            for path in paths:
                status = client.get(path).status_code
                if status != 200:
                    failures.append((status, path))

        total = len(paths)
        passed = total - len(failures)
        self.stdout.write(f"{passed}/{total} OK")
        for status, path in failures:
            self.stdout.write(f"  FAIL {status} {path}")

        if failures:
            raise CommandError(f"{len(failures)} of {total} permalink(s) did not return 200.")
