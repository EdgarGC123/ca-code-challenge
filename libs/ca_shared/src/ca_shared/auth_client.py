"""Confirms a token with the auth service before a write (DEC-063, DEC-064, DEC-065).

The app checks a token's signature and expiry locally first, then calls ``confirm_token``.
Auth looks the user up on every call, so a disabled user or a changed role takes effect on
the very next save.

The call fails closed. Only a 200 with a well-formed body confirms a user. A 401 raises
``TokenRejected``. Anything else (timeout, connection error, 5xx, any other status, a
redirect, a malformed body) raises ``AuthServiceUnavailable``, and the caller must save
nothing.

Uses only the standard library (``urllib.request``), so the package gains no dependency.
"""

import json
import urllib.request
from dataclasses import dataclass
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit

from ca_shared.roles import ALL_ROLES

SERVICE_SECRET_HEADER = "X-CA-Service-Secret"
TOKEN_FIELD = "token"
DEFAULT_TIMEOUT_SECONDS = 10.0


class TokenRejected(Exception):
    """Auth answered 401: the token is unknown, expired, or its user is inactive or deleted."""


class AuthServiceUnavailable(Exception):
    """Auth could not confirm the token. The caller must return 503 and save nothing."""


@dataclass(frozen=True)
class ConfirmedUser:
    sub: str
    role: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse to follow redirects, so the service secret is never sent to another URL.

    A 3xx then reaches ``confirm_token`` as an HTTPError with that status, which is unavailable.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def confirm_token(
    token: str,
    verify_url: str,
    service_secret: str,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> ConfirmedUser:
    """POST the token to auth's verify endpoint and return the confirmed user.

    Raises ValueError for bad arguments (an empty token or secret, a non-http(s) URL, a
    non-positive timeout). A configuration error is not an outage, so it is not reported
    as one. Raises TokenRejected on 401 and AuthServiceUnavailable for everything else that
    fails. Error messages never include the token or the secret.
    """
    if not isinstance(token, str) or not token:
        raise ValueError("token must be a non-empty str")
    if not isinstance(service_secret, str) or not service_secret:
        raise ValueError("service_secret must be a non-empty str")
    if not isinstance(verify_url, str) or urlsplit(verify_url).scheme not in ("http", "https"):
        raise ValueError("verify_url must be an http or https URL")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        raise ValueError(f"timeout must be a positive number, got {timeout!r}")

    body = json.dumps({TOKEN_FIELD: token}).encode("utf-8")
    request = urllib.request.Request(
        verify_url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", SERVICE_SECRET_HEADER: service_secret},
    )
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            status = response.status
            raw = response.read()
    except HTTPError as exc:
        if exc.code == 401:
            raise TokenRejected("auth rejected the token") from exc
        raise AuthServiceUnavailable(f"auth returned HTTP {exc.code}") from exc
    except (OSError, HTTPException) as exc:
        # Covers URLError, socket timeouts (including a timeout while reading the body),
        # connection resets and malformed status lines.
        raise AuthServiceUnavailable(f"auth call failed: {type(exc).__name__}") from exc

    if status != 200:
        raise AuthServiceUnavailable(f"auth returned HTTP {status}")
    return _parse_confirmation(raw)


def _parse_confirmation(raw: bytes) -> ConfirmedUser:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise AuthServiceUnavailable("auth returned a body that is not JSON") from exc
    if not isinstance(data, dict):
        raise AuthServiceUnavailable("auth body is not a JSON object")
    sub = data.get("sub")
    role = data.get("role")
    if not isinstance(sub, str) or not sub:
        raise AuthServiceUnavailable("auth body has no usable sub")
    if role not in ALL_ROLES:
        raise AuthServiceUnavailable("auth body has an unknown role")
    return ConfirmedUser(sub=sub, role=role)
