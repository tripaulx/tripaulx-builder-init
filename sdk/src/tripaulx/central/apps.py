"""App configuration for :mod:`tripaulx.central`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CentralConfig(AppConfig):
    """Central login; its tables live in the public schema only."""

    name = "tripaulx.central"
    label = "tpsdk_central"
    verbose_name = _("Central login")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Record a proof whenever an account proves its e-mail."""
        from tripaulx.accounts.signals import email_proven

        from .services import proofs

        email_proven.connect(proofs.on_email_proven, dispatch_uid="tpsdk_central_proof")

        from tripaulx.tenants.signals import workspace_created

        from .services import support_signals

        workspace_created.connect(
            support_signals.on_workspace_created, dispatch_uid="tpsdk_central_support"
        )
