"""Platform staff: list the workspaces and ask for a support pass.

Public schema only, for an active ``is_staff`` user authenticated there. The
pass is redeemed in the workspace like any other (``api/auth/enter/``).
"""

from __future__ import annotations

from django.http import Http404
from django.utils.translation import gettext as _
from django_tenants.utils import get_public_schema_name, get_tenant_model
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from tripaulx.accounts.api.schema import untyped
from tripaulx.accounts.api.views.base import AccountsAPIView
from tripaulx.accounts.services.errors import NotFound
from tripaulx.tenants.services.domains import workspace_url

from ...conf import app_settings
from ...services import support
from ..serializers import WorkspaceSerializer
from .base import on_public_schema


class StaffAPIView(AccountsAPIView):
    """Only on the public schema, only for active platform staff."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "central_enter"

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """404 where staff entry does not exist; 403 for anyone but staff."""
        if not support.enabled() or not on_public_schema():
            raise Http404
        super().initial(request, *args, **kwargs)
        if not support.is_staff(request.user):
            raise PermissionDenied(_("Platform staff only."))


class StaffWorkspacesView(StaffAPIView):
    """Every active workspace, and whether its support account is open."""

    @untyped
    def get(self, request: Request) -> Response:
        """Return the workspaces, by name."""
        return Response({"workspaces": support.workspaces()})


class StaffEnterView(StaffAPIView):
    """Ask for a support pass; the request goes to the workspace's trail."""

    serializer_class = WorkspaceSerializer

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
        return Response(
            {
                "entry_pass": support.issue(request, workspace),
                "enter_url": f"{base}{app_settings.CENTRAL_ENTER_PATH}",
                "expires_in": app_settings.CENTRAL_PASS_TTL_SECONDS,
            }
        )
