"""App configuration for :mod:`tripaulx.accounts`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AccountsConfig(AppConfig):
    """Account security; installed in every schema next to the user model."""

    name = "tripaulx.accounts"
    label = "tpsdk_accounts"
    verbose_name = _("Accounts")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Register the OpenAPI extension and the system checks."""
        from django.core import checks

        from .api import schema  # noqa: F401
        from .checks import attestation_settings, invitation_settings, shared_cache

        checks.register(shared_cache, checks.Tags.caches, deploy=True)
        checks.register(invitation_settings)
        checks.register(attestation_settings)
