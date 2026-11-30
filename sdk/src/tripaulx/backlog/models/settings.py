"""Who is notified of a new request and who may send one (one per workspace).

A singleton per tenant (fixed primary key ``1``): every workspace has its own
schema, so "one row per schema" already means "one per workspace". Workspace
admins need not be in ``reporters``: whoever handles the backlog can always
send a request.

Besides users, the notice of a new request may go to addresses outside the
application (:class:`~tripaulx.backlog.models.NoticeEmail`), but only of a
trusted domain and only after the owner of the address confirmed a code.
Adding a domain requires the password or a passkey of whoever adds it. The
domain rule holds when the address is added AND when the notice is sent:
removing a domain stops its e-mails at once.

This model does not inherit ``BaseModel``: it is a singleton, and soft delete
makes no sense for it.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

SINGLETON_PK = 1


class BacklogSettings(models.Model):
    """Backlog settings of the workspace (singleton, primary key ``1``)."""

    notified_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        verbose_name=_("receive the e-mail of a new request"),
        related_name="+",
        blank=True,
    )
    reporters = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        verbose_name=_("may send requests"),
        related_name="+",
        blank=True,
    )
    trusted_domains = models.JSONField(
        _("trusted domains"),
        default=list,
        blank=True,
        help_text=_(
            "E.g. example.com. Only addresses of these domains may receive the notice."
        ),
    )
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("request settings")
        verbose_name_plural = _("request settings")

    def __str__(self) -> str:
        return str(_("Request settings"))

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Force the singleton primary key."""
        self.pk = SINGLETON_PK
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> BacklogSettings:
        """Return (creating it) the singleton of the current schema."""
        obj, _created = cls.objects.get_or_create(pk=SINGLETON_PK)
        return obj
