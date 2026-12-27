"""Pagination of the list: stable while new notifications arrive."""

from rest_framework.pagination import CursorPagination


class NotificationPagination(CursorPagination):
    """Newest first, 30 per page; clients may ask up to 100."""

    page_size = 30
    page_size_query_param = "page_size"
    max_page_size = 100
    ordering = ("-created_at", "-id")
