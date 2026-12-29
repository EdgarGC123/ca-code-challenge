"""JWT issuing and verification shared by the app and auth services (DEC-062, DEC-065).

Auth signs tokens with an RSA private key (RS256). The app verifies them with the matching
public key and never holds the private key, so a leaked app key cannot forge tokens.

Claims carried in every token:

- ``sub``: the user's UUID as a string.
- ``role``: one of ``roles.ALL_ROLES``.
- ``iat`` and ``exp``: issued-at and expiry, as integer Unix seconds.

Keys are passed in as PEM text. This module never reads keys from the environment or files.
"""

import time
from dataclasses import dataclass

import jwt

from ca_shared.roles import ALL_ROLES

CLAIM_SUB = "sub"
CLAIM_ROLE = "role"
CLAIM_IAT = "iat"
CLAIM_EXP = "exp"

ALGORITHM = "RS256"
DEFAULT_TTL_SECONDS = 3600
_REQUIRED_CLAIMS = [CLAIM_SUB, CLAIM_ROLE, CLAIM_IAT, CLAIM_EXP]


class TokenError(Exception):
    """Base class for token verification failures."""


class TokenExpired(TokenError):
    """The token's signature is valid but its ``exp`` has passed (beyond any leeway)."""


class TokenInvalid(TokenError):
    """The token is malformed, has a bad signature or wrong algorithm, is missing a claim,
    or carries an unknown role."""


@dataclass(frozen=True)
class TokenClaims:
    sub: str
    role: str
    iat: int
    exp: int


def issue_token(
    sub: str,
    role: str,
    private_key_pem: str,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    now: int | None = None,
) -> str:
    """Return a signed RS256 JWT for ``sub`` with ``role``, valid for ``ttl_seconds``.

    ``now`` is Unix seconds and defaults to the current time; tests pass it explicitly.
    Raises TypeError for a non-str ``sub``, ValueError for an empty ``sub``, a role outside
    ``ALL_ROLES``, or a ``ttl_seconds`` that is not a positive int (bool is rejected).
    """
    if not isinstance(sub, str):
        raise TypeError(f"sub must be a str, not {type(sub).__name__}")
    if not sub:
        raise ValueError("sub must not be empty")
    if role not in ALL_ROLES:
        raise ValueError(f"role must be one of {ALL_ROLES}, got {role!r}")
    if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or ttl_seconds < 1:
        raise ValueError(f"ttl_seconds must be a positive int, got {ttl_seconds!r}")

    issued_at = int(time.time()) if now is None else now
    payload = {
        CLAIM_SUB: sub,
        CLAIM_ROLE: role,
        CLAIM_IAT: issued_at,
        CLAIM_EXP: issued_at + ttl_seconds,
    }
    return jwt.encode(payload, private_key_pem, algorithm=ALGORITHM)


def verify_token(token: str, public_key_pem: str, leeway: int = 0) -> TokenClaims:
    """Check the token's signature and expiry and return its claims.

    ``leeway`` is seconds of clock skew allowed past ``exp``. Only RS256 is accepted, so a
    token claiming ``none`` or HS256 is rejected even if it is otherwise well formed.

    Raises TokenExpired if ``exp`` has passed, and TokenInvalid for everything else that
    fails: bad signature, wrong algorithm, missing claim, or a role outside ``ALL_ROLES``.
    """
    if leeway < 0:
        raise ValueError(f"leeway must not be negative, got {leeway}")
    try:
        claims = jwt.decode(
            token,
            public_key_pem,
            algorithms=[ALGORITHM],
            leeway=leeway,
            options={"require": _REQUIRED_CLAIMS},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpired(str(exc)) from exc
    except jwt.InvalidTokenError as exc:
        raise TokenInvalid(str(exc)) from exc

    sub = claims[CLAIM_SUB]
    role = claims[CLAIM_ROLE]
    if not isinstance(sub, str) or not sub:
        raise TokenInvalid("sub claim must be a non-empty string")
    if role not in ALL_ROLES:
        raise TokenInvalid(f"unknown role claim: {role!r}")
    return TokenClaims(sub=sub, role=role, iat=claims[CLAIM_IAT], exp=claims[CLAIM_EXP])
