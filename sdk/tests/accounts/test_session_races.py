"""Races around a revocation: the cached state, a concurrent revoke, admin."""

from unittest import mock

from django.contrib import admin
from django.core.cache import cache
from django.db import connection
from django.test import RequestFactory
from django.utils import timezone

from tripaulx.accounts.admin import AuthSessionAdmin
from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.sessions import state
from tripaulx.accounts.services.tokens import access_for
from tripaulx.accounts.signals import session_revoked

from .session_helpers import SESSIONS, SessionTestCase, claims


class RevocationRaceTests(SessionTestCase):
    def setUp(self):
        super().setUp()
        self.sid = claims(self.pair["refresh"])["sid"]

    def test_a_late_active_never_overwrites_a_revoked_state(self):
        # The reader missed and read the row before the revocation committed;
        # the commit already wrote "revoked" when the reader's write lands.
        cache.set(state.key(self.sid), state.REVOKED)
        with mock.patch.object(state, "_get", return_value=None):
            assert state.is_active(self.sid) is True  # the stale read itself
        assert cache.get(state.key(self.sid)) == state.REVOKED
        assert self.me(self.pair["access"]).status_code == 401

    def test_a_concurrent_revocation_keeps_its_reason(self):
        seen = []

        def receiver(sender, **kwargs):
            seen.append(kwargs)

        session_revoked.connect(receiver)
        self.addCleanup(session_revoked.disconnect, receiver)

        def first_wins(execute, sql, params, many, context):
            result = execute(sql, params, many, context)
            if sql.lstrip().upper().startswith("SELECT") and not seen:
                seen.append({"reason": "reuse"})
                AuthSession.objects.filter(pk=self.sid).update(
                    revoked_at=timezone.now(), revoked_reason="reuse"
                )
            return result

        queryset = AuthSession.objects.filter(pk=self.sid)
        with connection.execute_wrapper(first_wins):
            count = sessions.revoke(queryset, "logout")
        assert count == 0
        assert AuthSession.objects.get(pk=self.sid).revoked_reason == "reuse"
        assert [item["reason"] for item in seen] == ["reuse"]

    def test_deleting_in_the_admin_revokes_first(self):
        assert self.me(self.pair["access"]).status_code == 200  # cached "active"
        model_admin = AuthSessionAdmin(AuthSession, admin.site)
        request = RequestFactory().post("/")
        model_admin.delete_queryset(request, AuthSession.objects.filter(pk=self.sid))
        assert self.me(self.pair["access"]).status_code == 401

    def test_internal_access_tokens_are_not_listed_as_devices(self):
        access_for(self.user)
        rows = self.bearer(self.pair["access"]).get(SESSIONS).data["results"]
        assert [row["id"] for row in rows] == [str(self.sid)]
