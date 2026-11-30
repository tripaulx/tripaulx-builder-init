"""Base of the central views: public schema only, no account token."""

from __future__ import annotations

from django.db import connection
from django.http import Http404
from django_tenants.utils import get_public_schema_name
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.throttling import ScopedRateThrottle

from tripaulx.accounts.api.views.base import AccountsAPIView

from ...conf import app_settings


def on_public_schema() -> bool:
    """Whether the request was routed to the public schema."""
    return bool(connection.schema_name == get_public_schema_name())


class CentralAPIView(AccountsAPIView):
    """A step of the central login.

    It only exists on the public schema: inside a workspace it is a 404, so a
    workspace can never be asked to act as the central login. The steps are
    tied together by the ticket and the central session, not by a JWT.
    """

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """Answer 404 when the central login is off or this is a workspace."""
        if not app_settings.CENTRAL_LOGIN_ENABLED or not on_public_schema():
            raise Http404
        super().initial(request, *args, **kwargs)
