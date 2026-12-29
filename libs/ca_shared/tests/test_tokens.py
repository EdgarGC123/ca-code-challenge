import base64
import hashlib
import hmac
import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from ca_shared import tokens
from ca_shared.roles import ALL_ROLES, EDITOR, READER
from ca_shared.tokens import (
    CLAIM_EXP,
    CLAIM_IAT,
    CLAIM_ROLE,
    CLAIM_SUB,
    TokenClaims,
    TokenError,
    TokenExpired,
    TokenInvalid,
    issue_token,
    verify_token,
)

SUB = "3f0c9a52-6d1e-5b7a-8c2f-0e4d9b1a7c63"


def _pem_pair():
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


@pytest.fixture(scope="module")
def keys():
    return _pem_pair()


@pytest.fixture(scope="module")
def other_keys():
    return _pem_pair()


@pytest.fixture
def private_pem(keys):
    return keys[0]


@pytest.fixture
def public_pem(keys):
    return keys[1]


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def test_claim_names_match_the_contract():
    assert CLAIM_SUB == "sub"
    assert CLAIM_ROLE == "role"
    assert CLAIM_IAT == "iat"
    assert CLAIM_EXP == "exp"


def test_token_errors_are_token_error_subclasses():
    assert issubclass(TokenExpired, TokenError)
    assert issubclass(TokenInvalid, TokenError)


@pytest.mark.parametrize("role", [READER, EDITOR])
def test_issue_then_verify_round_trips_claims(private_pem, public_pem, role):
    now = int(time.time())
    token = issue_token(SUB, role, private_pem, now=now)
    claims = verify_token(token, public_pem)
    assert claims == TokenClaims(sub=SUB, role=role, iat=now, exp=now + 3600)


def test_default_ttl_is_one_hour(private_pem, public_pem):
    now = int(time.time())
    claims = verify_token(issue_token(SUB, EDITOR, private_pem, now=now), public_pem)
    assert claims.exp - claims.iat == 3600


def test_custom_ttl_sets_expiry(private_pem, public_pem):
    now = int(time.time())
    token = issue_token(SUB, READER, private_pem, ttl_seconds=120, now=now)
    claims = verify_token(token, public_pem)
    assert claims.exp == now + 120


def test_token_header_uses_rs256(private_pem):
    token = issue_token(SUB, READER, private_pem)
    assert jwt.get_unverified_header(token)["alg"] == "RS256"


def test_expired_token_raises_token_expired(private_pem, public_pem):
    issued = int(time.time()) - 7200
    token = issue_token(SUB, EDITOR, private_pem, ttl_seconds=3600, now=issued)
    with pytest.raises(TokenExpired):
        verify_token(token, public_pem)


def test_leeway_accepts_a_token_just_past_expiry(private_pem, public_pem):
    issued = int(time.time()) - 100
    token = issue_token(SUB, EDITOR, private_pem, ttl_seconds=60, now=issued)
    with pytest.raises(TokenExpired):
        verify_token(token, public_pem, leeway=0)
    assert verify_token(token, public_pem, leeway=120).sub == SUB


def test_wrong_public_key_is_rejected(private_pem, other_keys):
    token = issue_token(SUB, READER, private_pem)
    with pytest.raises(TokenInvalid):
        verify_token(token, other_keys[1])


def test_tampered_payload_is_rejected(private_pem, public_pem):
    token = issue_token(SUB, READER, private_pem)
    header, payload, signature = token.split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    claims[CLAIM_ROLE] = EDITOR
    forged = ".".join([header, _b64url(json.dumps(claims).encode()), signature])
    with pytest.raises(TokenInvalid):
        verify_token(forged, public_pem)


def test_hs256_token_signed_with_the_public_key_is_rejected(public_pem):
    # Classic algorithm-confusion attack: sign HS256 using the public key bytes as the HMAC
    # secret. PyJWT refuses to encode that, so the forgery is built by hand.
    now = int(time.time())
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64url(
        json.dumps({CLAIM_SUB: SUB, CLAIM_ROLE: EDITOR, CLAIM_IAT: now, CLAIM_EXP: now + 60}).encode()
    )
    signing_input = f"{header}.{payload}".encode()
    digest = hmac.new(public_pem.encode(), signing_input, hashlib.sha256).digest()
    forged = f"{header}.{payload}.{_b64url(digest)}"
    with pytest.raises(TokenInvalid):
        verify_token(forged, public_pem)


def test_unsigned_none_token_is_rejected(public_pem):
    now = int(time.time())
    payload = {CLAIM_SUB: SUB, CLAIM_ROLE: EDITOR, CLAIM_IAT: now, CLAIM_EXP: now + 60}
    forged = jwt.encode(payload, None, algorithm="none")
    with pytest.raises(TokenInvalid):
        verify_token(forged, public_pem)


def test_missing_role_claim_is_rejected(private_pem, public_pem):
    now = int(time.time())
    payload = {CLAIM_SUB: SUB, CLAIM_IAT: now, CLAIM_EXP: now + 60}
    token = jwt.encode(payload, private_pem, algorithm="RS256")
    with pytest.raises(TokenInvalid):
        verify_token(token, public_pem)


def test_unknown_role_claim_is_rejected(private_pem, public_pem):
    now = int(time.time())
    payload = {CLAIM_SUB: SUB, CLAIM_ROLE: "admin", CLAIM_IAT: now, CLAIM_EXP: now + 60}
    token = jwt.encode(payload, private_pem, algorithm="RS256")
    with pytest.raises(TokenInvalid):
        verify_token(token, public_pem)


def test_malformed_string_is_rejected(public_pem):
    with pytest.raises(TokenInvalid):
        verify_token("not-a-jwt", public_pem)


def test_issue_rejects_a_role_outside_all_roles(private_pem):
    assert "admin" not in ALL_ROLES
    with pytest.raises(ValueError):
        issue_token(SUB, "admin", private_pem)


def test_issue_rejects_an_empty_or_non_string_sub(private_pem):
    with pytest.raises(ValueError):
        issue_token("", READER, private_pem)
    with pytest.raises(TypeError):
        issue_token(123, READER, private_pem)


@pytest.mark.parametrize("ttl", [0, -1, True, 1.5])
def test_issue_rejects_a_bad_ttl(private_pem, ttl):
    with pytest.raises(ValueError):
        issue_token(SUB, READER, private_pem, ttl_seconds=ttl)


def test_verify_rejects_a_negative_leeway(private_pem, public_pem):
    token = issue_token(SUB, READER, private_pem)
    with pytest.raises(ValueError):
        verify_token(token, public_pem, leeway=-1)


def test_module_exports_the_public_names():
    for name in ("issue_token", "verify_token", "TokenError", "TokenExpired", "TokenInvalid"):
        assert hasattr(tokens, name)
