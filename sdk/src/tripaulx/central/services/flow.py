"""The central login, step by step: e-mail, code, password and entry.

Each function is one request. They keep the order of the checks in one place
so the views stay thin:

1. :func:`start` e-mails a code (same answer for any address), or opens
   the session at once for a trusted browser of that address;
2. :func:`prove` checks the code and opens the central session;
3. :func:`workspaces` lists where that e-mail is proven, then the
   workspaces with an informative invitation for it, which
   :func:`.invitation_accept.accept` turns into an account (unlocked);
4. :func:`unlock_workspace` checks the password of one workspace, or
   :func:`passkey_options` and :func:`unlock_with_passkey` check a passkey of
   the account in it (both count toward the same lockout);
5. :func:`enter` mints the pass the workspace will redeem.
"""

from __future__ import annotations

from typing import Any

from django.http import HttpRequest
from django.utils.translation import gettext as _

from tripaulx.accounts.services.sessions import is_native
from tripaulx.tenants.services.domains import workspace_url

from ..conf import app_settings
from ..models import CentralSession
from . import (
    challenge,
    devices,
    directory,
    invitation_directory,
    limits,
    mailer,
    pass_binding,
    passes,
    passkey_unlock,
    sessions,
    unlock,
)
from .emails import email_index, normalize_email
from .errors import CentralLocked, CentralUnauthorized, PasswordRequired

Opened = tuple[CentralSession, str]


def start(
    request: HttpRequest, email: str, device_token: str = ""
) -> challenge.Started | Opened:
    """Open the code challenge for ``email``, or the session of a trusted browser."""
    if not limits.start_allowed(request):
        raise CentralLocked(
            _("Too many codes requested. Try again later."),
            code="too_many_codes",
            retry_after=limits.window_left(),
        )
    target = normalize_email(email)
    if devices.recognize(target, device_token, request):
        return sessions.open_session(request, email_index(target))
    return challenge.start(target, deliver=lambda code: mailer.deliver(target, code))


def prove(request: HttpRequest, ticket: str, code: str) -> Opened:
    """Check the code and open the central session of the proven e-mail.

    The session keeps the global blind index of the address, never the address.
    """
    index = challenge.verify(ticket, code)
    return sessions.open_session(request, index, CentralSession.OpenedBy.CODE)


def workspaces(request: HttpRequest, session: CentralSession) -> list[dict[str, Any]]:
    """Describe the workspaces of the session's e-mail, then its invitations.

    An invitation (informative mode) is listed only where the e-mail has no
    account yet; its entry carries ``invitation`` (see
    :mod:`.invitation_directory`).
    """
    links = directory.proven_workspaces(session.email_index)
    invited = invitation_directory.invited_workspaces(
        session.email_index, skip={link.schema for link in links}
    )
    return [
        {
            "id": str(link.workspace.public_id),
            "name": link.workspace.name,
            "url": workspace_url(request, link.workspace),
            "unlocked": unlock.unlocked_user(session, link) is not None,
            "passkey": passkey_unlock.available(request, link),
            "role": directory.role_of(link),
        }
        for link in links
    ] + [invitation_directory.entry(request, item) for item in invited]


def ensure_not_locked(session: CentralSession) -> None:
    """Refuse while the e-mail used up its failed unlocks (or acceptances)."""
    if limits.password_locked(session.email_index):
        raise CentralLocked(
            _("Too many attempts. Wait a few minutes and try again."),
            retry_after=limits.password_retry_after(session.email_index),
        )


def unlock_workspace(session: CentralSession, workspace_id: Any, password: str) -> None:
    """Check ``password`` in one workspace; a miss counts toward the lockout.

    A workspace that is not on the list fails exactly like a wrong password.
    """
    ensure_not_locked(session)
    link = directory.find(session.email_index, workspace_id)
    if link is None or not unlock.verify_password(session, link, password):
        limits.register_password_failure(session.email_index)
        raise CentralUnauthorized(_("Incorrect password."), code="invalid_password")
    limits.clear_password_failures(session.email_index)


def passkey_options(
    request: HttpRequest, session: CentralSession, workspace_id: Any
) -> dict[str, Any]:
    """Start the passkey ceremony of one workspace (see :mod:`.passkey_unlock`)."""
    ensure_not_locked(session)
    link = directory.find(session.email_index, workspace_id)
    return passkey_unlock.options(request, session, link)


def unlock_with_passkey(
    request: HttpRequest, session: CentralSession, workspace_id: Any, credential: str
) -> None:
    """Check a passkey assertion in one workspace; a miss counts like a password.

    A workspace that is not on the list fails exactly like a bad assertion.
    """
    ensure_not_locked(session)
    link = directory.find(session.email_index, workspace_id)
    if link is None or not passkey_unlock.verify(request, session, link, credential):
        limits.register_password_failure(session.email_index)
        raise CentralUnauthorized(
            _("The passkey could not be verified."), code="passkey_failed"
        )
    limits.clear_password_failures(session.email_index)


def enter(
    request: HttpRequest, session: CentralSession, workspace_id: Any
) -> dict[str, Any]:
    """Mint the entry pass of an unlocked workspace and say where to take it."""
    link = directory.find(session.email_index, workspace_id)
    user = unlock.unlocked_user(session, link) if link is not None else None
    if link is None or user is None:
        raise PasswordRequired(
            _("Type the password of this workspace."), password_required=True
        )
    method, credential_id = unlock.method_of(session, link)
    base = workspace_url(request, link.workspace)
    entry_pass = passes.issue(
        request,
        schema=link.schema,
        user=user,
        method=method,
        credential_id=credential_id,
        bind_hash=pass_binding.bind(request, base, f"central:{session.pk}"),
    )
    path = app_settings.CENTRAL_ENTER_PATH
    if is_native(request):
        path = app_settings.CENTRAL_NATIVE_ENTER_PATH
    return {
        "entry_pass": entry_pass,
        "enter_url": f"{base}{path}",
        "expires_in": app_settings.CENTRAL_PASS_TTL_SECONDS,
    }
