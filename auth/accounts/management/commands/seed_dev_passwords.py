"""Set known local passwords on the editor and reader accounts (DEC-043).

Reads DEV_EDITOR_PASSWORD and DEV_READER_PASSWORD from the environment (.env) and sets the
editor password on every editor and the reader password on every reader, using Django's
hasher. Each run sets them again, so a run always leaves the known passwords in place.

Local development only. Refuses to run unless settings.DEBUG is true (AUTH_DEBUG), and
refuses before writing anything unless both variables are set. Passwords and hashes are
never printed.
"""

import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from ca_shared.roles import EDITOR, READER

EDITOR_ENV = "DEV_EDITOR_PASSWORD"
READER_ENV = "DEV_READER_PASSWORD"


class Command(BaseCommand):
    help = (
        "Set DEV_EDITOR_PASSWORD on every editor and DEV_READER_PASSWORD on every reader (DEC-043). "
        "Local only: needs DEBUG on. Never prints passwords."
    )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Refusing to run: DEBUG is off (AUTH_DEBUG). Dev passwords are for local use only.")
        passwords = {}
        for role, name in ((EDITOR, EDITOR_ENV), (READER, READER_ENV)):
            value = os.environ.get(name, "")
            if not value:
                raise CommandError(f"Set {name} in .env. Nothing was changed.")
            passwords[role] = value

        counts = {}
        with transaction.atomic():
            for role in (EDITOR, READER):
                count = 0
                for user in User.objects.filter(role=role):
                    user.set_password(passwords[role])
                    user.save(update_fields=["password"])
                    count += 1
                counts[role] = count

        self.stdout.write(
            f"Set dev passwords: {counts[EDITOR]} editor(s), {counts[READER]} reader(s). Passwords not printed."
        )
