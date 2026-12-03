"""Abstract user model every project's concrete ``User`` inherits from.

The SDK cannot own the concrete model: ``AUTH_USER_MODEL`` must live in a
project app so each project can add fields and migrations of its own.

Personal data is encrypted at rest (``tripaulx.vault.pii``): the e-mail,
names, display name, birth date and tax id. The e-mail and the tax id are
found through blind indexes, unique per schema; ``filter(email=...)`` and
``email__iexact`` compare on ``email_index`` transparently.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from tripaulx.vault.pii.fields import (
    BlindIndexField,
    PersonalDateField,
    PersonalEmailField,
    PersonalTextField,
    index_update_fields,
)
from tripaulx.vault.pii.validators import validate_birth_date, validate_tax_id

from .managers import UserManager
from .roles import ADMIN_ROLES, Role

NAME_MAX = 150


class AbstractTripaulxUser(AbstractUser):
    """User identified by e-mail, with a workspace role and login flags."""

    username = None  # type: ignore[assignment]
    email = PersonalEmailField(_("e-mail address"), unique=True, index="email_index")
    email_index = BlindIndexField(source="email", purpose="email")
    first_name = PersonalTextField(_("first name"), max_length=NAME_MAX, blank=True)
    last_name = PersonalTextField(_("last name"), max_length=NAME_MAX, blank=True)
    # New columns get a database default too: the previous release inserts
    # users without them during a rolling deploy.
    display_name = PersonalTextField(
        _("display name"), max_length=NAME_MAX, blank=True, default="", db_default=""
    )
    birth_date = PersonalDateField(
        _("birth date"), null=True, blank=True, validators=[validate_birth_date]
    )
    tax_id = PersonalTextField(
        _("tax id"),
        max_length=32,
        blank=True,
        default="",
        db_default="",
        index="tax_id_index",
        normalize="tax_id",
        validators=[validate_tax_id],
        help_text=_("Document number of the person (letters and digits)."),
    )
    tax_id_index = BlindIndexField(source="tax_id", purpose="tax_id")
    email_verified = models.BooleanField(
        _("e-mail verified"),
        default=False,
        help_text=_("Confirmed through a verification code."),
    )
    password_login_disabled = models.BooleanField(
        _("passkey-only login"),
        default=False,
        help_text=_(
            "Disables e-mail and password login. Only applies while the user "
            "has at least one passkey."
        ),
    )
    role = models.CharField(
        _("role"), max_length=16, choices=Role.choices, default=Role.MEMBER
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    objects = UserManager()

    class Meta(AbstractUser.Meta):
        abstract = True
        verbose_name = _("user")
        verbose_name_plural = _("users")
        constraints = [
            models.UniqueConstraint(
                fields=["email_index"],
                condition=~Q(email_index=""),
                name="%(app_label)s_%(class)s_unique_email_index",
            ),
            models.UniqueConstraint(
                fields=["tax_id_index"],
                condition=~Q(tax_id_index=""),
                name="%(app_label)s_%(class)s_unique_tax_id_index",
            ),
        ]

    def __str__(self) -> str:
        return self.email

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Save, refreshing the blind index of every source in update_fields."""
        kwargs["update_fields"] = index_update_fields(
            type(self), kwargs.get("update_fields")
        )
        if kwargs["update_fields"] is None:
            del kwargs["update_fields"]
        super().save(*args, **kwargs)

    def validate_unique(self, exclude: Collection[str] | None = None) -> None:
        """Also refuse a tax id another user of the schema already holds.

        Its unique rule is on ``tax_id_index``, which no form edits, so
        Django's own check skips it and the save would fail instead.
        """
        super().validate_unique(exclude=exclude)
        if exclude and "tax_id" in exclude:
            return
        if type(self)._default_manager.value_taken("tax_id", self.tax_id, self.pk):
            raise ValidationError({"tax_id": _("This value is already in use.")})

    @property
    def is_workspace_admin(self) -> bool:
        """Whether the user may manage the workspace (owner or admin)."""
        return self.is_active and self.role in ADMIN_ROLES
