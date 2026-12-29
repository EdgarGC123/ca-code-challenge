"""Read-only check for the WordPress source (DEC-001, DEC-002, DEC-137).

Counts WordPress posts through the `legacy` alias (SELECT only), then reads the
grants of the connected user with SHOW GRANTS. SHOW GRANTS only reads metadata;
it sends no write to WordPress. The command prints READ-ONLY OK only when every
grant is USAGE or SELECT.
"""

import re

from django.core.management.base import BaseCommand, CommandError
from django.db import connections

COUNT_SQL = "SELECT post_type, COUNT(*) FROM wp_posts GROUP BY 1"
GRANTS_SQL = "SHOW GRANTS FOR CURRENT_USER()"
ALLOWED_PRIVILEGES = {"USAGE", "SELECT"}
# One grant line, e.g. "GRANT SELECT ON `wp`.* TO `wp_readonly`@`%`".
GRANT_RE = re.compile(
    r"^GRANT (?P<privs>.+?) ON (?P<object>.+?) TO (?P<user>.+?)(?P<grant_option> WITH GRANT OPTION)?$"
)


def extra_privileges(grant_lines):
    """Return a short description of each grant that gives more than USAGE or SELECT.

    A line that does not parse counts as extra, so an unknown form fails the check.
    A column-level grant such as `SELECT (col)` also counts as extra (fail closed).
    """
    extra = []
    for line in grant_lines:
        match = GRANT_RE.match(line)
        if match is None:
            extra.append(f"unrecognised grant: {line}")
            continue
        privs = {p.strip().upper() for p in match["privs"].split(",")}
        if match["grant_option"] or not privs <= ALLOWED_PRIVILEGES:
            description = f"{match['privs']} ON {match['object']}"
            if match["grant_option"]:
                description += " WITH GRANT OPTION"
            extra.append(description)
    return extra


class Command(BaseCommand):
    help = "Count WordPress posts through the read-only `legacy` alias and check the user's grants are USAGE or SELECT only."

    def handle(self, *args, **options):
        connection = connections["legacy"]

        self.stdout.write(COUNT_SQL)
        with connection.cursor() as cursor:
            cursor.execute(COUNT_SQL)
            for post_type, count in cursor.fetchall():
                self.stdout.write(f"  {post_type}: {count}")

        self.stdout.write(GRANTS_SQL)
        with connection.cursor() as cursor:
            cursor.execute(GRANTS_SQL)
            grant_lines = [row[0] for row in cursor.fetchall()]

        extra = extra_privileges(grant_lines)
        if extra:
            detail = "\n".join(f"  extra privilege: {item}" for item in extra)
            raise CommandError(f"NOT READ-ONLY: the connected user has more than USAGE or SELECT:\n{detail}")

        self.stdout.write(f"  {len(grant_lines)} grant(s) checked, all USAGE or SELECT")
        self.stdout.write(self.style.SUCCESS("READ-ONLY OK"))
