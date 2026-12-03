"""Unlocked workspaces: switching does not ask for the password again.

A workspace is unlocked in a central session after the person typed the
password of their account in it, or used a passkey of that account (see
:mod:`.passkey_unlock`). The next entry mints the pass without asking again,
as long as all of this still holds:

- the session is alive and belongs to the same e-mail;
- the account is still active, with the same e-mail;
- unlocked by password: its password did not change (compared through a
  fingerprint of the hash, never the password) and the account may still sign
  in with a password (not passkey-only);
- unlocked by passkey: the account still holds that passkey.

The password is always checked INSIDE the schema of the workspace, against the
local account. Accounts in other workspaces that hold the very same password
record (same salt and hash, which only happens when the record was copied from
one account to the other) are unlocked together: whoever typed one knows it.
"""

from __future__ import annotations

from typing import Any

from django.utils.crypto import constant_time_compare, salted_hmac
from django_tenants.utils import schema_context

from tripaulx.accounts.services import passkeys

from ..models import CentralSession, EntryPass
from . import directory, passkey_unlock, sessions


def fingerprint(password_hash: str) -> str:
    """Return a digest that changes with the password and hides its hash."""
    return salted_hmac(
        "tripaulx.central.unlock", password_hash or "", algorithm="sha256"
    ).hexdigest()


def _usable(link: directory.Link) -> list[Any]:
    """Return the accounts of ``link`` that may sign in with a password."""
    with schema_context(link.schema):
        return [
            user
            for user in link.users
            if user.has_usable_password() and not passkeys.password_login_blocked(user)
        ]


def remember(session: CentralSession, schema: str, user: Any) -> None:
    """Unlock ``schema`` for the password ``user`` holds now."""
    record = {"uid": str(user.pk), "fp": fingerprint(user.password)}
    sessions.remember(session, schema, record)


def _spread(session: CentralSession, password_hash: str, skip: str) -> None:
    """Unlock the other workspaces whose account holds the same record."""
    for link in directory.proven_workspaces(session.email_index):
        if link.schema == skip:
            continue
        for user in _usable(link):
            if constant_time_compare(user.password, password_hash):
                remember(session, link.schema, user)
                break


def verify_password(
    session: CentralSession, link: directory.Link, password: str
) -> bool:
    """Check ``password`` against the accounts of ``link``; unlock on a match."""
    for user in _usable(link):
        with schema_context(link.schema):
            matched = user.check_password(password)
        if matched:
            remember(session, link.schema, user)
            _spread(session, user.password, skip=link.schema)
            return True
    return False


def _adopt(session: CentralSession, link: directory.Link) -> Any:
    """Unlock ``link`` when its account holds a record typed in this session.

    A workspace the person joined after typing the password (a seat granted a
    minute ago) holds the same record as one already unlocked here: whoever
    typed that password knows this one, so it is not asked again.
    """
    records = (session.unlocked or {}).values()
    known = {str(item["fp"]) for item in records if item.get("fp")}
    for user in _usable(link):
        if fingerprint(user.password) in known:
            remember(session, link.schema, user)
            return user
    return None


def _password_holds(link: directory.Link, record: dict[str, Any]) -> Any:
    """Return the account of a password record if its password is unchanged."""
    for user in _usable(link):
        if str(user.pk) == record.get("uid") and constant_time_compare(
            fingerprint(user.password), record.get("fp", "")
        ):
            return user
    return None


def unlocked_user(session: CentralSession, link: directory.Link) -> Any:
    """Return the account unlocked in ``link``, or ``None`` if it must be asked."""
    record = (session.unlocked or {}).get(link.schema)
    if not record:
        return _adopt(session, link)
    if record.get("via") == passkey_unlock.VIA:
        user = passkey_unlock.still_holds(link, record)
    else:
        user = _password_holds(link, record)
    if user is None:
        sessions.lock(session, link.schema)
    return user


def method_of(session: CentralSession, link: directory.Link) -> tuple[str, str]:
    """Return how ``link`` was unlocked: ``(method, credential id)``."""
    record = (session.unlocked or {}).get(link.schema) or {}
    if record.get("via") == passkey_unlock.VIA:
        return EntryPass.Method.PASSKEY.value, str(record.get("cred", ""))
    return EntryPass.Method.PASSWORD.value, ""
