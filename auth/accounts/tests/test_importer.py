"""Pure tests for WordPress capability parsing and role mapping (DEC-042, DEC-043)."""

from django.test import SimpleTestCase

from accounts.importer import auth_role_for, parse_granted_roles

ADMIN = 'a:1:{s:13:"administrator";b:1;}'
SUBSCRIBER = 'a:1:{s:10:"subscriber";b:1;}'


class ParseGrantedRolesTests(SimpleTestCase):
    def test_reads_single_granted_role(self):
        self.assertEqual(parse_granted_roles(ADMIN), ["administrator"])

    def test_skips_roles_stored_as_false(self):
        self.assertEqual(
            parse_granted_roles('a:2:{s:6:"author";b:0;s:10:"subscriber";b:1;}'),
            ["subscriber"],
        )

    def test_empty_array_has_no_roles(self):
        self.assertEqual(parse_granted_roles("a:0:{}"), [])

    def test_none_input_is_unreadable(self):
        self.assertIsNone(parse_granted_roles(None))

    def test_not_serialized_is_unreadable(self):
        self.assertIsNone(parse_granted_roles("administrator"))

    def test_length_prefix_must_match_the_name(self):
        self.assertIsNone(parse_granted_roles('a:1:{s:99:"administrator";b:1;}'))

    def test_count_must_match_the_entries(self):
        self.assertIsNone(parse_granted_roles('a:2:{s:13:"administrator";b:1;}'))

    def test_trailing_text_is_unreadable(self):
        self.assertIsNone(parse_granted_roles(ADMIN + "x"))

    def test_non_boolean_value_is_unreadable(self):
        self.assertIsNone(parse_granted_roles('a:1:{s:10:"subscriber";s:1:"1";}'))


class AuthRoleForTests(SimpleTestCase):
    def test_administrator_maps_to_editor_without_a_note(self):
        self.assertEqual(auth_role_for(ADMIN), ("editor", None))

    def test_subscriber_maps_to_reader_without_a_note(self):
        self.assertEqual(auth_role_for(SUBSCRIBER), ("reader", None))

    def test_other_role_maps_to_reader_and_is_reported(self):
        role, note = auth_role_for('a:1:{s:6:"author";b:1;}')
        self.assertEqual(role, "reader")
        self.assertIn("author", note)

    def test_no_roles_maps_to_reader_and_is_reported(self):
        role, note = auth_role_for("a:0:{}")
        self.assertEqual(role, "reader")
        self.assertIsNotNone(note)

    def test_missing_capabilities_maps_to_reader_and_is_reported(self):
        role, note = auth_role_for(None)
        self.assertEqual(role, "reader")
        self.assertIsNotNone(note)

    def test_administrator_with_other_roles_is_editor_and_reported(self):
        role, note = auth_role_for('a:2:{s:13:"administrator";b:1;s:10:"subscriber";b:1;}')
        self.assertEqual(role, "editor")
        self.assertIn("other roles", note)
