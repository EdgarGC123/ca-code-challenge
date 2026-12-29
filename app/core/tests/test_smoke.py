"""Smoke tests for the project setup. None of them touch the `legacy` (WordPress) alias."""

import pytest
from django.conf import settings
from django.db import connections

from config.routers import LegacyRouter


def test_core_is_installed():
    assert "core" in settings.INSTALLED_APPS


def test_legacy_alias_is_configured_as_mysql():
    assert settings.DATABASES["legacy"]["ENGINE"] == "django.db.backends.mysql"


def test_router_never_migrates_legacy():
    assert LegacyRouter().allow_migrate("legacy", "core") is False


@pytest.mark.django_db
def test_default_postgres_database_answers():
    with connections["default"].cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
