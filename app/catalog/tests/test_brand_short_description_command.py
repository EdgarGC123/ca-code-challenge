"""Tests for the brand_short_description command (DEC-143): prints the stored column, raw, and writes nothing."""

from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from catalog.models import Brand
from catalog.tests.factories import make_brand


def run_command(slug):
    out = StringIO()
    call_command("brand_short_description", slug, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_prints_stored_text_without_trailing_newline():
    brand = make_brand(short_description="Stored summary & more")
    assert run_command(brand.slug) == "Stored summary & more"


@pytest.mark.django_db
def test_prints_nothing_when_stored_value_is_blank():
    brand = make_brand(short_description="")
    assert run_command(brand.slug) == ""


@pytest.mark.django_db
def test_unknown_slug_is_an_error():
    with pytest.raises(CommandError):
        run_command("no-such-brand")


@pytest.mark.django_db
def test_command_writes_nothing():
    brand = make_brand(short_description="Keep me")
    run_command(brand.slug)
    brand.refresh_from_db()
    assert brand.short_description == "Keep me"
    assert Brand.objects.count() == 1
