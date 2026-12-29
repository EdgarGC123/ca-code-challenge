"""PATCH /api/brands/<slug>/ over HTTP, with the auth client faked (DEC-043, DEC-063, DEC-064).

Tokens are signed with a keypair made at test time, and only its public half reaches the
app (CA_SHARED_JWT_PUBLIC_KEY). ``ca_shared.drf.confirm_token`` is replaced by a fake, so no
auth service runs. The fake records every call, so each test can check whether auth was
consulted, and each write test checks the saved row, not just the status code.
"""

import json
import time
import uuid
from unittest.mock import patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from datetime import timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from ca_shared.auth_client import AuthServiceUnavailable, ConfirmedUser, TokenRejected
from ca_shared.roles import EDITOR, READER
from ca_shared.tokens import issue_token
from catalog.models import Brand
from catalog.tests.factories import make_brand

pytestmark = pytest.mark.django_db

VERIFY_URL = "http://auth.test/internal/verify-token/"
SERVICE_SECRET = "test-service-secret"
USER_SUB = str(uuid.UUID(int=7))
LIST_URL = reverse("catalog_api:brand_list")


@pytest.fixture(scope="module")
def keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private_pem, public_pem


@pytest.fixture(autouse=True)
def auth_settings(keypair):
    _, public_pem = keypair
    with override_settings(
        CA_SHARED_JWT_PUBLIC_KEY=public_pem,
        CA_SHARED_AUTH_VERIFY_URL=VERIFY_URL,
        CA_SHARED_SERVICE_SECRET=SERVICE_SECRET,
        CA_SHARED_AUTH_TIMEOUT=10,
    ):
        yield


@pytest.fixture
def auth():
    """The fake auth client. By default auth confirms an active editor for USER_SUB."""
    with patch("ca_shared.drf.confirm_token") as fake:
        fake.return_value = ConfirmedUser(sub=USER_SUB, role=EDITOR)
        yield fake


@pytest.fixture
def brand():
    return make_brand(slug="patch-target", short_description="Before.")


def bearer(keypair, role=EDITOR, sub=USER_SUB, now=None, ttl_seconds=3600):
    private_pem, _ = keypair
    return "Bearer " + issue_token(sub, role, private_pem, ttl_seconds=ttl_seconds, now=now)


def patch_brand(client, slug, body, authorization=None):
    headers = {"HTTP_AUTHORIZATION": authorization} if authorization else {}
    return client.patch(
        reverse("catalog_api:brand_update", kwargs={"slug": slug}),
        data=json.dumps(body),
        content_type="application/json",
        **headers,
    )


def short_description_in_db(slug):
    return Brand.objects.get(slug=slug).short_description


def test_no_token_is_401_and_auth_is_not_called(client, brand, auth):
    response = patch_brand(client, brand.slug, {"short_description": "After."})

    assert response.status_code == 401
    auth.assert_not_called()
    assert short_description_in_db(brand.slug) == "Before."


@pytest.mark.parametrize("header", ["Bearer not.a.jwt", "Bearer", "Token abc", "Bearer a b"])
def test_malformed_token_is_401_and_auth_is_not_called(client, brand, auth, header):
    response = patch_brand(client, brand.slug, {"short_description": "After."}, header)

    assert response.status_code == 401
    auth.assert_not_called()
    assert short_description_in_db(brand.slug) == "Before."


def test_expired_token_is_401_and_auth_is_not_called(client, brand, auth, keypair):
    two_hours_ago = int(time.time()) - 7200
    expired = bearer(keypair, now=two_hours_ago, ttl_seconds=3600)

    response = patch_brand(client, brand.slug, {"short_description": "After."}, expired)

    assert response.status_code == 401
    auth.assert_not_called()
    assert short_description_in_db(brand.slug) == "Before."


def test_token_signed_by_another_key_is_401_and_auth_is_not_called(client, brand, auth):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    forged = "Bearer " + issue_token(USER_SUB, EDITOR, other_pem)

    response = patch_brand(client, brand.slug, {"short_description": "After."}, forged)

    assert response.status_code == 401
    auth.assert_not_called()
    assert short_description_in_db(brand.slug) == "Before."


def test_auth_rejecting_the_token_is_401_and_nothing_is_saved(client, brand, auth, keypair):
    auth.side_effect = TokenRejected("auth rejected the token")

    response = patch_brand(
        client, brand.slug, {"short_description": "After."}, bearer(keypair)
    )

    assert response.status_code == 401
    auth.assert_called_once()
    assert short_description_in_db(brand.slug) == "Before."


def test_reader_is_403_and_nothing_is_saved(client, brand, auth, keypair):
    auth.return_value = ConfirmedUser(sub=USER_SUB, role=READER)

    response = patch_brand(
        client, brand.slug, {"short_description": "After."}, bearer(keypair, role=READER)
    )

    assert response.status_code == 403
    auth.assert_called_once()
    assert short_description_in_db(brand.slug) == "Before."


def test_editor_is_200_and_the_value_is_persisted(client, brand, auth, keypair):
    response = patch_brand(
        client, brand.slug, {"short_description": "After."}, bearer(keypair)
    )

    assert response.status_code == 200, response.content
    assert response.json()["short_description"] == "After."
    assert short_description_in_db(brand.slug) == "After."
    auth.assert_called_once()
    _, verify_url, secret, _timeout = auth.call_args.args
    assert verify_url == VERIFY_URL
    assert secret == SERVICE_SECRET


@pytest.mark.parametrize(
    "reason",
    ["timed out", "connection refused", "HTTP 503", "malformed body"],
)
def test_auth_unavailable_is_503_and_nothing_is_saved(client, brand, auth, keypair, reason):
    auth.side_effect = AuthServiceUnavailable(reason)

    response = patch_brand(
        client, brand.slug, {"short_description": "After."}, bearer(keypair)
    )

    assert response.status_code == 503
    auth.assert_called_once()
    assert short_description_in_db(brand.slug) == "Before."


def test_unknown_slug_is_404_for_an_editor(client, auth, keypair):
    response = patch_brand(
        client, "no-such-brand", {"short_description": "After."}, bearer(keypair)
    )

    assert response.status_code == 404
    auth.assert_called_once()


def test_get_list_never_calls_auth(client, brand, auth):
    anonymous = client.get(LIST_URL)
    garbage_token = client.get(LIST_URL, HTTP_AUTHORIZATION="Bearer not.a.jwt")

    assert anonymous.status_code == 200
    assert garbage_token.status_code == 200
    auth.assert_not_called()


def test_editor_markup_is_stored_and_returned_as_plain_text(client, brand, auth, keypair):
    response = patch_brand(
        client,
        brand.slug,
        {"short_description": "<p>Fast <strong>&amp; fair</strong>.</p>"},
        bearer(keypair),
    )

    assert response.status_code == 200, response.content
    assert response.json()["short_description"] == "Fast & fair."
    assert short_description_in_db(brand.slug) == "Fast & fair."


def updated_at_in_db(slug):
    return Brand.objects.get(slug=slug).updated_at


def test_successful_patch_bumps_updated_at(client, auth, keypair):
    old = timezone.now() - timedelta(days=365)
    brand = make_brand(slug="bump-target", short_description="Before.", updated_at=old)

    before = timezone.now()
    response = patch_brand(client, brand.slug, {"short_description": "After."}, bearer(keypair))

    assert response.status_code == 200, response.content
    assert updated_at_in_db(brand.slug) >= before


@pytest.mark.parametrize(
    "caller, body, status",
    [
        ("anonymous", {"short_description": "After."}, 401),
        ("reader", {"short_description": "After."}, 403),
        ("auth down", {"short_description": "After."}, 503),
        ("editor", {"name": "Renamed"}, 400),
        ("editor", {"short_description": "x" * 301}, 400),
    ],
)
def test_rejected_patch_leaves_updated_at_unchanged(client, auth, keypair, caller, body, status):
    old = timezone.now() - timedelta(days=365)
    brand = make_brand(slug="reject-target", short_description="Before.", updated_at=old)
    if caller == "reader":
        auth.return_value = ConfirmedUser(sub=USER_SUB, role=READER)
    elif caller == "auth down":
        auth.side_effect = AuthServiceUnavailable("HTTP 503")
    authorization = None if caller == "anonymous" else bearer(keypair)

    response = patch_brand(client, brand.slug, body, authorization)

    assert response.status_code == status, response.content
    assert updated_at_in_db(brand.slug) == old
