"""Import WordPress users into the auth service (DEC-036, DEC-039, DEC-042, DEC-043).

Reads the identity columns and `wp_capabilities` from the read-only `legacy`
connection (SELECT only; `user_pass` is never selected). Each user's primary key is
`wp_user_uuid(ID)`, so a re-run matches the same rows and creates nothing new.

On create: an unusable password and the mapped role. On re-run: username, email and
name are refreshed, but the password and the role are left alone, so an operator's
role change survives a re-run (DEC-130). `--dry-run` rolls everything back.

Exits non-zero only when a user could not be imported. Unmapped roles are reported
and do not change the exit status. A real run with any error rolls back the whole
user import, so nothing is written (DEC-141).
"""

from dataclasses import dataclass, field

from ca_shared.identity import wp_user_uuid
from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from accounts.importer import auth_role_for
from accounts.models import User

LEGACY_ALIAS = "legacy"
CAPABILITIES_KEY = "wp_capabilities"
MAX_NAME_LENGTH = User._meta.get_field("first_name").max_length

CREATED = "created"
UPDATED = "updated"
UNCHANGED = "unchanged"


def fetch_wp_users():
    """WordPress users, each with its `wp_capabilities` value (None if not exactly one)."""
    with connections[LEGACY_ALIAS].cursor() as cursor:
        cursor.execute("SELECT ID, user_login, user_email, display_name FROM wp_users ORDER BY ID")
        columns = [column[0] for column in cursor.description]
        users = [dict(zip(columns, row)) for row in cursor.fetchall()]
        cursor.execute(
            "SELECT user_id, meta_value FROM wp_usermeta WHERE meta_key = %s ORDER BY umeta_id",
            [CAPABILITIES_KEY],
        )
        values = {}
        for user_id, meta_value in cursor.fetchall():
            values.setdefault(user_id, []).append(meta_value)
    for user in users:
        found = values.get(user["ID"], [])
        user["capabilities"] = found[0] if len(found) == 1 else None
    return users


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    reported: list = field(default_factory=list)
    errors: list = field(default_factory=list)


def _problem(pk, row):
    """Return why this row cannot be imported, or None."""
    if len(row["display_name"] or "") > MAX_NAME_LENGTH:
        return f"display name is longer than {MAX_NAME_LENGTH} characters"
    if User.objects.filter(username=row["user_login"]).exclude(pk=pk).exists():
        return "username is already used by another account"
    return None


def _sync(pk, row, role):
    """Create the user, or refresh its username, email and name. Returns the outcome."""
    fields = {
        "username": row["user_login"],
        "email": row["user_email"] or "",
        "first_name": row["display_name"] or "",
    }
    user = User.objects.filter(pk=pk).first()
    if user is None:
        user = User(id=pk, role=role, **fields)
        user.set_unusable_password()
        user.save()
        return CREATED
    changed = [name for name, value in fields.items() if getattr(user, name) != value]
    if not changed:
        return UNCHANGED
    for name in changed:
        setattr(user, name, fields[name])
    user.save(update_fields=changed)
    return UPDATED


def import_users(rows, report):
    """Apply each WordPress user row to auth. One bad row does not stop the others."""
    for row in rows:
        login = row["user_login"]
        role, note = auth_role_for(row["capabilities"])
        if note:
            report.reported.append(f"{login}: {note}; imported as {role}")
        pk = wp_user_uuid(row["ID"])
        problem = _problem(pk, row)
        if problem:
            report.errors.append(f"{login}: {problem}")
            continue
        outcome = _sync(pk, row, role)
        if outcome == CREATED:
            report.created += 1
        elif outcome == UPDATED:
            report.updated += 1
        else:
            report.unchanged += 1
    return report


class Command(BaseCommand):
    help = (
        "Import WordPress users into auth with mapped roles (re-runnable). "
        "Prints a report and exits non-zero if any user was not imported."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Run the whole import, then roll it back. Nothing is written.",
        )

    def handle(self, *args, dry_run=False, **options):
        rows = fetch_wp_users()
        report = ImportReport()
        with transaction.atomic():
            import_users(rows, report)
            rolled_back = bool(report.errors) and not dry_run
            if dry_run or rolled_back:
                transaction.set_rollback(True)

        lines = [
            f"WordPress users: {report.created} created, {report.updated} updated, "
            f"{report.unchanged} unchanged"
            + (" (dry run, rolled back)" if dry_run else "")
        ]
        lines += [f"Reported: {note}" for note in report.reported]
        lines += [f"Error: {error}" for error in report.errors]
        if rolled_back:
            lines.append(
                f"Rolled back: {len(report.errors)} error(s); nothing was written."
            )
        self.stdout.write("\n".join(lines))
        if report.errors:
            raise CommandError(f"{len(report.errors)} user(s) were not imported; see Error lines above.")
