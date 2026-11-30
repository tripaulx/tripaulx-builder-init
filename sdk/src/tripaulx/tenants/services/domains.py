"""Hostnames and URLs of workspaces, in whichever routing mode is active.

Code that needs "the address of this workspace" asks :func:`workspace_url`
instead of building a hostname, so it keeps working when a project routes
workspaces by path (see :mod:`.routing`).
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest
from django.http.request import split_domain_port

from ..conf import app_settings
from . import routing

#: Placeholder of the subdomain label in :func:`workspace_origin_template`.
SUBDOMAIN = "{subdomain}"


def workspace_domain(slug: str, base_domain: str | None = None) -> str:
    """Return the subdomain of a workspace, e.g. ``acme-co.example.com``."""
    base = base_domain or app_settings.BASE_DOMAIN
    return f"{slug.replace('_', '-')}.{base}"


def public_domains(base_domain: str | None = None) -> list[str]:
    """Return the hostnames served by the public schema, without duplicates."""
    base = base_domain or app_settings.BASE_DOMAIN
    app = (app_settings.APP_HOST,) if app_settings.APP_HOST else ()
    hosts = (base, f"www.{base}", *app, *app_settings.PUBLIC_DOMAINS)
    return list(dict.fromkeys(hosts))


def app_host() -> str:
    """Return the hostname that serves path-routed workspaces."""
    return str(app_settings.APP_HOST or app_settings.BASE_DOMAIN)


def request_origin(request: HttpRequest, host: str) -> str:
    """Return ``scheme://host[:port]`` using the request's scheme and port."""
    _host, port = split_domain_port(request.get_host())
    authority = f"{host}:{port}" if port else host
    return f"{request.scheme}://{authority}"


def workspace_origin(request: HttpRequest, slug: str) -> str:
    """Return the origin of workspace ``slug`` (e.g. ``https://acme.example.com``)."""
    return request_origin(request, workspace_domain(slug))


def workspace_origin_template(request: HttpRequest) -> str:
    """Return the workspace origin with ``{subdomain}`` in place of the label.

    The subdomain is the slug with ``_`` replaced by ``-``.
    """
    return request_origin(request, workspace_domain("x").replace("x", SUBDOMAIN, 1))


#: Placeholder of the workspace id in :func:`workspace_url_template`.
PUBLIC_ID = "{id}"


def _path_url(request: HttpRequest, public_id: Any) -> str:
    """Return the path-routed URL of a workspace, without a trailing slash."""
    path = routing.workspace_path(public_id).rstrip("/")
    return f"{request_origin(request, app_host())}{path}"


def workspace_url(request: HttpRequest, workspace: Any) -> str:
    """Return the base URL of ``workspace`` in the active routing mode.

    No trailing slash; append ``/api/...`` to reach its endpoints. In ``both``
    mode a workspace with a domain is addressed by that domain, the others by
    path.
    """
    mode = routing.mode()
    if mode == routing.SUBDOMAIN:
        return workspace_origin(request, workspace.schema_name)
    if mode == routing.BOTH:
        primary = workspace.get_primary_domain()
        if primary is not None:
            return request_origin(request, primary.domain)
    return _path_url(request, workspace.public_id)


def workspace_url_template(request: HttpRequest) -> str:
    """Return the workspace base URL with a placeholder for its address.

    ``{subdomain}`` in subdomain mode; ``{id}`` (the public id) otherwise.
    """
    if routing.mode() == routing.SUBDOMAIN:
        return workspace_origin_template(request)
    return _path_url(request, PUBLIC_ID)
