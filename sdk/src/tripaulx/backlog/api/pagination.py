"""Pagination of the request timeline."""

from rest_framework.pagination import PageNumberPagination


class ItemPagination(PageNumberPagination):
    """20 per page; clients may ask up to 100."""

    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100
