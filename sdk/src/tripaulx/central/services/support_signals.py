"""Create the support account of new workspaces, when the project asks for it."""

from __future__ import annotations

from typing import Any

from ..conf import app_settings
from . import support


def on_workspace_created(sender: Any, workspace: Any, **kwargs: Any) -> None:
    """Receiver of ``tripaulx.tenants.signals.workspace_created``."""
    if support.enabled() and app_settings.CENTRAL_SUPPORT_AUTOCREATE:
        support.ensure_account(workspace.schema_name)
