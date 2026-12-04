"""What a universal link opens in the app: an invitation, a password reset."""

import re

from django.core import mail

from tests.accounts.helpers import code_from_mail
from tripaulx.accounts.models import AuthSession, Role

from .helpers import N, NativeTestCase

ACCEPT = f"{N}invitations/accept/"
RESET = f"{N}password/reset/"
CONFIRM = f"{N}password/reset/confirm/"
NEW = "brand-new-password-55"


class NativeInvitationLinkTests(NativeTestCase):
    def test_the_app_accepts_a_link_invitation_and_signs_in(self):
        admin = self.verified_user("admin@example.com", role=Role.ADMIN)
        body = {"email": "new@example.com", "role": "member"}
        sent = self.api_client(admin).post("/api/workspace/invitations/", body)
        assert sent.status_code == 201, sent.data
        token = re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)
        accept = {"token": token, "password": NEW, "password_confirm": NEW}
        done = self.app().post(ACCEPT, accept, format="json")
        assert done.status_code == 201, done.data
        assert "refresh" in done.data and not done.cookies
        row = AuthSession.objects.get(pk=done.data["session"]["id"])
        assert (row.client_kind, row.method) == ("ios", "invitation")


class NativePasswordResetTests(NativeTestCase):
    def test_the_app_resets_the_password_with_the_e_mailed_code(self):
        email = {"email": self.user.email}
        assert self.app().post(RESET, email, format="json").status_code == 200
        body = {**email, "code": code_from_mail(), "password": NEW}
        done = self.app().post(
            CONFIRM, {**body, "password_confirm": NEW}, format="json"
        )
        assert done.status_code == 200, done.data
        self.user.refresh_from_db()
        assert self.user.check_password(NEW)
