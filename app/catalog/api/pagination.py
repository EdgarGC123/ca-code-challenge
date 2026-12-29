from rest_framework.pagination import PageNumberPagination


class BrandPagination(PageNumberPagination):
    """Page-number pagination for GET /api/brands/ (DEC-049).

    Envelope: count, next, previous, results. `page_size` lets a reviewer
    page through the 5-brand dataset; the cap keeps queries bounded.
    """

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50
