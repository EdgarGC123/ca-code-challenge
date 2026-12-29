"""Authentication for PATCH /api/brands/<slug>/: the shared class, plus a missing-key guard (F05, DEC-140).

ca_shared reads the public key file on each request. If the file is missing, unreadable or a
directory (a bind mount of an absent host file creates a directory), that read raises OSError. The
shared class does not catch it, so the request would be a 500. This subclass turns that one case
into the existing 503 (DEC-063, fail closed) and logs the reason. It lives in app/, so it needs no
ca_shared release.
"""

import logging

from django.conf import settings

from ca_shared.drf import AuthServiceJWTAuthentication, AuthServiceUnavailableError

logger = logging.getLogger(__name__)


class PublicKeyAwareJWTAuthentication(AuthServiceJWTAuthentication):
    def authenticate(self, request):
        try:
            return super().authenticate(request)
        except OSError as exc:
            # Log the path and the error type only. The key contents are never read into the message.
            logger.error(
                "JWT public key unavailable at %s (%s); refusing the write with 503. "
                "Run 'make keys' and recreate app (see README, Keys).",
                getattr(settings, "CA_SHARED_JWT_PUBLIC_KEY_PATH", "<unset>"),
                type(exc).__name__,
            )
            raise AuthServiceUnavailableError() from None
