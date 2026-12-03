"""A request: the screen crop, what the sender wrote and where they were.

The screenshot lives ENCRYPTED in the bucket: a screen may show anything the
workspace holds, and a readable image in a bucket is exactly what file
encryption exists to prevent. Only the object key and its measures stay here.

What the sender wrote, the page it came from, the technical context and the
sender's name are personal data too: encrypted with the key of the workspace.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel
from tripaulx.vault.pii.fields import PersonalJSONField, PersonalTextField

from .choices import RequestKind, RequestStatus


class BacklogItem(BaseModel):
    """A request sent from a screen of the application."""

    number = models.PositiveIntegerField(
        _("number"),
        unique=True,
        editable=False,
        help_text=_("Short reference to talk about the request (#12)."),
    )
    kind = models.CharField(_("kind"), max_length=16, choices=RequestKind.choices)
    description = PersonalTextField(_("description"))
    status = models.CharField(
        _("status"),
        max_length=16,
        choices=RequestStatus.choices,
        default=RequestStatus.NEW,
        db_index=True,
    )
    reply = PersonalTextField(
        _("reply"), blank=True, help_text=_("Visible to whoever sent the request.")
    )
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)

    page_url = PersonalTextField(_("page"), max_length=2000, blank=True)
    page_title = PersonalTextField(_("page title"), max_length=300, blank=True)
    context = PersonalJSONField(
        _("technical context"),
        default=dict,
        blank=True,
        help_text=_("Window size, pixel density, browser and theme."),
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("sent by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # The name AT THE TIME of sending: the item stays readable if the account
    # disappears.
    created_by_label = PersonalTextField(_("sent by (name)"), max_length=300)

    screenshot_key = models.CharField(_("screenshot key"), max_length=500, blank=True)
    screenshot_content_type = models.CharField(
        _("screenshot type"), max_length=50, blank=True
    )
    screenshot_width = models.PositiveIntegerField(
        _("screenshot width"), null=True, blank=True
    )
    screenshot_height = models.PositiveIntegerField(
        _("screenshot height"), null=True, blank=True
    )
    screenshot_size = models.PositiveIntegerField(
        _("screenshot size"), null=True, blank=True
    )

    class Meta:
        verbose_name = _("request")
        verbose_name_plural = _("requests")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"#{self.number} · {self.get_kind_display()}"

    @property
    def has_screenshot(self) -> bool:
        """Whether a screen crop was stored with the request."""
        return bool(self.screenshot_key)
