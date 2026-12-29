"""Disable or enable a user in auth (DEC-064).

Usage: manage.py set_active <username> --disable | --enable

Only the active flag changes. A disabled user's tokens return 401 on the next request,
because the internal token check reads `is_active` from the database (DEC-133).
"""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Disable or enable a user (DEC-064). Takes effect on the next request."

    def add_arguments(self, parser):
        parser.add_argument("username")
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--disable", dest="active", action="store_false", help="Block logins and token checks.")
        group.add_argument("--enable", dest="active", action="store_true", help="Allow logins and token checks again.")

    def handle(self, *args, username, active, **options):
        user = User.objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No user named {username!r}.")
        state = "enabled" if active else "disabled"
        if user.is_active == active:
            self.stdout.write(f"{username} is already {state}; nothing changed.")
            return
        user.is_active = active
        user.save(update_fields=["is_active"])
        self.stdout.write(f"{username}: {state}.")
