"""Change a user's role in auth (DEC-064).

Usage: manage.py set_role <username> <reader|editor>

Only the role changes. The password and the active flag are left alone. The change applies
on the next request, because the internal token check reads the role from the database (DEC-133).
"""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from ca_shared.roles import ALL_ROLES


class Command(BaseCommand):
    help = "Set a user's role to reader or editor (DEC-064). Takes effect on the next request."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("role", choices=ALL_ROLES)

    def handle(self, *args, username, role, **options):
        user = User.objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No user named {username!r}.")
        if user.role == role:
            self.stdout.write(f"{username} already has role {role}; nothing changed.")
            return
        user.role = role
        user.save(update_fields=["role"])
        self.stdout.write(f"{username}: role set to {role}.")
