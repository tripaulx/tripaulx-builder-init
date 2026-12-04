"""AttestedKey: an App Attest key that Apple vouched for, in this schema.

The app attests a key once per base URL (``X-Attestation`` with
``attestation``); afterwards it proves each sign-in, and each refresh of a
session bound to the key, with an assertion of it. The counter only grows:
an assertion that does not raise it is a replay. The public key is not
secret; the installation is kept only as a blind index.
"""

from __future__ import annotations

from django.db import models
from django.utils.translation import gettext_lazy as _

from tripaulx.core.models import BaseModel


class AttestedKey(BaseModel):
    """A hardware key of one app installation, attested by the platform."""

    key_id = models.CharField(_("key id"), max_length=64, unique=True)
    platform = models.CharField(_("platform"), max_length=16, default="ios")
    app_id = models.CharField(_("app id"), max_length=255)
    # SubjectPublicKeyInfo (DER), base64url.
    public_key = models.TextField(_("public key"))
    counter = models.PositiveBigIntegerField(_("counter"), default=0)
    installation = models.CharField(
        _("installation"), max_length=64, blank=True, default="", db_index=True
    )
    last_used_at = models.DateTimeField(_("last used at"), null=True, blank=True)

    class Meta:
        verbose_name = _("attested key")
        verbose_name_plural = _("attested keys")

    def __str__(self) -> str:
        return f"{self.platform} · {self.key_id[:12]}"
