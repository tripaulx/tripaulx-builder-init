"""Permissions of the backlog: who reports and who handles.

Handling (status, reply, delete, settings) belongs to workspace owners and
admins (:class:`~tripaulx.accounts.api.permissions.IsWorkspaceAdmin`).
Reporting belongs to them and to whoever is in the ``reporters`` list.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _
from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from ..services import items


class CanReport(BasePermission):
    """Allow admins and the users chosen as reporters."""

    message = _("You are not allowed to send requests in this workspace.")

    def has_permission(self, request: Request, view: Any) -> bool:
        """Check the settings of the workspace."""
        return items.can_report(request.user)
