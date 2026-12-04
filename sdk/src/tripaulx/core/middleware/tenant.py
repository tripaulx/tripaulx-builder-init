"""Tenant resolution with probes, app files and static files short-circuited.

The workspace comes from the hostname, from the path, or from either,
depending on ``WORKSPACE_ROUTING`` (see :mod:`tripaulx.tenants.services.routing`).
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import connection
from django.http import Http404, HttpRequest, HttpResponse
from django.urls import get_script_prefix, set_script_prefix, set_urlconf
from django_tenants.middleware.main import TenantMainMiddleware
from django_tenants.utils import get_public_schema_name, get_tenant_model

from ..views.health import healthz, readyz
from ..views.well_known import WELL_KNOWN

PROBES = {
    "/healthz": healthz,
    "/healthz/": healthz,
    "/readyz": readyz,
    "/readyz/": readyz,
    **WELL_KNOWN,
}

#: Request attribute holding the script prefix to restore after the response.
RESTORE_PREFIX = "_tpsdk_script_prefix"


class TenantMiddleware(TenantMainMiddleware):
    """``TenantMainMiddleware`` that also routes by path and skips needless lookups.

    - Health probes are answered directly: the probe host is the container's
      internal address, which matches no ``Domain`` and would return 404.
    - The associated-domain files of the native apps are answered directly
      too, on every host (see :mod:`tripaulx.core.views.well_known`).
    - Static files do not depend on a tenant, so they skip the database lookup
      and run on the public schema.
    - A path under the workspace prefix selects the workspace by its public
      id, but only on a hostname of the public schema: on a workspace's own
      hostname the prefix means nothing, so one workspace's address can never
      be used to reach another.
    """

    def process_request(self, request: HttpRequest) -> HttpResponse | None:
        """Answer probes, bypass static files, otherwise resolve the tenant."""
        probe = PROBES.get(request.path)
        if probe is not None:
            connection.set_schema_to_public()
            return probe(request)
        if settings.STATIC_URL and request.path.startswith(settings.STATIC_URL):
            connection.set_schema_to_public()
            return None
        from tripaulx.tenants.services import routing

        match = routing.match_path(request.path_info) if routing.uses_path() else None
        if routing.uses_subdomain():
            response = super().process_request(request)
            if response is not None or match is None or not _on_public(request):
                return response
        elif match is None:
            return self._serve_public(request)
        return self._enter_by_path(request, match)

    def process_response(
        self, request: HttpRequest, response: HttpResponse
    ) -> HttpResponse:
        """Put back the script prefix a path-routed request replaced."""
        previous = getattr(request, RESTORE_PREFIX, None)
        if previous is not None:
            set_script_prefix(previous)
        return response

    def _serve_public(self, request: HttpRequest) -> None:
        """Path-only mode, outside the prefix: the public schema, any host."""
        connection.set_schema_to_public()
        public = get_tenant_model().objects.filter(schema_name=get_public_schema_name())
        request.tenant = public.first() or connection.tenant  # type: ignore[attr-defined]
        self.setup_url_routing(request, force_public=True)

    def _enter_by_path(self, request: HttpRequest, match: Any) -> None:
        """Select the workspace of a prefixed path and mount the URLs under it.

        The prefix becomes the script prefix: views resolve against the
        ordinary tenant URLconf and ``reverse()`` gives prefixed URLs.
        """
        from tripaulx.tenants.services import routing

        connection.set_schema_to_public()
        workspace = (
            routing.find_workspace(match.workspace_id)
            if match.workspace_id is not None
            else None
        )
        if workspace is None:
            raise Http404("No workspace at this address.")
        workspace.domain_url = self.hostname_from_request(request)
        request.tenant = workspace  # type: ignore[attr-defined]
        connection.set_tenant(workspace)
        request.urlconf = settings.ROOT_URLCONF  # type: ignore[attr-defined]
        set_urlconf(settings.ROOT_URLCONF)
        setattr(request, RESTORE_PREFIX, get_script_prefix())
        set_script_prefix(routing.workspace_path(match.workspace_id))
        request.path_info = match.rest


def _on_public(request: HttpRequest) -> bool:
    """Whether the hostname resolved to the public schema."""
    tenant = getattr(request, "tenant", None)
    return getattr(tenant, "schema_name", None) == get_public_schema_name()
