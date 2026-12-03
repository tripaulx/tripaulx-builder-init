"""App configuration for :mod:`tripaulx.vault`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class VaultConfig(AppConfig):
    """Wrapped keys of the workspaces; the table lives in the public schema."""

    name = "tripaulx.vault"
    label = "tpsdk_vault"
    verbose_name = _("Vault")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Give every new workspace its key; register the deploy check."""
        from django.core import checks

        from tripaulx.tenants.signals import workspace_created

        from .checks import index_pepper_configured
        from .services import keyring

        checks.register(index_pepper_configured, checks.Tags.security, deploy=True)
        workspace_created.connect(
            keyring.on_workspace_created, dispatch_uid="tpsdk_vault"
        )
