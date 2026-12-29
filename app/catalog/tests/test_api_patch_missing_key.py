"""PATCH /api/brands/<slug>/ when the public key file is missing or is a directory (F05, DEC-140).

A missing key must give 503 and save nothing, not a 500. The key is read from a path, with the
PEM setting left empty, so the read fails. Auth is not called, because the key read happens before
the token is confirmed. Public GET endpoints still work.
"""

import pytest
from django.test import override_settings
from django.urls import reverse

from catalog.models import Brand
from catalog.tests.factories import make_brand

pytestmark = pytest.mark.django_db

LIST_URL = reverse("catalog_api:brand_list")


@pytest.fixture
def brand():
    return make_brand(slug="missing-key-target", short_description="Before.")


def patch_with_bearer(client, slug):
    return client.patch(
        f"/api/brands/{slug}/",
        data={"short_description": "After."},
        content_type="application/json",
        HTTP_AUTHORIZATION="Bearer a.b.c",
    )


@pytest.mark.parametrize("make_path", ["missing", "directory"])
def test_missing_or_directory_public_key_is_503_and_nothing_is_saved(client, brand, tmp_path, make_path):
    key_path = tmp_path / "jwt_public.pem"
    if make_path == "directory":
        key_path.mkdir()
    with override_settings(CA_SHARED_JWT_PUBLIC_KEY="", CA_SHARED_JWT_PUBLIC_KEY_PATH=str(key_path)):
        response = patch_with_bearer(client, brand.slug)

    assert response.status_code == 503
    brand.refresh_from_db()
    assert brand.short_description == "Before."


def test_public_get_still_works_when_public_key_is_missing(client, brand, tmp_path):
    with override_settings(CA_SHARED_JWT_PUBLIC_KEY="", CA_SHARED_JWT_PUBLIC_KEY_PATH=str(tmp_path / "none.pem")):
        response = client.get(LIST_URL)

    assert response.status_code == 200
    assert Brand.objects.filter(slug=brand.slug).exists()
