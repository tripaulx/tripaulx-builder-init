"""Platform staff entering a workspace, for support, in the open.

The platform does not hold a master key. To help a customer, a member of the
platform staff enters **the support account of that workspace**: an ordinary
member of it, with the e-mail in ``CENTRAL_SUPPORT_EMAIL`` and no password.

- Only staff can ask: an active ``is_staff`` user of the public schema.
- The way in is a single-use pass of kind ``staff``; asking for it and using
  it are both written to the audit trail of the workspace, with who asked.
- The session cannot renew itself: it is one access token, which carries the
  staff member's e-mail in the ``staff_actor`` claim.
- The workspace is in control: deactivating the support account closes the
  door, and the account is listed among its members like any other.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.db import connection
from django.http import HttpRequest
from django.utils.translation import gettext as _
from django_tenants.utils import (
    get_public_schema_name,
    get_tenant_model,
    schema_context,
    schema_exists,
)

from tripaulx.accounts.models import Role
from tripaulx.tenants.services import audit
from tripaulx.vault.pii.network import client_ip

from ..conf import app_settings
from ..models import EntryPass
from .emails import email_index, normalize_email
from .errors import CentralError

CLAIM_ACTOR = "staff_actor"


def support_email() -> str:
    """Return the normalized e-mail of the support accounts (``""`` when off)."""
    return normalize_email(app_settings.CENTRAL_SUPPORT_EMAIL)


def enabled() -> bool:
    """Whether staff entry exists in this project."""
    return bool(support_email())


def is_staff(user: Any) -> bool:
    """Whether ``user`` is active platform staff (a user of the public schema)."""
    on_public = connection.schema_name == get_public_schema_name()
    return bool(on_public and user and user.is_active and user.is_staff)


def still_staff(email: str) -> bool:
    """Whether the person who asked for a pass is still active staff."""
    with schema_context(get_public_schema_name()):
        return (
            get_user_model()
            .objects.by_email(email)
            .filter(is_active=True, is_staff=True)
            .exists()
        )


def account(schema: str) -> Any:
    """Return the active support account of ``schema``, or ``None``."""
    if not enabled() or not schema_exists(schema):
        return None
    with schema_context(schema):
        users = get_user_model().objects
        return users.by_email(support_email()).filter(is_active=True).first()


def ensure_account(schema: str) -> tuple[Any, bool]:
    """Create the support account of ``schema`` if missing; never reactivate it.

    An account the workspace deactivated stays off: that is its decision.
    """
    with schema_context(schema):
        users = get_user_model().objects
        existing = users.by_email(support_email()).first()
        if existing is not None:
            return existing, False
        created = users.create_user(
            email=support_email(),
            role=Role.ADMIN,
            email_verified=True,
            first_name="Support",
        )
        return created, True


def workspaces() -> list[dict[str, Any]]:
    """Describe every active workspace and whether staff can enter it."""
    found = (
        get_tenant_model()
        .objects.filter(is_active=True)
        .exclude(schema_name=get_public_schema_name())
        .order_by("name")
    )
    return [
        {
            "id": str(workspace.public_id),
            "name": workspace.name,
            "can_enter": account(workspace.schema_name) is not None,
        }
        for workspace in found
    ]


def issue(request: HttpRequest, workspace: Any, bind_hash: str = "") -> str:
    """Mint a staff pass for ``workspace``; the request is written to its trail.

    ``bind_hash`` ties the pass to one browser (see :mod:`.pass_binding`).
    """
    target = account(workspace.schema_name)
    if target is None:
        raise CentralError(
            _("This workspace has no active support account."),
            code="no_support_account",
        )
    actor = normalize_email(request.user.email)
    audit.record(
        "staff.entry_requested",
        schema=workspace.schema_name,
        actor_email=actor,
        request=request,
    )
    return EntryPass.mint(
        ttl=app_settings.CENTRAL_PASS_TTL_SECONDS,
        target_schema=workspace.schema_name,
        user_id=str(target.pk),
        email_index=email_index(support_email()),
        kind=EntryPass.Kind.STAFF,
        actor_email=actor,
        bind_hash=bind_hash,
        issued_ip=client_ip(request),
    )
