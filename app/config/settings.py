"""Django settings for the `app` service.

Everything environment-specific comes from environment variables (DEC-070).
Secrets have no defaults, so a missing value fails at startup.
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


SECRET_KEY = env_required("DJANGO_SECRET_KEY")
DEBUG = os.environ.get("DJANGO_DEBUG", "0").lower() in {"1", "true", "yes"}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,app").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "core",
    "catalog",
]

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
    # Django's own data: Postgres, separate login and database (DEC-027, DEC-069).
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("APP_DB_NAME", "app"),
        "USER": os.environ.get("APP_DB_USER", "app"),
        "PASSWORD": env_required("APP_DB_PASSWORD"),
        "HOST": os.environ.get("APP_DB_HOST", "postgres"),
        "PORT": os.environ.get("APP_DB_PORT", "5432"),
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

# Compiled frontend (DEC-054, DEC-061). The Docker image copies Vite's output to /frontend_dist/dist,
# so dist/main.css is served at /static/dist/main.css. FRONTEND_STATIC_ROOT overrides the folder
# for runs outside Docker, after `make frontend-build`.
STATICFILES_DIRS = [Path(os.environ.get("FRONTEND_STATIC_ROOT", "/frontend_dist"))]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Protected PATCH /api/brands/<slug>/ (DEC-062 to DEC-065). These names are read by ca_shared.drf.
# The public key is the only key the app holds; the private key stays with auth.
CA_SHARED_JWT_PUBLIC_KEY_PATH = os.environ.get("JWT_PUBLIC_KEY_PATH", "/keys/jwt_public.pem")
CA_SHARED_AUTH_VERIFY_URL = os.environ.get(
    "AUTH_VERIFY_URL", "http://auth:8001/internal/verify-token/"
)
CA_SHARED_SERVICE_SECRET = env_required("AUTH_SERVICE_SECRET")
# Seconds to wait for auth before failing closed with 503 (DEC-063).
CA_SHARED_AUTH_TIMEOUT = 10

# DRF for the public read API (DEC-048). No authentication classes: GET
# endpoints never inspect tokens (DEC-062). The protected PATCH in Pillar 5
# sets its own authentication on that view.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}
