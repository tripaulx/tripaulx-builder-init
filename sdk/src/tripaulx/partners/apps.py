"""App configuration for :mod:`tripaulx.partners`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PartnersConfig(AppConfig):
    """Partners and their seats; the tables live in the public schema only."""

    name = "tripaulx.partners"
    label = "tpsdk_partners"
    verbose_name = _("Partners")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Keep the seats in step with the member's own account."""
        from tripaulx.accounts.signals import member_deactivated, password_changed

        from .services import sync

        password_changed.connect(sync.on_password_changed, dispatch_uid="tpsdk_seat_pw")
        member_deactivated.connect(
            sync.on_member_deactivated, dispatch_uid="tpsdk_seat_off"
        )
