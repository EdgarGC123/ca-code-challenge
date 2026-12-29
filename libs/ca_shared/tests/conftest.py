"""Minimal Django setup for the DRF tests: no project, no database, no apps (DEC-065)."""

import django
import pytest
from django.conf import settings as django_settings


def pytest_configure():
    if not django_settings.configured:
        django_settings.configure(
            SECRET_KEY="test-only",
            USE_TZ=True,
            INSTALLED_APPS=[],
            DATABASES={},
            REST_FRAMEWORK={
                "DEFAULT_AUTHENTICATION_CLASSES": [],
                "DEFAULT_PERMISSION_CLASSES": [],
                "UNAUTHENTICATED_USER": None,
            },
        )
    django.setup()


@pytest.fixture
def settings():
    """Tiny stand-in for pytest-django's ``settings`` fixture: set attributes, undone after."""
    from django.test import override_settings

    class Proxy:
        def __setattr__(self, name, value):
            overrides[name] = value
            ctx.disable()
            ctx.options = dict(overrides)
            ctx.enable()

    overrides = {}
    ctx = override_settings()
    ctx.enable()
    try:
        yield Proxy()
    finally:
        ctx.disable()


@pytest.fixture(scope="session")
def key_pair():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    return private, public
