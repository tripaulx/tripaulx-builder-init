"""A redirect from a URL of the old site to its new address."""

from __future__ import annotations

from typing import Any

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel


class Redirect(BaseModel):
    """One old path (and optional query) and where it goes now.

    ``source`` is stored normalised (see
    :func:`tripaulx.site.redirects.normalize`): lower case, no trailing slash,
    with the query when the old URL had one. Only requests that end in 404 are
    looked up, so a path the new site serves is never redirected.
    """

    source = models.CharField(
        _("old address"),
        max_length=2000,
        help_text=_("Path of the old site, e.g. /page.php?id=12 or /about-us."),
    )
    target = models.CharField(
        _("new address"),
        max_length=2000,
        help_text=_("Path or full URL of the page that replaces it."),
    )
    permanent = models.BooleanField(
        _("permanent"),
        default=True,
        help_text=_("301 (search engines move the page) instead of 302."),
    )
    hits = models.PositiveIntegerField(_("hits"), default=0, editable=False)
    last_hit_at = models.DateTimeField(_("last hit"), null=True, editable=False)

    class Meta:
        verbose_name = _("redirect")
        verbose_name_plural = _("redirects")
        ordering = ("source",)
        constraints = [
            models.UniqueConstraint(
                fields=("source",),
                condition=Q(deleted_at__isnull=True),
                name="tpsdk_site_redirect_unique_source",
            )
        ]

    def __str__(self) -> str:
        """Return ``old -> new``."""
        return f"{self.source} -> {self.target}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Normalise the source and forget the cached lookup."""
        from tripaulx.site.redirects import forget, normalize

        self.source = normalize(self.source)
        super().save(*args, **kwargs)
        forget(self.source)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        """Soft-delete and forget the cached lookup."""
        from tripaulx.site.redirects import forget

        result = super().delete(*args, **kwargs)
        forget(self.source)
        return result
