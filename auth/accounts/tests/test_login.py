"""Tests for the login endpoint `POST /api/token/` (DEC-062, DEC-064)."""

import json
import os
import tempfile
from pathlib import Path
from unittest import mock

from ca_shared.roles import EDITOR, READER
from ca_shared.tokens import verify_token
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import Client, TestCase

from accounts.models import User

URL = "/api/token/"
PASSWORD = "correct-horse-battery-staple"
GENERIC_401 = {"error": "Invalid username or password."}


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")
    return private_pem, public_pem


# One key pair for the module; generating RSA 2048 per test would be slow.
PRIVATE_PEM, PUBLIC_PEM = _keypair()


class LoginTests(TestCase):
    def setUp(self):
        # enforce_csrf_checks proves the endpoint is CSRF-exempt: no token is sent.
        self.client = Client(enforce_csrf_checks=True)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        key_path = Path(tmp.name) / "jwt_private.pem"
        key_path.write_text(PRIVATE_PEM, encoding="ascii")
        env = mock.patch.dict(os.environ, {"JWT_PRIVATE_KEY_PATH": str(key_path)})
        env.start()
        self.addCleanup(env.stop)

        self.editor = User.objects.create_user(username="editor-ann", password=PASSWORD, role=EDITOR)

    def _post_json(self, body):
        return self.client.post(URL, data=json.dumps(body), content_type="application/json")

    def _post_raw(self, raw):
        return self.client.post(URL, data=raw, content_type="application/json")

    # Success

    def test_valid_login_returns_bearer_token_with_one_hour_lifetime(self):
        response = self._post_json({"username": "editor-ann", "password": PASSWORD})

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {"access_token", "token_type", "expires_in"})
        self.assertEqual(body["token_type"], "Bearer")
        self.assertEqual(body["expires_in"], 3600)

    def test_token_is_signed_with_the_private_key_and_carries_uuid_and_role(self):
        body = self._post_json({"username": "editor-ann", "password": PASSWORD}).json()

        claims = verify_token(body["access_token"], PUBLIC_PEM)
        self.assertEqual(claims.sub, str(self.editor.pk))
        self.assertEqual(claims.role, EDITOR)
        self.assertEqual(claims.exp - claims.iat, 3600)

    def test_token_carries_the_current_role_of_a_reader(self):
        User.objects.create_user(username="reader-rob", password=PASSWORD, role=READER)

        body = self._post_json({"username": "reader-rob", "password": PASSWORD}).json()

        self.assertEqual(verify_token(body["access_token"], PUBLIC_PEM).role, READER)

    # Generic 401 for every credential failure

    def test_wrong_password_returns_generic_401(self):
        response = self._post_json({"username": "editor-ann", "password": "not-the-password"})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), GENERIC_401)

    def test_unknown_username_returns_the_same_generic_401(self):
        response = self._post_json({"username": "nobody-here", "password": PASSWORD})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), GENERIC_401)

    def test_inactive_user_returns_the_same_generic_401(self):
        self.editor.is_active = False
        self.editor.save()

        response = self._post_json({"username": "editor-ann", "password": PASSWORD})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), GENERIC_401)

    def test_unusable_password_returns_the_same_generic_401(self):
        self.editor.set_unusable_password()
        self.editor.save()

        response = self._post_json({"username": "editor-ann", "password": PASSWORD})

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), GENERIC_401)

    # Malformed body -> 400

    def test_non_json_body_returns_400(self):
        response = self._post_raw(b"{not json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.json())

    def test_json_array_body_returns_400(self):
        self.assertEqual(self._post_raw(b"[]").status_code, 400)

    def test_missing_password_returns_400(self):
        self.assertEqual(self._post_json({"username": "editor-ann"}).status_code, 400)

    def test_missing_username_returns_400(self):
        self.assertEqual(self._post_json({"password": PASSWORD}).status_code, 400)

    def test_non_string_password_returns_400(self):
        response = self._post_json({"username": "editor-ann", "password": 12345})

        self.assertEqual(response.status_code, 400)

    def test_empty_password_returns_400(self):
        self.assertEqual(self._post_json({"username": "editor-ann", "password": ""}).status_code, 400)

    # Method and configuration

    def test_get_is_not_allowed(self):
        response = self.client.get(URL)

        self.assertEqual(response.status_code, 405)

    def test_missing_private_key_path_fails_loudly(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JWT_PRIVATE_KEY_PATH", None)
            with self.assertRaises(RuntimeError):
                self._post_json({"username": "editor-ann", "password": PASSWORD})
