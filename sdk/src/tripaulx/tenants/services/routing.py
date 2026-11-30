"""How a request finds its workspace: by subdomain, by path, or both.

``WORKSPACE_ROUTING`` picks the mode for the whole project:

- ``subdomain``: ``<slug>.<BASE_DOMAIN>`` (the default);
- ``path``: ``<APP_HOST>/<prefix>/<public id>/...`` on one hostname;
- ``both``: a workspace with a domain answers there, and every workspace
  answers by path on the public hostnames.

The id in a path is ``Workspace.public_id``. It is opaque (it does not show
the slug) and it is not a credential: reaching a workspace still takes a
token issued by that workspace. An unknown, malformed or inactive id gets the
same 404, so the address cannot be used to probe which workspaces exist.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.core.exceptions import ImproperlyConfigured
from django_tenants.utils import get_public_schema_name, get_tenant_model

from ..conf import app_settings

SUBDOMAIN, PATH, BOTH = "subdomain", "path", "both"
MODES = (SUBDOMAIN, PATH, BOTH)


@dataclass(frozen=True)
class PathMatch:
    """A path under the workspace prefix, split in two.

    ``workspace_id`` is ``None`` when the id segment is not a canonical UUID.
    ``rest`` is the path inside the workspace and always starts with ``/``.
    """

    workspace_id: UUID | None
    rest: str


def mode() -> str:
    """Return the routing mode, refusing anything but the three known ones."""
    value = app_settings.WORKSPACE_ROUTING
    if value not in MODES:
        raise ImproperlyConfigured(
            f"TRIPAULX['WORKSPACE_ROUTING'] must be one of {MODES}, not {value!r}."
        )
    return str(value)


def uses_subdomain() -> bool:
    """Whether workspaces answer on their own hostname."""
    return mode() in (SUBDOMAIN, BOTH)


def uses_path() -> bool:
    """Whether workspaces answer under the path prefix."""
    return mode() in (PATH, BOTH)


def path_prefix() -> str:
    """Return the prefix segment, without slashes."""
    prefix = str(app_settings.WORKSPACE_PATH_PREFIX).strip("/")
    if not prefix or "/" in prefix:
        raise ImproperlyConfigured(
            "TRIPAULX['WORKSPACE_PATH_PREFIX'] must be one non-empty path segment."
        )
    return prefix


def workspace_path(public_id: UUID | str) -> str:
    """Return the root path of a workspace, e.g. ``/w/<id>/``."""
    return f"/{path_prefix()}/{public_id}/"


def _canonical_uuid(segment: str) -> UUID | None:
    """Parse ``segment`` only in its canonical form (one URL per workspace)."""
    try:
        parsed = UUID(segment)
    except ValueError:
        return None
    return parsed if str(parsed) == segment else None


def match_path(path: str) -> PathMatch | None:
    """Split ``path`` when it is under the prefix; otherwise return ``None``."""
    lead = f"/{path_prefix()}/"
    if not path.startswith(lead):
        return None
    segment, _slash, rest = path[len(lead) :].partition("/")
    return PathMatch(workspace_id=_canonical_uuid(segment), rest=f"/{rest}")


def find_workspace(workspace_id: UUID) -> Any:
    """Return the active workspace with that public id, or ``None``.

    Runs on the public schema, where the workspace table lives. The row of the
    public schema itself is never a destination.
    """
    return (
        get_tenant_model()
        .objects.filter(public_id=workspace_id, is_active=True)
        .exclude(schema_name=get_public_schema_name())
        .first()
    )
