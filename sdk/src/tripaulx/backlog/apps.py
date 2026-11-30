"""App configuration for :mod:`tripaulx.backlog`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class BacklogConfig(AppConfig):
    """Per-workspace backlog of requests sent from the screens of the app."""

    name = "tripaulx.backlog"
    label = "tpsdk_backlog"
    verbose_name = _("Backlog")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Register the sample contexts of the backlog e-mails (previews)."""
        from .services import mail_samples

        mail_samples.register()
