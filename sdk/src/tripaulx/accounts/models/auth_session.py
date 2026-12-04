"""AuthSession: one signed-in device, the family of its refresh tokens.

Every login opens one row; every token of the session carries its id (the
``sid`` claim) and the refresh token carries the generation it was issued in
(``gen``). Rotating bumps the generation, so a refresh token from an older
generation is a copy someone kept: the whole family is revoked (see
``services.sessions.refresh``). Revoking a row also kills the access tokens
of the session at once (``services.sessions.state``).

The device name and the user agent are personal data, encrypted with the key
of the workspace, as are the IPs. The installation id of a native app is kept
only as a blind index.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel
from tripaulx.vault.pii.fields import PersonalIPField, PersonalTextField

WEB = "web"
NATIVE = "native"


class ClientKind(models.TextChoices):
    """What kind of client opened the session (the route decides ``web``)."""

    WEB = "web", _("Web")
    IOS = "ios", _("iOS")
    ANDROID = "android", _("Android")
    UNKNOWN = "unknown", _("Unknown")


class AuthSession(BaseModel):
    """A session: who, from which client, and the state of its token family."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="auth_sessions",
        verbose_name=_("user"),
    )
    client_kind = models.CharField(
        _("client kind"),
        max_length=16,
        choices=ClientKind.choices,
        default=ClientKind.WEB,
    )
    # How it started: password, totp, email, passkey, central, legacy...
    method = models.CharField(_("method"), max_length=32, blank=True, default="")
    # Blind index of the native installation id; empty on the web.
    installation = models.CharField(
        _("installation"), max_length=64, blank=True, default="", db_index=True
    )
    device_name = PersonalTextField(_("device name"), max_length=120, blank=True)
    app_version = models.CharField(
        _("app version"), max_length=40, blank=True, default=""
    )
    user_agent = PersonalTextField(_("user agent"), blank=True)
    created_ip = PersonalIPField(_("IP address at sign-in"))
    last_ip = PersonalIPField(_("last IP address"))
    last_seen_at = models.DateTimeField(_("last seen at"), default=timezone.now)
    generation = models.PositiveIntegerField(_("generation"), default=1)
    # Start of the grace window of ``generation - 1``.
    rotated_at = models.DateTimeField(_("rotated at"), null=True, blank=True)
    # ``exp`` of the current refresh token (idle expiry); null: no refresh.
    refresh_expires_at = models.DateTimeField(
        _("refresh expires at"), null=True, blank=True
    )
    # Absolute maximum age: no refresh renews the session past it.
    expires_at = models.DateTimeField(_("expires at"), db_index=True)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)
    revoked_reason = models.CharField(
        _("revoked reason"), max_length=32, blank=True, default=""
    )
    # The device key every refresh must be signed with: ``es256:<public key>``
    # or ``appattest:<key id>``; empty: no proof asked (see ``device_keys``).
    device_key = models.CharField(
        _("device key"), max_length=255, blank=True, default="", db_default=""
    )
    # How the sign-in's app attestation went: "", passed, failed, missing.
    attestation = models.CharField(
        _("attestation"), max_length=16, blank=True, default="", db_default=""
    )
    # ``jti`` of the pre-sessions refresh token this family adopted.
    legacy_jti = models.CharField(
        _("legacy token id"), max_length=64, blank=True, default=""
    )

    class Meta:
        verbose_name = _("session")
        verbose_name_plural = _("sessions")
        ordering = ("-last_seen_at",)
        indexes = [models.Index(fields=["user", "revoked_at"])]
        constraints = [
            models.UniqueConstraint(
                fields=["legacy_jti"],
                condition=~Q(legacy_jti=""),
                name="tpsdk_authsession_legacy_jti_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.client_kind} · {self.user_id} · {self.pk}"

    @property
    def channel(self) -> str:
        """``web`` or ``native``: a token never crosses between them."""
        return WEB if self.client_kind == ClientKind.WEB else NATIVE

    def is_active(self, now: object = None) -> bool:
        """Not revoked and not past its absolute maximum age."""
        moment = now or timezone.now()
        return self.revoked_at is None and moment < self.expires_at  # type: ignore[operator]
