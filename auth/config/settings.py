"""Django settings for the `auth` service (DEC-027, DEC-031).

Everything environment-specific comes from environment variables (DEC-070 pattern).
Secrets have no defaults, so a missing value fails at startup.

Own Postgres database and login (DEC-027, DEC-069 pattern). The `legacy` alias and router
match app/ (DEC-001, DEC-002, DEC-068). The custom user model (UUID id, role; DEC-036, DEC-042)
is `accounts.User`. It must exist before the first migration, so it is set here first.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_required(name):
    value = os.environ.get(name, "")
    if not value:
        raise ImproperlyConfigured(f"Set {name} in .env")
    return value


SECRET_KEY = env_required("AUTH_SECRET_KEY")
DEBUG = os.environ.get("AUTH_DEBUG", "0").lower() in {"1", "true", "yes"}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("AUTH_ALLOWED_HOSTS", "localhost,127.0.0.1,auth").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
]

# Custom user with a UUID primary key and a role (DEC-036, DEC-042). Set before the first migration.
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    # Auth's own data: Postgres, separate login and database (DEC-027, DEC-033).
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("AUTH_DB_NAME", "auth"),
        "USER": os.environ.get("AUTH_DB_USER", "auth"),
        "PASSWORD": env_required("AUTH_DB_PASSWORD"),
        "HOST": os.environ.get("AUTH_DB_HOST", "postgres"),
        "PORT": os.environ.get("AUTH_DB_PORT", "5432"),
    },
    # WordPress source: MariaDB, read-only user, SELECT only (DEC-001, DEC-002, DEC-068).
    "legacy": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ.get("LEGACY_DB_NAME", "wp"),
        "USER": os.environ.get("LEGACY_DB_USER", "wp_readonly"),
        "PASSWORD": env_required("LEGACY_DB_PASSWORD"),
        "HOST": "db",
        "PORT": "3306",
        "OPTIONS": {"charset": "utf8mb4"},
    },
}

DATABASE_ROUTERS = ["config.routers.LegacyRouter"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
