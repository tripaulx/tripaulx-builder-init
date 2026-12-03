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
        """Record e-mail proofs, index invitations, register the cookie check."""
        from django.core import checks

        from tripaulx.accounts.signals import email_proven

        from .checks import cookie_names_distinct

        checks.register(cookie_names_distinct)

        from .services import invitation_index, proofs

        email_proven.connect(proofs.on_email_proven, dispatch_uid="tpsdk_central_proof")
        from tripaulx.accounts.signals import invitation_closed, invitation_issued

        invitation_issued.connect(
            invitation_index.on_issued, dispatch_uid="tpsdk_central_invitation"
        )
        invitation_closed.connect(
            invitation_index.on_closed, dispatch_uid="tpsdk_central_invitation"
        )

        from tripaulx.tenants.signals import workspace_created

        from .services import support_signals

        workspace_created.connect(
            support_signals.on_workspace_created, dispatch_uid="tpsdk_central_support"
        )
