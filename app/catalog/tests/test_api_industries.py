"""GET /api/industries/ (B28): plain list, ordering, brand counts, one query, no token checks."""

import pytest
from django.urls import reverse

from catalog.tests.factories import make_brand, make_industry

pytestmark = pytest.mark.django_db

URL = reverse("catalog_api:industry_list")


def test_industries_are_a_plain_list_ordered_by_name_with_brand_counts(client):
    beta = make_industry(name="Beta", slug="beta")
    alpha = make_industry(name="Alpha", slug="alpha")
    make_industry(name="Empty", slug="empty")
    make_brand(industry=alpha)
    make_brand(industry=alpha)
    make_brand(industry=beta)

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == [
        {"slug": "alpha", "name": "Alpha", "brand_count": 2},
        {"slug": "beta", "name": "Beta", "brand_count": 1},
        {"slug": "empty", "name": "Empty", "brand_count": 0},
    ]


def test_empty_database_returns_empty_list(client):
    response = client.get(URL)
    assert response.status_code == 200
    assert response.json() == []


def test_industries_endpoint_runs_one_query(client, django_assert_num_queries):
    make_industry()
    make_industry()
    make_brand()
    # Anonymous request: no session or user lookup, so the list is the only query.
    with django_assert_num_queries(1):
        response = client.get(URL)
    assert len(response.json()) == 3


def test_get_ignores_authorization_header(client):
    # DEC-062: GET endpoints never inspect tokens, so a bogus token changes nothing.
    make_industry(name="Solo", slug="solo")
    response = client.get(URL, HTTP_AUTHORIZATION="Bearer not-a-real-token")
    assert response.status_code == 200
    assert response.json() == [{"slug": "solo", "name": "Solo", "brand_count": 0}]
