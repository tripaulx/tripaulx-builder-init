"""App configuration for :mod:`tripaulx.site`."""

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SiteConfig(AppConfig):
    """The public website; installed in every schema (redirects per workspace)."""

    name = "tripaulx.site"
    label = "tpsdk_site"
    verbose_name = _("Website")
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        """Register the system checks."""
        from django.core import checks

        from .checks import preview_settings, sources_not_served, vite_manifest

        checks.register(vite_manifest, checks.Tags.staticfiles)
        checks.register(sources_not_served, checks.Tags.staticfiles)
        checks.register(preview_settings)
