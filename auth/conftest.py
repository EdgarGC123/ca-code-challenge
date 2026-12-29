"""Shared pytest setup. Tests never touch WordPress (DEC-001, DEC-002).

Mirroring `legacy` onto `default` stops pytest-django from creating a test database
for the WordPress alias. If a test ever reaches for `legacy`, it lands on the
throwaway test database, not on the read-only WordPress source. Same rule as app/conftest.py.
"""


def pytest_configure():
    from django.conf import settings

    settings.DATABASES["legacy"]["TEST"] = {"MIRROR": "default"}
