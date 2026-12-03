"""Model used to exercise ``BaseModel``."""

from django.db import models

from tripaulx.core.models import BaseModel
from tripaulx.vault.fields import EncryptedTextField
from tripaulx.vault.pii.fields import (
    BlindIndexField,
    PersonalDateField,
    PersonalJSONField,
    PersonalTextField,
)


class Note(BaseModel):
    """A note with soft delete."""

    text = models.CharField(max_length=100)


class Contact(BaseModel):
    """A contact with an encrypted document number and its blind index."""

    document = EncryptedTextField(blank=True, default="")
    document_index = models.CharField(max_length=64, blank=True, db_index=True)


class Dossier(BaseModel):
    """Personal JSON and date fields, and a platform-scope indexed value."""

    notes = PersonalJSONField(null=True, blank=True)
    seen_on = PersonalDateField(blank=True)
    badge = PersonalTextField(blank=True, scope="platform", index="badge_index")
    badge_index = BlindIndexField(source="badge", purpose="badge", scope="platform")
