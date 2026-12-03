"""Admins invite with a name, see it listed, and resend a pending invitation."""

from datetime import timedelta
import re

from django.core import mail
from django.utils import timezone

from tripaulx.accounts.models import Invitation, Role

from .helpers import AccountsTestCase

INVITATIONS = "/api/workspace/invitations/"
ACCEPT = "/api/auth/invitations/accept/"
PASSWORD = "brand-new-password-55"


def resend_url(pk) -> str:
    return f"{INVITATIONS}{pk}/resend/"


class InvitationResendTests(AccountsTestCase):
    def setUp(self):
        self.owner = self.verified_user("owner@example.com", role=Role.OWNER)
        self.admin = self.verified_user("admin@example.com", role=Role.ADMIN)

    def _invite(self, actor=None, role="member", **extra):
        body = {"email": "new@example.com", "role": role, **extra}
        return self.api_client(actor or self.owner).post(
            INVITATIONS, body, format="json"
        )

    def _token(self):
        match = re.search(r"token=([\w-]+)", mail.outbox[-1].body)
        assert match is not None
        return match.group(1)

    def test_the_name_given_is_stored_and_listed(self):
        resp = self._invite(full_name="  Maria   da Silva ")
        assert resp.status_code == 201 and resp.data["full_name"] == "Maria da Silva"
        assert Invitation.objects.get().full_name == "Maria da Silva"
        listed = self.api_client(self.admin).get(INVITATIONS).data["results"]
        assert listed[0]["full_name"] == "Maria da Silva"

    def test_resend_mails_again_with_a_new_validity_and_a_new_link(self):
        self._invite(full_name="Maria")
        old_token = self._token()
        invitation = Invitation.objects.get()
        Invitation.objects.filter(pk=invitation.pk).update(
            expires_at=timezone.now() + timedelta(hours=1)
        )
        resp = self.api_client(self.admin).post(resend_url(invitation.pk))
        assert resp.status_code == 200 and resp.data["full_name"] == "Maria"
        assert len(mail.outbox) == 2
        renewed = Invitation.objects.get()
        assert renewed.pk == invitation.pk and renewed.role == Role.MEMBER
        assert renewed.expires_at > timezone.now() + timedelta(days=6)
        new_token = self._token()
        assert new_token != old_token
        anon = self.anon_api_client()
        body = {"password": PASSWORD, "password_confirm": PASSWORD}
        assert anon.post(ACCEPT, {"token": old_token, **body}).status_code == 400
        assert anon.post(ACCEPT, {"token": new_token, **body}).status_code == 201

    def test_only_an_owner_resends_an_owner_invitation(self):
        self._invite(role="owner")
        pk = Invitation.objects.get().pk
        assert self.api_client(self.admin).post(resend_url(pk)).status_code == 403
        assert self.api_client(self.owner).post(resend_url(pk)).status_code == 200

    def test_a_revoked_or_unknown_invitation_is_not_found(self):
        self._invite()
        invitation = Invitation.objects.get()
        client = self.api_client(self.admin)
        client.delete(f"{INVITATIONS}{invitation.pk}/")
        assert client.post(resend_url(invitation.pk)).status_code == 404
        assert len(mail.outbox) == 1

    def test_a_member_cannot_resend(self):
        self._invite()
        member = self.verified_user("member@example.com", role=Role.MEMBER)
        pk = Invitation.objects.get().pk
        assert self.api_client(member).post(resend_url(pk)).status_code == 403


class InformativeResendTests(AccountsTestCase):
    tripaulx = {
        "BASE_DOMAIN": "sdk.test",
        "APP_NAME": "Acme",
        "INVITATION_MODE": "informative",
    }

    def setUp(self):
        super().setUp()
        self.owner = self.verified_user("owner@example.com", role=Role.OWNER)

    def test_resend_sends_the_notice_again_and_renews_the_central_hint(self):
        from tripaulx.central.models import PendingInvitation

        body = {"email": "new@example.com", "role": "member"}
        self.api_client(self.owner).post(INVITATIONS, body, format="json")
        invitation = Invitation.objects.get()
        soon = timezone.now() + timedelta(hours=1)
        Invitation.objects.filter(pk=invitation.pk).update(expires_at=soon)
        PendingInvitation.objects.update(expires_at=soon)
        resp = self.api_client(self.owner).post(resend_url(invitation.pk))
        assert resp.status_code == 200
        assert len(mail.outbox) == 2 and "token=" not in mail.outbox[-1].body
        assert PendingInvitation.objects.get().expires_at > soon + timedelta(days=5)
