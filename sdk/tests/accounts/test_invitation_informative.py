"""Informative invitations, workspace side: the e-mail is never a key."""

import re

from django.core import mail
from django.core.checks import run_checks
from django.test import override_settings

from tripaulx.accounts.models import Invitation, Role
from tripaulx.accounts.services import invitations

from .helpers import AccountsTestCase

INVITATIONS = "/api/workspace/invitations/"
ACCEPT = "/api/auth/invitations/accept/"
CONFIG = "/api/auth/config/"
PASSWORD = "brand-new-password-55"
BASE = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}
INFORMATIVE = {
    **BASE,
    "INVITATION_MODE": "informative",
    "INVITATION_FIELDS": {"required": ("tax_id",), "fields": ("display_name",)},
}
TOKEN_RE = re.compile(r"token=([\w-]+)")


class InformativeInvitationTests(AccountsTestCase):
    tripaulx = INFORMATIVE

    def setUp(self):
        super().setUp()
        self.owner = self.verified_user("owner@example.com", role=Role.OWNER)

    def _invite(self, role="admin"):
        body = {"email": "new@example.com", "role": role}
        return self.api_client(self.owner).post(INVITATIONS, body, format="json")

    def _accept(self, token):
        body = {"token": token, "password": PASSWORD, "password_confirm": PASSWORD}
        return self.anon_api_client().post(ACCEPT, body, format="json")

    def test_the_e_mail_names_who_where_role_and_the_login_page_only(self):
        assert self._invite().status_code == 201
        message = mail.outbox[-1]
        html = message.alternatives[0][0]
        for body in (message.body, html):
            assert "owner@example.com" in body and "Test workspace" in body
            assert "Admin" in body and "7 days" in body
            assert "http://sdk.test/" in body
            assert "token" not in body and "accept-invitation" not in body
        assert not re.search(r"\b\d{6}\b", message.body)  # no code either
        assert message.to == ["new@example.com"]

    def test_the_token_route_is_closed(self):
        self._invite()
        invitation = Invitation.objects.get()
        resp = self._accept("anything")
        assert resp.status_code == 403
        assert resp.data["code"] == "invitation_link_disabled"
        assert Invitation.objects.get(pk=invitation.pk).accepted_at is None

    def test_a_link_sent_before_the_switch_is_refused(self):
        with override_settings(TRIPAULX=BASE):
            self._invite()
        token = TOKEN_RE.search(mail.outbox[-1].body).group(1)
        resp = self._accept(token)
        assert resp.status_code == 403
        assert resp.data["code"] == "invitation_link_disabled"
        with override_settings(TRIPAULX=BASE):
            assert self._accept(token).status_code == 201

    def test_the_platform_path_is_informative_too(self):
        with self.captureOnCommitCallbacks(execute=True):
            invitations.create_for_platform(
                "boss@example.com",
                Role.OWNER,
                inviter="Acme",
                origin=f"http://{self.tenant.get_primary_domain().domain}",
                workspace="Acme Ltda",
            )
        body = mail.outbox[-1].body
        assert "http://sdk.test/" in body and "Owner" in body
        assert "token" not in body and "accept-invitation" not in body

    def test_the_config_tells_the_mode_and_the_fields(self):
        data = self.anon_api_client().get(CONFIG).data
        assert data["invitation_mode"] == "informative"
        assert data["invitation_fields"] == {
            "required": ("tax_id",),
            "optional": ("display_name",),
        }

    def test_the_entry_url_is_configurable(self):
        options = {**INFORMATIVE, "INVITATION_ENTRY_URL": "{origin}/sign-in"}
        with override_settings(TRIPAULX=options):
            self._invite()
        assert "http://sdk.test/sign-in" in mail.outbox[-1].body


class InvitationSettingsCheckTests(AccountsTestCase):
    def _problems(self, **options):
        with override_settings(TRIPAULX={**BASE, **options}):
            return [m for m in run_checks() if m.id == "tripaulx.E003"]

    def test_defaults_are_fine(self):
        assert self._problems() == []

    def test_unknown_mode_or_protected_field_is_an_error(self):
        assert self._problems(INVITATION_MODE="magic")
        assert self._problems(INVITATION_FIELDS={"fields": ("role",)})
        assert self._problems(INVITATION_FIELDS={"required": ("nope",)})
