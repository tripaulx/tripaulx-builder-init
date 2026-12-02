"""Workspaces of an e-mail: proven links only, checked again on every read.

A candidate comes from an :class:`~..models.EmailProof` row. Each one is
checked again before it is listed:

- the workspace exists, is active and its schema is in the database;
- the account exists there, is active and its **current** e-mail is the
  proven one.

So deactivating a member, changing an e-mail or removing a workspace takes it
off the list with nothing to synchronize. ``schema_context`` on a missing
schema does not fail (it falls back to the public tables), which is why the
schema is checked before any read inside it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.contrib.auth import get_user_model
from django_tenants.utils import (
    get_public_schema_name,
    get_tenant_model,
    schema_context,
    schema_exists,
)

from ..conf import app_settings
from ..models import EmailProof
from .emails import normalize_email


@dataclass(frozen=True)
class Link:
    """A workspace and the active accounts of the e-mail inside it."""

    workspace: Any
    users: tuple[Any, ...]

    @property
    def schema(self) -> str:
        """Schema name of the workspace."""
        return str(self.workspace.schema_name)


def candidate_ids(email: str) -> dict[str, set[str]]:
    """Return ``{schema: {user id}}`` of the proofs stored for ``email``."""
    target = normalize_email(email)
    found: dict[str, set[str]] = {}
    if not target:
        return found
    rows = EmailProof.objects.filter(email=target).values_list(
        "workspace_schema", "user_id"
    )
    for schema, user_id in rows[: app_settings.CENTRAL_MAX_WORKSPACES]:
        found.setdefault(schema, set()).add(user_id)
    return found


def accounts(schema: str, user_ids: set[str], email: str) -> tuple[Any, ...]:
    """Return the active accounts of ``schema`` whose e-mail still is ``email``."""
    if not schema_exists(schema):
        return ()
    with schema_context(schema):
        users = list(get_user_model().objects.filter(pk__in=user_ids, is_active=True))
    return tuple(user for user in users if normalize_email(user.email) == email)


def proven_workspaces(email: str) -> list[Link]:
    """Return the workspaces where ``email`` is proven, ordered by name."""
    target = normalize_email(email)
    candidates = candidate_ids(target)
    if not candidates:
        return []
    workspaces = (
        get_tenant_model()
        .objects.filter(schema_name__in=candidates, is_active=True)
        .exclude(schema_name=get_public_schema_name())
        .order_by("name")
    )
    links = []
    for workspace in workspaces:
        schema = workspace.schema_name
        users = accounts(schema, candidates[schema], target)
        if users:
            links.append(Link(workspace=workspace, users=users))
    return links


def role_of(link: Link) -> str:
    """Return the role of the e-mail in the workspace of ``link``.

    With more than one account of the e-mail there (rare), the strongest role
    wins: owner, then admin, then member.
    """
    ranks = {"owner": 0, "admin": 1}
    roles = [str(getattr(user, "role", "") or "member") for user in link.users]
    return min(roles, key=lambda role: ranks.get(role, 2)) if roles else "member"


def has_workspace(email: str) -> bool:
    """Whether ``email`` is listed in at least one workspace."""
    return bool(proven_workspaces(email))


def find(email: str, public_id: Any) -> Link | None:
    """Return the link of ``email`` to the workspace with that public id."""
    for link in proven_workspaces(email):
        if str(link.workspace.public_id) == str(public_id):
            return link
    return None
