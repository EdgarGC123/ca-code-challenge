"""Tests for the import_wp_users command: create, re-run and dry-run (DEC-036, DEC-042, DEC-043).

The WordPress source is replaced with plain rows. No test reads the `legacy` alias.
"""

from io import StringIO
from unittest import mock

from ca_shared.identity import wp_user_uuid
from ca_shared.roles import EDITOR, READER
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from accounts.management.commands.import_wp_users import ImportReport, import_users
from accounts.models import User

ADMIN = 'a:1:{s:13:"administrator";b:1;}'
SUBSCRIBER = 'a:1:{s:10:"subscriber";b:1;}'
COMMAND_SOURCE = "accounts.management.commands.import_wp_users.fetch_wp_users"


def wp_row(wp_id, login, email=None, name=None, capabilities=SUBSCRIBER):
    return {
        "ID": wp_id,
        "user_login": login,
        "user_email": email if email is not None else f"{login}@example.com",
        "display_name": name if name is not None else login.title(),
        "capabilities": capabilities,
    }


def run_import(rows):
    report = ImportReport()
    import_users(rows, report)
    return report


class ImportUsersTests(TestCase):
    def test_creates_user_with_uuid5_key_mapped_role_and_unusable_password(self):
        report = run_import([wp_row(1, "admin", capabilities=ADMIN)])
        user = User.objects.get(pk=wp_user_uuid(1))
        self.assertEqual(report.created, 1)
        self.assertEqual(user.username, "admin")
        self.assertEqual(user.email, "admin@example.com")
        self.assertEqual(user.first_name, "Admin")
        self.assertEqual(user.role, EDITOR)
        self.assertFalse(user.has_usable_password())

    def test_subscriber_is_created_as_reader(self):
        run_import([wp_row(2, "sarah")])
        self.assertEqual(User.objects.get(pk=wp_user_uuid(2)).role, READER)

    def test_unmapped_role_is_created_as_reader_and_reported(self):
        report = run_import([wp_row(3, "writer", capabilities='a:1:{s:6:"author";b:1;}')])
        self.assertEqual(User.objects.get(pk=wp_user_uuid(3)).role, READER)
        self.assertEqual(len(report.reported), 1)
        self.assertEqual(report.errors, [])

    def test_rerun_creates_nothing_and_reports_unchanged(self):
        rows = [wp_row(1, "admin", capabilities=ADMIN), wp_row(2, "sarah")]
        run_import(rows)
        report = run_import(rows)
        self.assertEqual((report.created, report.updated, report.unchanged), (0, 0, 2))
        self.assertEqual(User.objects.count(), 2)

    def test_rerun_refreshes_identity_fields_but_keeps_password_and_operator_role(self):
        run_import([wp_row(2, "sarah", capabilities=SUBSCRIBER)])
        user = User.objects.get(pk=wp_user_uuid(2))
        user.set_password("operator-set-value")
        user.role = EDITOR
        user.save()
        password_before = User.objects.get(pk=user.pk).password

        report = run_import([wp_row(2, "sarah", email="new@example.com", name="Sarah K.")])

        updated = User.objects.get(pk=user.pk)
        self.assertEqual(report.updated, 1)
        self.assertEqual(updated.email, "new@example.com")
        self.assertEqual(updated.first_name, "Sarah K.")
        self.assertEqual(updated.password, password_before)
        self.assertEqual(updated.role, EDITOR)

    def test_username_taken_by_another_account_is_an_error_not_a_change(self):
        User.objects.create_user(username="taken", password=None)
        report = run_import([wp_row(4, "taken")])
        self.assertEqual(report.created, 0)
        self.assertEqual(len(report.errors), 1)
        self.assertFalse(User.objects.filter(pk=wp_user_uuid(4)).exists())

    def test_display_name_longer_than_the_field_is_an_error(self):
        report = run_import([wp_row(5, "long", name="x" * 151)])
        self.assertEqual(report.created, 0)
        self.assertEqual(len(report.errors), 1)

    def test_one_bad_row_does_not_stop_the_others(self):
        User.objects.create_user(username="taken", password=None)
        report = run_import([wp_row(4, "taken"), wp_row(6, "fine")])
        self.assertEqual(report.created, 1)
        self.assertEqual(len(report.errors), 1)
        self.assertTrue(User.objects.filter(pk=wp_user_uuid(6)).exists())


class ImportCommandTests(TestCase):
    def test_dry_run_rolls_back(self):
        out = StringIO()
        with mock.patch(COMMAND_SOURCE, return_value=[wp_row(1, "admin", capabilities=ADMIN)]):
            call_command("import_wp_users", "--dry-run", stdout=out)
        self.assertEqual(User.objects.count(), 0)
        self.assertIn("1 created", out.getvalue())
        self.assertIn("dry run", out.getvalue())

    def test_real_run_then_rerun_reports_zero_created(self):
        rows = [wp_row(1, "admin", capabilities=ADMIN), wp_row(2, "sarah")]
        with mock.patch(COMMAND_SOURCE, return_value=rows):
            call_command("import_wp_users", stdout=StringIO())
            out = StringIO()
            call_command("import_wp_users", stdout=out)
        self.assertIn("0 created", out.getvalue())
        self.assertEqual(User.objects.count(), 2)

    def test_error_makes_the_command_fail(self):
        User.objects.create_user(username="taken", password=None)
        with mock.patch(COMMAND_SOURCE, return_value=[wp_row(4, "taken")]):
            with self.assertRaises(CommandError):
                call_command("import_wp_users", stdout=StringIO())

    def test_error_rolls_back_the_whole_user_import(self):
        User.objects.create_user(username="taken", password=None)
        rows = [wp_row(4, "taken"), wp_row(6, "fine")]
        out = StringIO()
        with mock.patch(COMMAND_SOURCE, return_value=rows):
            with self.assertRaises(CommandError):
                call_command("import_wp_users", stdout=out)
        self.assertFalse(User.objects.filter(pk=wp_user_uuid(6)).exists())
        self.assertEqual(User.objects.count(), 1)
        self.assertIn("Rolled back: 1 error(s); nothing was written.", out.getvalue())

    def test_unmapped_role_alone_does_not_fail_the_command(self):
        rows = [wp_row(3, "writer", capabilities='a:1:{s:6:"author";b:1;}')]
        with mock.patch(COMMAND_SOURCE, return_value=rows):
            call_command("import_wp_users", stdout=StringIO())
        self.assertEqual(User.objects.count(), 1)

