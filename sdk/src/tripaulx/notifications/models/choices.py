"""Choices shared by the notifications models."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class Channel(models.TextChoices):
    """Channels a person can turn off; the in-app list is always on."""

    EMAIL = "email", _("E-mail")
    PUSH = "push", _("Push")


class Tone(models.TextChoices):
    """Semantic tone: clients pick the colour of the icon from it."""

    INFO = "info", _("Information")
    SUCCESS = "success", _("Success")
    WARNING = "warning", _("Warning")
    DANGER = "danger", _("Danger")


class PushEnvironment(models.TextChoices):
    """APNs environment that issued a token (Android is always production)."""

    PRODUCTION = "production", _("Production")
    SANDBOX = "sandbox", _("Sandbox")
