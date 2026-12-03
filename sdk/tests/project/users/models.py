"""Concrete user, as a generated project declares it, plus two own fields.

``phone`` is personal data of the project's own: it shows the pattern, a
``PersonalTextField`` (encrypted at rest, validated on the clear value).
"""

from django.core.validators import RegexValidator
from django.db import models

from tripaulx.accounts.models import AbstractTripaulxUser
from tripaulx.vault.pii.fields import PersonalTextField


class User(AbstractTripaulxUser):
    """Project user; ``phone`` and ``account_type`` exercise registration."""

    phone = PersonalTextField(
        max_length=20, blank=True, validators=[RegexValidator(r"^\+?[0-9]{8,15}$")]
    )
    account_type = models.CharField(max_length=16, blank=True)
