"""Login endpoint: exchange a username and password for a one-hour JWT (DEC-062).

`POST /api/token/` with JSON `{"username": ..., "password": ...}`. A good login returns
`{access_token, token_type: "Bearer", expires_in: 3600}`. The token is signed with the private
key at JWT_PRIVATE_KEY_PATH, using `ca_shared.tokens.issue_token`. `sub` is the user's UUID and
`role` is the role stored in auth now.

Internal token check: `POST /internal/verify-token/` (DEC-063, DEC-064). The app calls it on every
PATCH. It needs the shared secret header, compared in constant time with AUTH_SERVICE_SECRET. It
verifies the JWT with the public key at JWT_PUBLIC_KEY_PATH and loads the user by `sub`. It returns
the role from the database, not the one in the token, so a role change takes effect at once.

Plain Django views, not DRF: auth has no DRF dependency. CSRF is exempt because these are JSON
APIs with no browser session. Every credential failure returns the same generic error.
"""

import hmac
import json
import os

from ca_shared.auth_client import SERVICE_SECRET_HEADER, TOKEN_FIELD
from ca_shared.tokens import DEFAULT_TTL_SECONDS, TokenError, issue_token, verify_token
from django.contrib.auth import authenticate
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.models import User

PRIVATE_KEY_ENV = "JWT_PRIVATE_KEY_PATH"
PUBLIC_KEY_ENV = "JWT_PUBLIC_KEY_PATH"
SERVICE_SECRET_ENV = "AUTH_SERVICE_SECRET"
GENERIC_LOGIN_ERROR = "Invalid username or password."
FORBIDDEN_ERROR = "Missing or wrong service secret."
TOKEN_REJECTED_ERROR = "Token is missing, invalid, expired, or its user is not active."


def _read_private_key():
    path = os.environ.get(PRIVATE_KEY_ENV, "").strip()
    if not path:
        raise RuntimeError(f"{PRIVATE_KEY_ENV} is not set; add it to .env.")
    with open(path, encoding="ascii") as handle:
        return handle.read()


def _credentials(request):
    """Return (username, password) from a JSON object body, or None if the body is malformed."""
    try:
        body = json.loads(request.body)
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(body, dict):
        return None
    username = body.get("username")
    password = body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    if not username or not password:
        return None
    return username, password


@csrf_exempt
@require_POST
def token(request):
    credentials = _credentials(request)
    if credentials is None:
        return JsonResponse(
            {"error": "Body must be a JSON object with string username and password."},
            status=400,
        )

    username, password = credentials
    # authenticate() rejects inactive users and unusable passwords (ModelBackend), and it runs
    # the password hasher for unknown usernames too, so timing does not reveal which case it was.
    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse({"error": GENERIC_LOGIN_ERROR}, status=401)

    access_token = issue_token(str(user.pk), user.role, _read_private_key())
    return JsonResponse(
        {
            "access_token": access_token,
            "token_type": "Bearer",
            "expires_in": DEFAULT_TTL_SECONDS,
        },
        status=200,
    )


def _read_public_key():
    path = os.environ.get(PUBLIC_KEY_ENV, "").strip()
    if not path:
        raise RuntimeError(f"{PUBLIC_KEY_ENV} is not set; add it to .env.")
    with open(path, encoding="ascii") as handle:
        return handle.read()


def _service_secret_matches(request):
    """Constant-time check of the shared secret header (DEC-063, DEC-064).

    A missing AUTH_SERVICE_SECRET is a configuration error and raises, so it shows as a 500
    and not as a silent 403 for every caller.
    """
    expected = os.environ.get(SERVICE_SECRET_ENV, "")
    if not expected:
        raise RuntimeError(f"{SERVICE_SECRET_ENV} is not set; add it to .env.")
    provided = request.headers.get(SERVICE_SECRET_HEADER, "")
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _token_from_body(request):
    """Return the token string from a JSON object body, or None if it is missing or malformed."""
    try:
        body = json.loads(request.body)
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(body, dict):
        return None
    token_value = body.get(TOKEN_FIELD)
    if not isinstance(token_value, str) or not token_value:
        return None
    return token_value


def _token_rejected():
    return JsonResponse({"error": TOKEN_REJECTED_ERROR}, status=401)


@csrf_exempt
@require_POST
def confirm_token(request):
    if not _service_secret_matches(request):
        return JsonResponse({"error": FORBIDDEN_ERROR}, status=403)

    token_value = _token_from_body(request)
    if token_value is None:
        return _token_rejected()

    try:
        claims = verify_token(token_value, _read_public_key())
    except TokenError:
        return _token_rejected()

    # The role comes from the database, never from the token, so a role change applies at once.
    try:
        user = User.objects.get(pk=claims.sub)
    except (User.DoesNotExist, ValidationError):
        # ValidationError: a signed token whose sub is not a UUID. It is not a user we know.
        return _token_rejected()
    if not user.is_active:
        return _token_rejected()

    return JsonResponse({"sub": str(user.pk), "role": user.role}, status=200)
