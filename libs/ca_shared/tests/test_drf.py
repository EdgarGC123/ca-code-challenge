import pytest
from django.core.exceptions import ImproperlyConfigured
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from ca_shared import drf
from ca_shared.auth_client import AuthServiceUnavailable, ConfirmedUser, TokenRejected
from ca_shared.roles import EDITOR, READER
from ca_shared.tokens import issue_token

SUB = "764511ba-166d-5055-9720-446d32d3567c"


class WriteView(APIView):
    authentication_classes = [drf.AuthServiceJWTAuthentication]
    permission_classes = [drf.IsEditor]

    def patch(self, request, *args, **kwargs):
        return Response({"sub": request.user.sub, "role": request.user.role})


@pytest.fixture
def cfg(settings, key_pair):
    settings.CA_SHARED_JWT_PUBLIC_KEY = key_pair[1]
    settings.CA_SHARED_AUTH_VERIFY_URL = "http://auth.test/verify"
    settings.CA_SHARED_SERVICE_SECRET = "placeholder-secret"
    return settings


@pytest.fixture
def calls(monkeypatch):
    """Fake confirm_token; set ``calls.result`` to a ConfirmedUser or an exception."""

    class Fake:
        result = ConfirmedUser(sub=SUB, role=EDITOR)
        seen = []

        def __call__(self, token, url, secret, timeout):
            self.seen.append((token, url, secret, timeout))
            if isinstance(self.result, Exception):
                raise self.result
            return self.result

    fake = Fake()
    fake.seen = []
    monkeypatch.setattr(drf, "confirm_token", fake)
    return fake


def patch(header=None):
    extra = {"HTTP_AUTHORIZATION": header} if header is not None else {}
    request = APIRequestFactory().patch("/api/brands/x/", {}, format="json", **extra)
    return WriteView.as_view()(request)


def good_token(key_pair, role=EDITOR, **kwargs):
    return issue_token(SUB, role, key_pair[0], **kwargs)


def test_success_uses_role_from_auth_not_jwt(cfg, calls, key_pair):
    calls.result = ConfirmedUser(sub=SUB, role=EDITOR)
    token = good_token(key_pair, role=READER)  # JWT says reader, auth says editor
    response = patch(f"Bearer {token}")
    assert response.status_code == 200
    assert response.data == {"sub": SUB, "role": EDITOR}
    assert calls.seen == [(token, "http://auth.test/verify", "placeholder-secret", 10.0)]


def test_auth_downgrade_beats_editor_jwt_with_403(cfg, calls, key_pair):
    calls.result = ConfirmedUser(sub=SUB, role=READER)
    response = patch(f"Bearer {good_token(key_pair, role=EDITOR)}")
    assert response.status_code == 403


def test_no_header_is_401_with_bearer_challenge(cfg, calls):
    response = patch()
    assert response.status_code == 401
    assert response["WWW-Authenticate"] == "Bearer"
    assert calls.seen == []


@pytest.mark.parametrize("header", ["Basic abc", "Bearer", "Bearer a b", "Token abc"])
def test_bad_scheme_or_shape_is_401(cfg, calls, header):
    assert patch(header).status_code == 401
    assert calls.seen == []


def test_garbage_jwt_is_401_without_calling_auth(cfg, calls):
    assert patch("Bearer not.a.jwt").status_code == 401
    assert calls.seen == []


def test_expired_jwt_is_401_without_calling_auth(cfg, calls, key_pair):
    token = good_token(key_pair, ttl_seconds=60, now=1_000_000)
    assert patch(f"Bearer {token}").status_code == 401
    assert calls.seen == []


def test_jwt_signed_by_other_key_is_401(cfg, calls):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    other = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    assert patch(f"Bearer {issue_token(SUB, EDITOR, other)}").status_code == 401
    assert calls.seen == []


def test_auth_rejection_is_401(cfg, calls, key_pair):
    calls.result = TokenRejected("no")
    assert patch(f"Bearer {good_token(key_pair)}").status_code == 401


def test_auth_unavailable_is_503(cfg, calls, key_pair):
    calls.result = AuthServiceUnavailable("down")
    response = patch(f"Bearer {good_token(key_pair)}")
    assert response.status_code == 503


def test_sub_mismatch_between_jwt_and_auth_is_401(cfg, calls, key_pair):
    calls.result = ConfirmedUser(sub="someone-else", role=EDITOR)
    assert patch(f"Bearer {good_token(key_pair)}").status_code == 401


def test_public_key_can_come_from_a_file(cfg, calls, key_pair, tmp_path):
    path = tmp_path / "public.pem"
    path.write_text(key_pair[1])
    cfg.CA_SHARED_JWT_PUBLIC_KEY = ""
    cfg.CA_SHARED_JWT_PUBLIC_KEY_PATH = str(path)
    assert patch(f"Bearer {good_token(key_pair)}").status_code == 200


def test_timeout_setting_is_passed_through(cfg, calls, key_pair):
    cfg.CA_SHARED_AUTH_TIMEOUT = 3
    patch(f"Bearer {good_token(key_pair)}")
    assert calls.seen[0][3] == 3


def test_missing_setting_raises_improperly_configured(cfg, calls, key_pair):
    cfg.CA_SHARED_SERVICE_SECRET = ""
    with pytest.raises(ImproperlyConfigured):
        patch(f"Bearer {good_token(key_pair)}")


def test_is_editor_denies_anonymous_and_reader():
    class R:
        def __init__(self, user):
            self.user = user

    perm = drf.IsEditor()
    assert not perm.has_permission(R(None), None)
    assert not perm.has_permission(R(drf.AuthUser(SUB, READER)), None)
    assert perm.has_permission(R(drf.AuthUser(SUB, EDITOR)), None)
