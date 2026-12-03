"""Purge of ended sessions, the admin action and the shared-cache check."""

from datetime import timedelta
from unittest import mock

from django.contrib import admin
from django.test import RequestFactory, override_settings
from django.utils import timezone

from tripaulx.accounts.admin import AuthSessionAdmin
from tripaulx.accounts.checks import shared_cache
from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.personal_data import purge_auth_sessions
from tripaulx.accounts.services import sessions

from .session_helpers import SessionTestCase, session_of

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REDIS = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache"}}


class RetentionTests(SessionTestCase):
    def _aged(self, **fields):
        session = sessions.open_session(self.user, None, "internal")
        AuthSession.objects.filter(pk=session.pk).update(**fields)
        return session

    def test_purge_deletes_sessions_ended_long_ago(self):
        long_ago = timezone.now() - timedelta(days=31)
        revoked = self._aged(revoked_at=long_ago)
        expired = self._aged(expires_at=long_ago)
        idle = self._aged(refresh_expires_at=long_ago)
        recent = self._aged(revoked_at=timezone.now() - timedelta(days=1))
        live = session_of(self.pair["refresh"])
        assert purge_auth_sessions(timezone.now(), dry_run=True) == 3
        assert purge_auth_sessions(timezone.now(), dry_run=False) == 3
        left = set(AuthSession.all_objects.values_list("pk", flat=True))
        assert left == {recent.pk, live.pk}
        assert not {revoked.pk, expired.pk, idle.pk} & left

    def test_admin_action_revokes_and_kills_access(self):
        model_admin = AuthSessionAdmin(AuthSession, admin.site)
        request = RequestFactory().post("/")
        queryset = AuthSession.objects.filter(pk=session_of(self.pair["refresh"]).pk)
        with mock.patch.object(model_admin, "message_user") as message:
            model_admin.revoke_sessions(request, queryset)
        assert message.called
        assert session_of(self.pair["refresh"]).revoked_reason == "admin"
        assert self.me(self.pair["access"]).status_code == 401


def test_a_per_process_cache_is_reported():
    native = {"BASE_DOMAIN": "sdk.test", "NATIVE_API_ENABLED": True}
    with override_settings(CACHES=LOCMEM):
        assert [item.id for item in shared_cache()] == ["tripaulx.I002"]
        with override_settings(TRIPAULX=native):
            assert [item.id for item in shared_cache()] == ["tripaulx.W002"]
    with override_settings(CACHES=REDIS, TRIPAULX=native):
        assert shared_cache() == []
