"""Platform staff: list the workspaces and ask for a support pass.

Public schema only, for an active ``is_staff`` user authenticated there. The
pass is redeemed in the workspace like any other (``api/auth/enter/``).

:class:`PlatformStaffAPIView` is the gate itself, shared with the other
platform staff endpoints (e.g. ``tripaulx.partners`` creating partners).
"""

from __future__ import annotations

from django.http import Http404
from django.utils.translation import gettext as _
from django_tenants.utils import get_public_schema_name, get_tenant_model
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.views.base import AccountsAPIView
from tripaulx.accounts.services.errors import NotFound
from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.tenants.services.domains import workspace_url

from ...conf import app_settings
from ...services import pass_binding, support
from .. import openapi
from ..serializers import WorkspaceSerializer
from .base import on_public_schema


class PlatformStaffAPIView(AccountsAPIView):
    """Only on the public schema, only for active platform staff.

    404 on any other schema; 401 without the JWT of the public schema (a
    workspace token is refused by the schema check); 403 for anyone who is not
    an active ``is_staff`` user there.
    """

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "central_enter"

    def available(self) -> bool:
        """Whether the endpoint exists in this project and on this schema."""
        return on_public_schema()

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """404 where the endpoint does not exist; 403 for anyone but staff."""
        if not self.available():
            raise Http404
        super().initial(request, *args, **kwargs)
        if not support.is_staff(request.user):
            raise PermissionDenied(_("Platform staff only."))


class StaffAPIView(PlatformStaffAPIView):
    """Staff entry: also off (404) without ``CENTRAL_SUPPORT_EMAIL``."""

    def available(self) -> bool:
        """Staff entry exists only with a support e-mail configured."""
        return support.enabled() and super().available()


class StaffWorkspacesView(StaffAPIView):
    """Every active workspace, and whether its support account is open."""

    @openapi.STAFF_WORKSPACES
    def get(self, request: Request) -> Response:
        """Return the workspaces, by name."""
        return Response({"workspaces": support.workspaces()})


class StaffEnterView(StaffAPIView):
    """Ask for a support pass; the request goes to the workspace's trail."""

    serializer_class = WorkspaceSerializer

    @openapi.STAFF_ENTER
    def post(self, request: Request) -> Response:
        """Mint the pass and say where to take it."""
        public_id = self.validated(WorkspaceSerializer)["workspace"]
        workspace = (
            get_tenant_model()
            .objects.filter(public_id=public_id, is_active=True)
            .exclude(schema_name=get_public_schema_name())
            .first()
        )
        if workspace is None:
            raise NotFound(_("Workspace not found."))
        base = workspace_url(request, workspace)
        bind_hash = pass_binding.bind(request, base, f"staff:{request.user.pk}")
        response = Response(
            {
                "entry_pass": support.issue(request, workspace, bind_hash),
                "enter_url": f"{base}{app_settings.CENTRAL_ENTER_PATH}",
                "expires_in": app_settings.CENTRAL_PASS_TTL_SECONDS,
            }
        )
        pass_binding.attach(request, response)
        return response
