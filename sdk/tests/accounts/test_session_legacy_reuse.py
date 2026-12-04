"""Legacy tokens: a reused adoption ends the adopter; revoke-others says so."""

from django.db import connection
from rest_framework_simplejwt.tokens import RefreshToken

from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services.tokens import CLAIM_SCHEMA
from tripaulx.accounts.signals import refresh_reuse_detected

from .session_helpers import (
    LEGACY_NO_GRACE,
    LEGACY_ON,
    REVOKE_OTHERS,
    SessionTestCase,
    claims,
)


def legacy(user) -> RefreshToken:
    """Return a refresh token as the previous release issued it (no ``sid``)."""
    token = RefreshToken.for_user(user)
    token[CLAIM_SCHEMA] = connection.schema_name
    return token


class LegacyReuseTests(SessionTestCase):
    tripaulx = LEGACY_ON

    def setUp(self):
        super().setUp()
        self.old = legacy(self.user)
        self.raw = str(self.old)

    def test_the_token_again_after_the_window_revokes_the_adopter(self):
        seen = []

        def receiver(sender, **kwargs):
            seen.append(kwargs)

        refresh_reuse_detected.connect(receiver)
        self.addCleanup(refresh_reuse_detected.disconnect, receiver)
        with self.settings(TRIPAULX=LEGACY_NO_GRACE):
            thief = self.refresh(self.raw).data
            resp = self.refresh(self.raw)
        assert resp.status_code == 401
        session = AuthSession.objects.get(pk=claims(thief["refresh"])["sid"])
        assert session.revoked_reason == "reuse"
        assert self.me(thief["access"]).status_code == 401
        assert [item["session_id"] for item in seen] == [str(session.pk)]

    def test_revoke_others_from_a_legacy_token_says_old_tokens_remain(self):
        client = self.bearer(str(self.old.access_token))
        other = legacy(self.user)
        resp = client.post(REVOKE_OTHERS, {}, format="json")
        assert resp.status_code == 200 and resp.data["legacy_remaining"] is True
        assert self.refresh(str(other)).status_code == 200  # left alone
        adopted = self.refresh(self.raw).data
        again = self.bearer(adopted["access"]).post(REVOKE_OTHERS, {}, format="json")
        assert again.data["legacy_remaining"] is False
