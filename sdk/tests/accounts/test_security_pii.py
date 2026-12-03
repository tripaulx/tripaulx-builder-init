"""Invitations and security records keep personal data encrypted per workspace."""

import re

from django.core import mail

from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.accounts.models import (
    Invitation,
    RecoveryCode,
    TrustedDevice,
    WebAuthnCredential,
)
from tripaulx.accounts.services import invitations, recovery_codes
from tripaulx.vault.pii import index

from .helpers import LOGIN_VERIFY, AccountsTestCase, code_from_mail, make_passkey

DEVICES = "/api/auth/devices/"
INVITATIONS = "/api/workspace/invitations/"
AGENT = "Firefox/140 (Jane's laptop)"


class InvitationPersonalDataTests(AccountsTestCase):
    def setUp(self):
        self.owner = self.make_user(email="owner@example.com", role="owner")

    def _invite(self, email: str, name: str = "Bob Stone") -> Invitation:
        return invitations.create(
            self.owner,
            email,
            "member",
            origin="http://x",
            workspace="Acme",
            full_name=name,
        )

    def test_address_and_name_are_ciphertexts_with_a_workspace_index(self):
        invitation = self._invite("Bob@Example.com")
        assert_encrypted(Invitation, invitation.pk, "email", "full_name")
        assert_absent(Invitation, "bob", "stone")
        assert invitation.email_index == index.index("bob@example.com", "email")

    def test_a_new_invitation_replaces_the_pending_one_of_the_address(self):
        self._invite("bob@example.com")
        self._invite("BOB@example.com")
        assert invitations.pending().count() == 1

    def test_the_list_shows_clear_values_and_acceptance_works(self):
        self._invite("bob@example.com")
        listed = self.api_client(self.owner).get(INVITATIONS).data["results"]
        assert [item["email"] for item in listed] == ["bob@example.com"]
        token = re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)
        user = invitations.accept(token, "a-strong-password-31")
        assert (user.email, user.first_name, user.last_name) == (
            "bob@example.com",
            "Bob",
            "Stone",
        )


class SecurityRecordPersonalDataTests(AccountsTestCase):
    def test_trusted_device_is_encrypted_and_listed_in_clear(self):
        user = self.verified_user()
        ticket = self.login(user).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail(), "trust_device": True}
        client = self.anon_api_client()
        client.post(
            LOGIN_VERIFY, {**body, "device_label": "Desk"}, HTTP_USER_AGENT=AGENT
        )
        device = TrustedDevice.objects.get()
        assert_encrypted(TrustedDevice, device.pk, "device_label", "user_agent")
        assert_absent(TrustedDevice, "Desk", "laptop", "127.0.0.1")
        listed = self.api_client(user).get(DEVICES).data["results"]
        assert (listed[0]["device_label"], listed[0]["ip_address"]) == (
            "Desk",
            "127.0.0.1",
        )

    def test_passkey_name_and_recovery_label_are_encrypted(self):
        user = self.verified_user()
        passkey = make_passkey(user)
        recovery_codes.generate_codes(user, 2, label="Printed for Jane")
        assert_encrypted(WebAuthnCredential, passkey.pk, "name")
        assert_absent(WebAuthnCredential, "Key")
        assert_absent(RecoveryCode, "Jane")
        assert {code.label for code in RecoveryCode.objects.all()} == {
            "Printed for Jane"
        }
