"""Links of a notification: checked on the way in, absolute on the way out."""

from __future__ import annotations

from urllib.parse import urlsplit

from django.db import connection

from tripaulx.tenants.services import domains, routing

from ..conf import app_settings


def clean(url: str) -> str:
    """Return ``url`` when it is a path of the app or an https address.

    Raises ``ValueError`` otherwise: clients open it, so ``javascript:`` and
    ``//other.example`` never get stored.
    """
    text = str(url or "").strip()
    if not text:
        return ""
    if any(ord(char) < 32 for char in text) or "\\" in text:
        raise ValueError("Invalid characters in the notification link.")
    if text.startswith("/") and not text.startswith("//"):
        return text
    parts = urlsplit(text)
    if parts.scheme == "https" and parts.netloc:
        return text
    raise ValueError("A notification link is a path (/orders/1) or an https URL.")


def base_url() -> str:
    """Return the address of the current workspace, without trailing slash."""
    if configured := str(app_settings.NOTIFICATIONS_BASE_URL or ""):
        return configured.rstrip("/")
    workspace = connection.tenant
    if routing.mode() == routing.SUBDOMAIN:
        # A workspace on its own domain is linked by it.
        primary = workspace.get_primary_domain()
        if primary is not None:
            return domains.request_origin(None, primary.domain)
    return domains.workspace_url(None, workspace)


def absolute(url: str) -> str:
    """Return ``url`` as an absolute address (the home of the app if empty)."""
    if url.startswith("https://"):
        return url
    return f"{base_url()}{url or '/'}"
