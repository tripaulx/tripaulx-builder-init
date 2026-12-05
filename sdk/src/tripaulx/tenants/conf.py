"""Defaults for the tenants app, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

app_settings = AppSettings(
    {
        # Apex domain; each workspace is served at ``<slug>.<BASE_DOMAIN>``.
        "BASE_DOMAIN": "localhost",
        # Extra hostnames served by the public schema (besides apex and www).
        "PUBLIC_DOMAINS": (),
        # Workspace created by ``bootstrap_workspace`` when no --schema is given.
        # Empty means "only the public schema".
        "BOOTSTRAP_WORKSPACE": "",
        "BOOTSTRAP_WORKSPACE_NAME": "",
        # Fixed hostnames of that workspace (the first is primary), used by
        # ``bootstrap_workspace`` instead of ``<slug>.<BASE_DOMAIN>``: a
        # single workspace on the apex (``example.com``) or on its own domain.
        # Pair it with WORKSPACE_ROUTING "both", so links use the primary one.
        "BOOTSTRAP_DOMAINS": (),
        # Project-specific labels that can never become workspace slugs.
        "EXTRA_RESERVED_SLUGS": (),
        # How a request finds its workspace (see ``services.routing``):
        # "subdomain" (``<slug>.<BASE_DOMAIN>``), "path"
        # (``<APP_HOST>/<prefix>/<id>/``) or "both".
        "WORKSPACE_ROUTING": "subdomain",
        # First path segment of path-routed workspaces.
        "WORKSPACE_PATH_PREFIX": "w",
        # Hostname that serves path-routed workspaces. Empty means BASE_DOMAIN.
        "APP_HOST": "",
        # --- Retention of the audit trail (``purge_personal_data``) ---
        # Days the encrypted IP address of an event is kept; 0 keeps it.
        "AUDIT_IP_RETENTION_DAYS": 180,
        # Days the encrypted actor e-mail and detail of an event are kept; 0
        # keeps them. The actor's index stays: one person's trail can still
        # be found by their exact address, but no longer read.
        "AUDIT_ACTOR_RETENTION_DAYS": 0,
    }
)
