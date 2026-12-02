"""The whole central login: e-mail, code, password, pass and workspace tokens."""

from django.core import mail

from tests.accounts.helpers import ME, PASSWORD
from tripaulx.accounts.services.tokens import CLAIM_SCHEMA
from tripaulx.central.models import CentralSession, EntryPass, hash_token

from .helpers import EMAIL, FORGET, START, WORKSPACES, CentralTestCase


class CentralFlowTests(CentralTestCase):
    def test_code_step_opens_a_session_and_lists_the_workspace(self):
        data = self.prove()
        assert data["workspaces"] == [
            {
                "id": self.workspace_id,
                "name": self.tenant.name,
                "url": f"http://{self.tenant.schema_name.replace('_', '-')}.sdk.test",
                "unlocked": False,
                "passkey": False,
                "role": self.user.role,
            }
        ]
        assert data["expires_in"] > 0

    def test_the_central_login_never_answers_with_workspace_tokens(self):
        data = self.prove()
        unlocked = self.unlock(data["session"]).data
        issued = self.entry_pass(data["session"]).data
        for body in (data, unlocked, issued):
            assert "access" not in body and "refresh" not in body

    def test_password_unlocks_and_the_pass_becomes_workspace_tokens(self):
        session = self.signed_in()
        issued = self.entry_pass(session)
        assert issued.status_code == 200, issued.data
        assert issued.data["enter_url"].endswith("/api/auth/enter/")
        assert issued.data["expires_in"] == 60
        resp = self.redeem(issued.data["entry_pass"])
        assert resp.status_code == 200, resp.data
        assert resp.data["user"]["email"] == EMAIL
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")
        assert client.get(ME).status_code == 200

    def test_workspace_tokens_carry_the_workspace_schema(self):
        from rest_framework_simplejwt.tokens import AccessToken

        resp = self.redeem(self.entry_pass(self.signed_in()).data["entry_pass"])
        claim = AccessToken(resp.data["access"])[CLAIM_SCHEMA]
        assert claim == self.tenant.schema_name

    def test_only_hashes_are_stored(self):
        data = self.prove()
        self.unlock(data["session"])
        raw = self.entry_pass(data["session"]).data["entry_pass"]
        assert EntryPass.objects.get().token_hash == hash_token(raw)
        assert CentralSession.objects.get().token_hash == hash_token(data["session"])
        stored = str(
            list(EntryPass.objects.values()) + list(CentralSession.objects.values())
        )
        assert raw not in stored and data["session"] not in stored

    def test_entering_does_not_ask_the_password_again(self):
        session = self.signed_in()
        for _ in range(2):
            resp = self.redeem(self.entry_pass(session).data["entry_pass"])
            assert resp.status_code == 200
        assert self.central("get", WORKSPACES, session=session).data["workspaces"][0][
            "unlocked"
        ]

    def test_forget_ends_the_session(self):
        session = self.signed_in()
        assert self.central("post", FORGET, session=session).status_code == 204
        assert self.central("get", WORKSPACES, session=session).status_code == 401
        assert self.entry_pass(session).status_code == 401

    def test_a_session_is_required(self):
        assert self.central("get", WORKSPACES).status_code == 401
        assert self.central("get", WORKSPACES, session="nope").status_code == 401
        assert self.unlock("nope", PASSWORD).status_code == 401

    def test_one_code_e_mail_per_start(self):
        self.central("post", START, {"email": EMAIL})
        assert len(mail.outbox) == 1
        assert mail.outbox[0].to == [EMAIL]
