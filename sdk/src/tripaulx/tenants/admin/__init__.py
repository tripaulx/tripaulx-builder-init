"""Admin registrations of the tenants app (public schema only)."""

from .workspace import DomainAdmin, DomainInline, WorkspaceAdmin
from .workspace_event import WorkspaceEventAdmin

__all__ = ["DomainAdmin", "DomainInline", "WorkspaceAdmin", "WorkspaceEventAdmin"]
