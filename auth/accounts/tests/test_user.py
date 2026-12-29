"""Tests for the auth user model: UUID primary key and role choices (DEC-036, DEC-042)."""

import uuid

from ca_shared.roles import ALL_ROLES, EDITOR, READER
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.models import User


class UserModelTests(TestCase):
    def test_auth_user_model_is_accounts_user(self):
        self.assertIs(get_user_model(), User)

    def test_primary_key_is_uuid_with_uuid4_default(self):
        field = User._meta.pk
        self.assertEqual(field.name, "id")
        self.assertEqual(field.get_internal_type(), "UUIDField")
        self.assertIs(field.default, uuid.uuid4)

    def test_new_user_gets_a_uuid_primary_key(self):
        user = User.objects.create_user(username="uuid-check", password=None)
        self.assertIsInstance(user.pk, uuid.UUID)
        self.assertIsInstance(User.objects.get(pk=user.pk).pk, uuid.UUID)

    def test_each_user_gets_a_different_uuid(self):
        first = User.objects.create_user(username="first", password=None)
        second = User.objects.create_user(username="second", password=None)
        self.assertNotEqual(first.pk, second.pk)

    def test_role_choices_come_from_shared_roles(self):
        field = User._meta.get_field("role")
        self.assertEqual([value for value, _label in field.choices], list(ALL_ROLES))
        self.assertEqual(set(ALL_ROLES), {READER, EDITOR})

    def test_role_defaults_to_reader(self):
        user = User.objects.create_user(username="default-role", password=None)
        self.assertEqual(user.role, READER)

    def test_editor_role_is_stored(self):
        user = User.objects.create_user(username="an-editor", password=None, role=EDITOR)
        self.assertEqual(User.objects.get(pk=user.pk).role, EDITOR)

    def test_role_outside_choices_is_rejected(self):
        user = User(username="bad-role", role="admin")
        with self.assertRaises(ValidationError) as ctx:
            user.full_clean(exclude=["password"])
        self.assertIn("role", ctx.exception.message_dict)
