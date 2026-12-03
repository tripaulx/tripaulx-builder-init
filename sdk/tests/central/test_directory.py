"""Which workspaces an e-mail sees: proven links, checked on every read."""

from django.core import mail

from tripaulx.central.models import EmailProof
from tripaulx.central.services import directory, proofs
from tripaulx.central.services.emails import email_index
from tripaulx.tenants.models import Workspace

from .helpers import EMAIL, WORKSPACES, CentralTestCase


class DirectoryTests(CentralTestCase):
    def _listed(self) -> list:
        return directory.proven_workspaces(email_index(EMAIL))

    def test_proven_account_is_listed(self):
        links = self._listed()
        assert [link.schema for link in links] == [self.tenant.schema_name]
        assert [user.pk for user in links[0].users] == [self.user.pk]

    def test_being_registered_is_not_enough(self):
        self.make_user(email="guest@example.com")
        assert directory.proven_workspaces(email_index("guest@example.com")) == []

    def test_e_mail_is_compared_normalized(self):
        assert directory.proven_workspaces(email_index("  JANE@Example.com ")) != []

    def test_inactive_account_leaves_the_list(self):
        type(self.user).objects.filter(pk=self.user.pk).update(is_active=False)
        assert self._listed() == []

    def test_changed_e_mail_leaves_the_list(self):
        type(self.user).objects.filter(pk=self.user.pk).update(email="new@example.com")
        assert self._listed() == []
        assert directory.proven_workspaces(email_index("new@example.com")) == []

    def test_inactive_workspace_leaves_the_list(self):
        Workspace.objects.filter(pk=self.tenant.pk).update(is_active=False)
        assert self._listed() == []

    def test_proof_of_a_missing_schema_is_ignored(self):
        EmailProof.objects.update(workspace_schema="gone_workspace")
        assert self._listed() == []

    def test_find_by_public_id(self):
        jane = email_index(EMAIL)
        assert directory.find(jane, self.workspace_id) is not None
        assert directory.find(jane, "0d3f6c1e-3a54-4d0c-9a0e-5a4a1c2b3d4e") is None

    def test_the_list_is_read_again_on_every_call(self):
        session = self.prove()["session"]
        type(self.user).objects.filter(pk=self.user.pk).update(is_active=False)
        data = self.central("get", WORKSPACES, session=session).data
        assert data["workspaces"] == []


class ProofTests(CentralTestCase):
    def test_proof_follows_the_current_e_mail(self):
        assert proofs.is_proven(self.user, self.tenant.schema_name)
        self.user.email = "new@example.com"
        assert not proofs.is_proven(self.user, self.tenant.schema_name)

    def test_a_new_proof_replaces_the_old_one(self):
        proofs.record(self.user, "login_2fa")
        proof = EmailProof.objects.get()
        assert (proof.via, proof.email_index) == ("login_2fa", email_index(EMAIL))
        assert proof.email == ""

    def test_typing_an_e_mailed_code_records_the_proof(self):
        from tests.accounts.helpers import code_from_mail
        from tripaulx.accounts.models import EmailCodePurpose
        from tripaulx.accounts.services import email_codes

        guest = self.make_user(email="guest@example.com")
        email_codes.issue_code(guest, EmailCodePurpose.LOGIN_2FA)
        email_codes.verify_code(guest, EmailCodePurpose.LOGIN_2FA, code_from_mail())
        assert proofs.is_proven(guest, self.tenant.schema_name)

    def test_accepting_an_invitation_records_the_proof(self):
        import re

        from tripaulx.accounts.services import invitations

        owner = self.make_user(email="owner@example.com", role="owner")
        invitations.create(
            owner, "new@example.com", "member", origin="http://x", workspace="Acme"
        )
        token = re.search(r"token=([\w-]+)", mail.outbox[-1].body).group(1)
        user = invitations.accept(token, "a-strong-password-31")
        assert proofs.is_proven(user, self.tenant.schema_name)
