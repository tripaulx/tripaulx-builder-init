"""Query-string filters of the request list."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter

from ..models import BacklogItem, RequestStatus

#: The filters, as the OpenAPI schema documents them.
FILTER_PARAMETERS = [
    OpenApiParameter("open", OpenApiTypes.BOOL, description="Only open requests."),
    OpenApiParameter("status", OpenApiTypes.STR),
    OpenApiParameter("kind", OpenApiTypes.STR),
    OpenApiParameter("created_by", OpenApiTypes.STR, description="User id."),
]


def filter_items(items: QuerySet[BacklogItem], params: Any) -> QuerySet[BacklogItem]:
    """Apply ``open``, ``status``, ``kind`` and ``created_by``, newest first.

    A ``created_by`` that cannot be a user id is ignored instead of failing.
    """
    if params.get("open") in ("1", "true"):
        items = items.filter(status__in=RequestStatus.open_states())
    if value := params.get("status"):
        items = items.filter(status=value)
    if value := params.get("kind"):
        items = items.filter(kind=value)
    if (value := params.get("created_by")) and _is_user_id(value):
        items = items.filter(created_by_id=value)
    return items.order_by("-created_at")


def _is_user_id(value: str) -> bool:
    """Whether ``value`` can be a primary key of the user model."""
    try:
        get_user_model()._meta.pk.to_python(value)
    except (ValidationError, ValueError, TypeError):
        return False
    return True
