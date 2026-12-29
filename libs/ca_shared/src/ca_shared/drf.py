"""DRF authentication and permission classes for ``PATCH /api/brands/<slug>/`` (DEC-062 to DEC-065).

Needs the optional ``drf`` extra (Django and Django REST framework). Attach the classes
to the write view only; public pages and GET endpoints never inspect tokens::

    authentication_classes = [AuthServiceJWTAuthentication]
    permission_classes = [IsEditor]

Django settings read (names are part of the contract):

- ``CA_SHARED_JWT_PUBLIC_KEY``: public key as PEM text. Used when set and non-empty.
- ``CA_SHARED_JWT_PUBLIC_KEY_PATH``: path to a PEM file, used when the PEM setting is absent.
  One of the two is required.
- ``CA_SHARED_AUTH_VERIFY_URL``: auth's internal verify endpoint (required).
- ``CA_SHARED_SERVICE_SECRET``: shared service secret sent to auth (required).
- ``CA_SHARED_AUTH_TIMEOUT``: seconds to wait for auth (optional, default 10, DEC-063).

A missing required setting raises ``ImproperlyConfigured`` (a 500, not an outage).

Flow: no ``Authorization`` header -> ``None`` (DRF answers 401 because ``authenticate_header``
returns ``Bearer``). A wrong scheme, or a token that fails the local signature and expiry
check, -> 401. Then ``confirm_token``: rejected -> 401, unavailable -> 503, nothing saved.
``request.user`` carries ``sub`` and the role confirmed by auth, never the role in the JWT.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.permissions import BasePermission

from ca_shared.auth_client import (
    DEFAULT_TIMEOUT_SECONDS,
    AuthServiceUnavailable,
    TokenRejected,
    confirm_token,
)
from ca_shared.roles import EDITOR
from ca_shared.tokens import TokenError, verify_token

SCHEME = "Bearer"


class AuthServiceUnavailableError(exceptions.APIException):
    """503: auth could not confirm the token, so the write is refused (DEC-063)."""

    status_code = 503
    default_detail = "Authentication service unavailable."
    default_code = "service_unavailable"


@dataclass(frozen=True)
class AuthUser:
    """Small non-DB user: the token's ``sub`` and the role auth returned just now."""

    sub: str
    role: str

    is_authenticated = True
    is_anonymous = False

    def __str__(self) -> str:
        return self.sub


@cache
def _read_pem(path: str) -> str:
    return Path(path).read_text()


def _setting(name: str) -> str:
    value = getattr(settings, name, None)
    if not value:
        raise ImproperlyConfigured(f"{name} must be set")
    return value


def _public_key() -> str:
    pem = getattr(settings, "CA_SHARED_JWT_PUBLIC_KEY", None)
    if pem:
        return pem
    return _read_pem(_setting("CA_SHARED_JWT_PUBLIC_KEY_PATH"))


class AuthServiceJWTAuthentication(BaseAuthentication):
    def authenticate_header(self, request):
        return SCHEME

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts:
            return None
        if parts[0].lower() != SCHEME.lower().encode() or len(parts) != 2:
            raise exceptions.AuthenticationFailed("Invalid Authorization header.")
        try:
            token = parts[1].decode("ascii")
        except UnicodeDecodeError:
            raise exceptions.AuthenticationFailed("Invalid token.") from None

        try:
            claims = verify_token(token, _public_key())
        except TokenError:
            raise exceptions.AuthenticationFailed("Invalid or expired token.") from None

        verify_url = _setting("CA_SHARED_AUTH_VERIFY_URL")
        secret = _setting("CA_SHARED_SERVICE_SECRET")
        timeout = getattr(settings, "CA_SHARED_AUTH_TIMEOUT", DEFAULT_TIMEOUT_SECONDS)
        try:
            confirmed = confirm_token(token, verify_url, secret, timeout)
        except TokenRejected:
            raise exceptions.AuthenticationFailed("Token rejected.") from None
        except AuthServiceUnavailable:
            raise AuthServiceUnavailableError() from None

        if confirmed.sub != claims.sub:
            raise exceptions.AuthenticationFailed("Token rejected.")
        return AuthUser(sub=confirmed.sub, role=confirmed.role), token


class IsEditor(BasePermission):
    """Allow only an authenticated user whose confirmed role is ``editor``.

    Unauthenticated requests get 401 from DRF (the authenticator supplies the header).
    """

    message = "Editor role required."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and getattr(user, "is_authenticated", False) and getattr(user, "role", None) == EDITOR
        )
