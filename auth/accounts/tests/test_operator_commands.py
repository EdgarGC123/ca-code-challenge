"""Tests for the operator commands: set_role, set_active and seed_dev_passwords (DEC-043, DEC-064).

No test reads the `legacy` alias. The dev passwords are fake values set per test.
"""

import os
from io import StringIO
from unittest import mock

from ca_shared.roles import EDITOR, READER
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from accounts.models import User

EDITOR_PASSWORD = "dev-editor-test-value"
READER_PASSWORD = "dev-reader-test-value"
DEV_ENV = {"DEV_EDITOR_PASSWORD": EDITOR_PASSWORD, "DEV_READER_PASSWORD": READER_PASSWORD}


def run(command, *args):
    out = StringIO()
    call_command(command, *args, stdout=out)
    return out.getvalue()


class SetRoleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="sarah", password="x", role=READER)

    def test_promotes_reader_to_editor(self):
        run("set_role", "sarah", "editor")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, EDITOR)

    def test_demotes_editor_to_reader(self):
        self.user.role = EDITOR
        self.user.save()
        run("set_role", "sarah", "reader")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, READER)

    def test_same_role_changes_nothing_and_says_so(self):
        out = run("set_role", "sarah", "reader")
        self.assertIn("nothing changed", out)

    def test_keeps_password_and_active_flag(self):
        password = self.user.password
        self.user.is_active = False
        self.user.save()
        run("set_role", "sarah", "editor")
        self.user.refresh_from_db()
        self.assertEqual(self.user.password, password)
        self.assertFalse(self.user.is_active)

    def test_unknown_user_is_an_error(self):
        with self.assertRaisesMessage(CommandError, "No user named 'nobody'"):
            run("set_role", "nobody", "editor")

    def test_unknown_role_is_rejected(self):
        with self.assertRaises(CommandError):
            run("set_role", "sarah", "admin")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, READER)


class SetActiveTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="sarah", password="x", role=EDITOR)

    def test_disable_marks_user_inactive(self):
        run("set_active", "sarah", "--disable")
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)

    def test_enable_marks_user_active_again(self):
        self.user.is_active = False
        self.user.save()
        run("set_active", "sarah", "--enable")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_same_state_changes_nothing_and_says_so(self):
        out = run("set_active", "sarah", "--enable")
        self.assertIn("nothing changed", out)

    def test_keeps_role_and_password(self):
        password = self.user.password
        run("set_active", "sarah", "--disable")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, EDITOR)
        self.assertEqual(self.user.password, password)

    def test_needs_exactly_one_flag(self):
        with self.assertRaises(CommandError):
            run("set_active", "sarah")
        with self.assertRaises(CommandError):
            run("set_active", "sarah", "--disable", "--enable")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_unknown_user_is_an_error(self):
        with self.assertRaisesMessage(CommandError, "No user named 'nobody'"):
            run("set_active", "nobody", "--disable")


@override_settings(DEBUG=True)
class SeedDevPasswordsTests(TestCase):
    def setUp(self):
        self.editor = User.objects.create_user(username="editor-ann", password="x", role=EDITOR)
        self.reader = User.objects.create_user(username="sarah", password="x", role=READER)
        self.other_reader = User.objects.create_user(username="other", password="x", role=READER)

    def _seed(self):
        with mock.patch.dict(os.environ, DEV_ENV):
            return run("seed_dev_passwords")

    def test_sets_editor_password_on_every_editor(self):
        self._seed()
        self.editor.refresh_from_db()
        self.assertTrue(self.editor.check_password(EDITOR_PASSWORD))
        self.assertFalse(self.editor.check_password(READER_PASSWORD))

    def test_sets_reader_password_on_every_reader(self):
        self._seed()
        for user in (self.reader, self.other_reader):
            user.refresh_from_db()
            self.assertTrue(user.check_password(READER_PASSWORD))
            self.assertFalse(user.check_password(EDITOR_PASSWORD))

    def test_passwords_are_hashed_not_stored_plain(self):
        self._seed()
        self.editor.refresh_from_db()
        self.assertNotEqual(self.editor.password, EDITOR_PASSWORD)
        self.assertTrue(self.editor.password.startswith("pbkdf2_"))

    def test_output_never_contains_passwords(self):
        output = self._seed()
        self.assertNotIn(EDITOR_PASSWORD, output)
        self.assertNotIn(READER_PASSWORD, output)
        self.assertIn("1 editor(s), 2 reader(s)", output)

    def test_second_run_sets_the_same_known_passwords(self):
        self._seed()
        self._seed()
        self.editor.refresh_from_db()
        self.assertTrue(self.editor.check_password(EDITOR_PASSWORD))

    def test_refuses_when_debug_is_off(self):
        with override_settings(DEBUG=False):
            with self.assertRaisesMessage(CommandError, "DEBUG is off"):
                self._seed()
        self.editor.refresh_from_db()
        self.assertFalse(self.editor.check_password(EDITOR_PASSWORD))

    def test_refuses_when_editor_variable_is_missing_and_writes_nothing(self):
        with mock.patch.dict(os.environ, DEV_ENV):
            os.environ.pop("DEV_EDITOR_PASSWORD")
            with self.assertRaisesMessage(CommandError, "DEV_EDITOR_PASSWORD"):
                run("seed_dev_passwords")
        self.reader.refresh_from_db()
        self.assertFalse(self.reader.check_password(READER_PASSWORD))

    def test_refuses_when_reader_variable_is_empty_and_writes_nothing(self):
        with mock.patch.dict(os.environ, DEV_ENV):
            os.environ["DEV_READER_PASSWORD"] = ""
            with self.assertRaisesMessage(CommandError, "DEV_READER_PASSWORD"):
                run("seed_dev_passwords")
        self.editor.refresh_from_db()
        self.assertFalse(self.editor.check_password(EDITOR_PASSWORD))
