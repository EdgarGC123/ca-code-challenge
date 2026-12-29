"""Tests for the internal token check `POST /internal/verify-token/` (DEC-063, DEC-064, DEC-065)."""

import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from unittest import mock

from ca_shared.auth_client import SERVICE_SECRET_HEADER
from ca_shared.roles import EDITOR, READER
from ca_shared.tokens import issue_token
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.test import Client, TestCase

from accounts.models import User

URL = "/internal/verify-token/"
SECRET = "test-service-secret"
# Django exposes the request header SERVICE_SECRET_HEADER as this META key.
SECRET_META_KEY = "HTTP_" + SERVICE_SECRET_HEADER.upper().replace("-", "_")
PASSWORD = "correct-horse-battery-staple"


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


# Generated once for the module; RSA 2048 per test would be slow.
PRIVATE_PEM, PUBLIC_PEM = _keypair()
OTHER_PRIVATE_PEM, _OTHER_PUBLIC_PEM = _keypair()


class VerifyTokenTests(TestCase):
    def setUp(self):
        # enforce_csrf_checks proves the endpoint is CSRF-exempt: no token is sent.
        self.client = Client(enforce_csrf_checks=True)

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        public_path = Path(tmp.name) / "jwt_public.pem"
        public_path.write_text(PUBLIC_PEM, encoding="ascii")
        env = mock.patch.dict(
            os.environ,
            {"JWT_PUBLIC_KEY_PATH": str(public_path), "AUTH_SERVICE_SECRET": SECRET},
        )
        env.start()
        self.addCleanup(env.stop)

        self.editor = User.objects.create_user(username="editor-ann", password=PASSWORD, role=EDITOR)

    def _token(self, sub=None, role=EDITOR, private_pem=PRIVATE_PEM, **kwargs):
        sub = str(self.editor.pk) if sub is None else sub
        return issue_token(sub, role, private_pem, **kwargs)

    def _post(self, token, secret=SECRET):
        body = json.dumps({"token": token})
        extra = {} if secret is None else {SECRET_META_KEY: secret}
        return self.client.post(URL, data=body, content_type="application/json", **extra)

    # Success: the current role comes from the database

    def test_active_editor_returns_200_with_sub_and_role(self):
        response = self._post(self._token())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"sub": str(self.editor.pk), "role": EDITOR})

    def test_active_reader_returns_200_with_reader_role(self):
        reader = User.objects.create_user(username="reader-rob", password=PASSWORD, role=READER)

        response = self._post(self._token(sub=str(reader.pk), role=READER))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"sub": str(reader.pk), "role": READER})

    def test_role_demoted_after_token_issued_returns_the_new_role(self):
        token = self._token(role=EDITOR)
        self.editor.role = READER
        self.editor.save()

        response = self._post(token)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"sub": str(self.editor.pk), "role": READER})

    def test_role_promoted_after_token_issued_returns_the_new_role(self):
        reader = User.objects.create_user(username="reader-rob", password=PASSWORD, role=READER)
        token = self._token(sub=str(reader.pk), role=READER)
        reader.role = EDITOR
        reader.save()

        response = self._post(token)

        self.assertEqual(response.json(), {"sub": str(reader.pk), "role": EDITOR})

    # Shared secret: wrong or missing -> 403, and it is checked before the token

    def test_wrong_secret_returns_403(self):
        response = self._post(self._token(), secret="not-the-secret")

        self.assertEqual(response.status_code, 403)

    def test_missing_secret_header_returns_403(self):
        response = self._post(self._token(), secret=None)

        self.assertEqual(response.status_code, 403)

    def test_empty_secret_header_returns_403(self):
        self.assertEqual(self._post(self._token(), secret="").status_code, 403)

    def test_wrong_secret_with_a_valid_token_still_returns_403(self):
        # The secret is checked first, so a caller without it learns nothing about the token.
        response = self._post(self._token(), secret="wrong")

        self.assertEqual(response.status_code, 403)
        self.assertNotIn("sub", response.json())

    def test_unset_service_secret_fails_loudly(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AUTH_SERVICE_SECRET", None)
            with self.assertRaises(RuntimeError):
                self._post(self._token())

    # Token: missing, invalid, expired -> 401

    def test_missing_token_field_returns_401(self):
        response = self.client.post(
            URL, data=json.dumps({}), content_type="application/json", **{SECRET_META_KEY: SECRET}
        )

        self.assertEqual(response.status_code, 401)

    def test_empty_token_returns_401(self):
        self.assertEqual(self._post("").status_code, 401)

    def test_non_string_token_returns_401(self):
        response = self._post(12345)

        self.assertEqual(response.status_code, 401)

    def test_non_json_body_returns_401(self):
        response = self.client.post(
            URL, data=b"{not json", content_type="application/json", **{SECRET_META_KEY: SECRET}
        )

        self.assertEqual(response.status_code, 401)

    def test_json_array_body_returns_401(self):
        response = self.client.post(
            URL, data=b"[]", content_type="application/json", **{SECRET_META_KEY: SECRET}
        )

        self.assertEqual(response.status_code, 401)

    def test_garbage_token_returns_401(self):
        self.assertEqual(self._post("not-a-jwt").status_code, 401)

    def test_token_signed_by_another_key_returns_401(self):
        forged = self._token(private_pem=OTHER_PRIVATE_PEM)

        self.assertEqual(self._post(forged).status_code, 401)

    def test_expired_token_returns_401(self):
        expired = self._token(ttl_seconds=60, now=int(time.time()) - 3600)

        self.assertEqual(self._post(expired).status_code, 401)

    # Unknown, inactive or deleted user -> 401

    def test_unknown_user_returns_401(self):
        unknown = self._token(sub=str(uuid.uuid4()))

        self.assertEqual(self._post(unknown).status_code, 401)

    def test_non_uuid_sub_returns_401(self):
        # A signed token whose sub is not a UUID cannot match a user.
        self.assertEqual(self._post(self._token(sub="not-a-uuid")).status_code, 401)

    def test_inactive_user_returns_401(self):
        token = self._token()
        self.editor.is_active = False
        self.editor.save()

        self.assertEqual(self._post(token).status_code, 401)

    def test_deleted_user_returns_401(self):
        token = self._token()
        self.editor.delete()

        self.assertEqual(self._post(token).status_code, 401)

    # Method and configuration

    def test_get_is_not_allowed(self):
        response = self.client.get(URL, **{SECRET_META_KEY: SECRET})

        self.assertEqual(response.status_code, 405)

    def test_unset_public_key_path_fails_loudly(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("JWT_PUBLIC_KEY_PATH", None)
            with self.assertRaises(RuntimeError):
                self._post(self._token())
