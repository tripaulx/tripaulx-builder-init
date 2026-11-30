"""``permission/``: what the signed-in user may do (the UI turns on from it)."""

from __future__ import annotations

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from tripaulx.backlog.services import items

from ..serializers import PermissionSerializer


class PermissionView(APIView):
    """Whether the user reports, whether they handle, and how many are new."""

    serializer_class = PermissionSerializer

    def get(self, request: Request) -> Response:
        """Return the permissions; ``new_count`` is 0 for non-admins."""
        is_admin = items.is_admin(request.user)
        return Response(
            {
                "can_report": items.can_report(request.user),
                "is_admin": is_admin,
                "new_count": items.new_count() if is_admin else 0,
            }
        )
