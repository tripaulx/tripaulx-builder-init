"""App configuration for :mod:`tripaulx.notifications`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class NotificationsConfig(AppConfig):
    """Per-workspace notifications of each person, on every channel."""

    name = "tripaulx.notifications"
    # Not "notifications": projects may have an app with that label already.
    label = "tpsdk_notifications"
    verbose_name = _("Notifications")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Connect the session receiver, the mail sample and the check."""
        from django.core import checks

        from . import receivers  # noqa: F401
        from .checks import push_settings
        from .services import mail_samples

        mail_samples.register()
        checks.register(push_settings)
