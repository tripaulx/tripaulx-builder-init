"""How an invitation reaches the person (``INVITATION_MODE``).

- ``link``: the e-mail carries a single-use link; opening it and choosing a
  password creates the account. Whoever reads the mailbox gets in.
- ``informative``: the e-mail only tells who invited, to which workspace,
  with which role and until when, and names the central login page. No token
  or code travels in it: the person proves the e-mail there with a code of
  its own, sees the invitation in the workspace list and creates the password
  (see :mod:`tripaulx.central.services.invitation_accept`).

In informative mode the first access also asks the fields of
``INVITATION_FIELDS``, user-model fields validated by the model itself, as
registration does (:func:`..profiles.clean_values`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from tripaulx.tenants.services.domains import app_host, default_scheme

from ...conf import app_settings
from .. import profiles

LINK = "link"
INFORMATIVE = "informative"
MODES = (LINK, INFORMATIVE)


def mode() -> str:
    """Return the configured mode (``link`` when unset)."""
    return str(app_settings.INVITATION_MODE or LINK)


def informative() -> bool:
    """Whether invitations are informative (no link creates an account)."""
    return mode() == INFORMATIVE


def entry_url(origin: str) -> str:
    """Return the central login page for an invitation made from ``origin``.

    ``origin`` is the address the invitation was made from (a workspace);
    the page lives on the public host, reached with the same scheme and port.
    """
    parts = urlsplit(origin or "")
    port = f":{parts.port}" if parts.port else ""
    public = f"{parts.scheme or default_scheme()}://{app_host()}{port}"
    return str(app_settings.INVITATION_ENTRY_URL).format(origin=public)


def field_names() -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return ``(required, optional)`` fields asked on first access."""
    spec = dict(app_settings.INVITATION_FIELDS or {})
    required = tuple(dict.fromkeys(spec.get("required", ())))
    optional = dict.fromkeys(spec.get("fields", ()))
    return required, tuple(name for name in optional if name not in required)


def clean_fields(data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the first-access fields found in ``data``; ignore the rest.

    Raises:
        SignupError: a required field is missing or a value is invalid.
    """
    return profiles.clean_values(*field_names(), data)


def settings_problems() -> list[str]:
    """Describe what is wrong with the invitation settings (empty: fine)."""
    found = []
    if mode() not in MODES:
        found.append(f"INVITATION_MODE must be one of {MODES}, not {mode()!r}.")
    required, optional = field_names()
    for name in (*required, *optional):
        try:
            profiles.model_field(name)
        except ImproperlyConfigured as exc:
            found.append(f"INVITATION_FIELDS: {exc}")
    return found
