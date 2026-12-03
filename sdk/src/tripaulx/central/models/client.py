"""Which client a central row was issued to: a browser, or one app install.

A central session, a trusted browser and an entry pass only work for the
client that got them: ``client_kind`` (``web``, ``ios``, ``android``,
``unknown``) and, for a native app, ``installation``, the blind index of its
installation id in the platform scope (never the id itself). Rows from before
native apps existed are ``web`` with no installation.
"""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.accounts.models.auth_session import ClientKind


class ClientFields(models.Model):
    """``client_kind`` and ``installation`` (abstract)."""

    client_kind = models.CharField(
        _("client kind"),
        max_length=16,
        choices=ClientKind.choices,
        default=ClientKind.WEB,
        db_default=ClientKind.WEB,
    )
    installation = models.CharField(
        _("installation"), max_length=64, blank=True, default="", db_default=""
    )

    class Meta:
        abstract = True
