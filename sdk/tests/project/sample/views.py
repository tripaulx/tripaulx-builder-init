"""View that reports how the request was routed (schema, paths, reverse)."""

from django.db import connection
from django.http import HttpRequest, JsonResponse
from django.urls import reverse


def whoami(request: HttpRequest) -> JsonResponse:
    """Return the schema that answered and the URLs the request saw."""
    return JsonResponse(
        {
            "schema": connection.schema_name,
            "path": request.path,
            "path_info": request.path_info,
            "reverse": reverse("whoami"),
        }
    )
