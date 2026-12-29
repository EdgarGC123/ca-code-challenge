from django.db.models import Count
from rest_framework import generics
from rest_framework.response import Response

from ca_shared.drf import IsEditor
from catalog.api.authentication import PublicKeyAwareJWTAuthentication
from catalog.api.pagination import BrandPagination
from catalog.api.queries import attach_top_reviews, brand_list_queryset
from catalog.api.serializers import (
    BrandCardSerializer,
    BrandShortDescriptionSerializer,
    IndustrySerializer,
)
from catalog.models import Industry


class IndustryList(generics.ListAPIView):
    """GET /api/industries/: every industry with its brand count, by name.

    One query: the count is a LEFT JOIN aggregate, so industries with no
    brands are listed with 0. The response is a plain JSON list, not a
    paginated envelope, even if a global pagination class is added later
    for brands (DEC-049 applies to brands only).
    """

    serializer_class = IndustrySerializer
    pagination_class = None
    queryset = Industry.objects.annotate(brand_count=Count("brand")).order_by("name", "id")


class BrandList(generics.ListAPIView):
    """GET /api/brands/: paginated brand cards (DEC-049 to DEC-051).

    Query params: `industry` (slug or comma-separated slugs), `sort` (allow-list,
    unknown values return 400 via the queryset), `page`, `page_size` (max 50).
    Public GET: no authentication classes are read (DEC-062).
    """

    serializer_class = BrandCardSerializer
    pagination_class = BrandPagination

    def get_queryset(self):
        return brand_list_queryset(
            industry=self.request.query_params.get("industry"),
            sort=self.request.query_params.get("sort"),
        )

    def list(self, request, *args, **kwargs):
        # Top reviews are fetched for the current page only (DEC-101).
        page = self.paginate_queryset(self.get_queryset())
        brands = attach_top_reviews(page)
        serializer = self.get_serializer(brands, many=True)
        return self.get_paginated_response(serializer.data)


class BrandShortDescriptionUpdate(generics.UpdateAPIView):
    """PATCH /api/brands/<slug>/: editor-only write of `short_description` (DEC-052, DEC-062 to DEC-064).

    Only PATCH is routed here: PUT, DELETE and GET return 405. Authentication and the
    editor check run before the brand is looked up, so an anonymous request gets 401 even
    for an unknown slug. A 200 returns the updated brand card, the same shape as a
    GET /api/brands/ row. The auth classes are set on this view only (DEC-062).
    """

    authentication_classes = [PublicKeyAwareJWTAuthentication]
    permission_classes = [IsEditor]
    http_method_names = ["patch", "options"]
    serializer_class = BrandShortDescriptionSerializer
    lookup_field = "slug"

    def get_queryset(self):
        return brand_list_queryset()

    def update(self, request, *args, **kwargs):
        brand = self.get_object()
        serializer = self.get_serializer(brand, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        # Re-read through the list queryset so the response carries the same annotations as GET.
        card = attach_top_reviews([self.get_queryset().get(pk=brand.pk)])[0]
        return Response(BrandCardSerializer(card).data)
