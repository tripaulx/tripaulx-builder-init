"""Informative invitations: a code is required, clashes count, bounded lists."""

from datetime import timedelta
import uuid

from django.contrib.auth import get_user_model
from django.utils import timezone

from tests.accounts.helpers import code_from_mail
from tripaulx.central.models import CentralSession, PendingInvitation
from tripaulx.central.services.emails import email_index

from .helpers import CODE, START
from .invitation_helpers import CPF, GUEST, INFORMATIVE, InvitationTestCase


class TrustedDeviceTests(InvitationTestCase):
    def _device_session(self) -> tuple[str, str]:
        """Prove GUEST trusting the browser; reopen with the device token only."""
        ticket = self.central("post", START, {"email": GUEST}).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail(), "trust_device": True}
        token = self.central("post", CODE, body).data["device_token"]
        start = {"email": GUEST, "device_token": token}
        reopened = self.central("post", START, start)
        assert reopened.data["trusted_device"] is True
        return str(reopened.data["session"]), token

    def test_a_device_session_lists_but_cannot_accept(self):
        self.invite()
        session, _token = self._device_session()
        assert len(self.listed(session)) == 1
        resp = self.accept(session)
        assert resp.status_code == 403 and resp.data["code"] == "code_required"
        assert not get_user_model().objects.filter(email=GUEST).exists()

    def test_require_code_ignores_the_device_and_then_accepts(self):
        self.invite()
        _session, token = self._device_session()
        start = {"email": GUEST, "device_token": token, "require_code": True}
        started = self.central("post", START, start)
        assert "ticket" in started.data and "session" not in started.data
        body = {"ticket": started.data["ticket"], "code": code_from_mail()}
        session = self.central("post", CODE, body).data["session"]
        assert self.accept(session).status_code == 200

    def test_sessions_without_the_column_count_as_device(self):
        field = CentralSession._meta.get_field("opened_by")
        assert field.default == field.db_default.value == "device"
        self.invite()
        session = self.prove(GUEST)["session"]
        CentralSession.objects.update(opened_by="device")
        assert self.accept(session).data["code"] == "code_required"


class ClashLockoutTests(InvitationTestCase):
    tripaulx = {
        **INFORMATIVE,
        "CENTRAL_PASSWORD_MAX_FAILURES": 2,
        "CENTRAL_PASSWORD_WINDOW_SECONDS": 600,
    }

    def test_a_tax_id_in_use_counts_toward_the_lockout(self):
        self.make_user(email="ana@example.com", tax_id=CPF)
        self.invite()
        session = self.prove(GUEST)["session"]
        for _ in range(2):
            resp = self.accept(session)
            assert resp.status_code == 400 and resp.data["field"] == "tax_id"
            assert resp.data["detail"] == "This value is already in use."
        locked = self.accept(session, tax_id="")
        assert locked.status_code == 429 and locked.data["code"] == "locked"


class ListCapTests(InvitationTestCase):
    tripaulx = {**INFORMATIVE, "CENTRAL_MAX_WORKSPACES": 1}

    def test_stale_rows_cannot_push_a_real_invitation_off(self):
        self.invite()
        later = timezone.now() + timedelta(days=1)
        for schema in (self.tenant.schema_name, "ghost_schema"):
            PendingInvitation.objects.create(
                workspace_schema=schema,
                invitation_id=str(uuid.uuid4()),
                email_index=email_index(GUEST),
                expires_at=later,
                created_at=later,
            )
        assert len(self.listed(self.prove(GUEST)["session"])) == 1
