"""The central login across two workspaces stores no address, IP or agent."""

from django.contrib.auth import get_user_model
from django.db import connection
from django_tenants.utils import schema_context
from rest_framework.test import APIClient

from tests.accounts.helpers import code_from_mail
from tests.pii_helpers import assert_absent, assert_encrypted, raw_value
from tripaulx.central.models import CentralCode, CentralSession, EmailProof, EntryPass
from tripaulx.central.services import proofs
from tripaulx.central.services.emails import email_index
from tripaulx.tenants.services.provisioning import provision_workspace
from tripaulx.vault.pii import index

from .helpers import APP, CODE, EMAIL, START, WORKSPACES, CentralTestCase

SECOND = "acme_pii"
AGENT = "Agent/1.0 (Jane's laptop)"


class CentralPersonalDataTests(CentralTestCase):
    def setUp(self):
        super().setUp()

        def setup(_workspace):
            user = get_user_model().objects.create_user(email=EMAIL, password="x")
            get_user_model().objects.filter(pk=user.pk).update(
                password=self.user.password
            )
            proofs.record(user, "test")

        with schema_context("public"):
            self.second, _user = provision_workspace("Acme PII", SECOND, setup=setup)
        connection.set_tenant(self.tenant)

    def _prove(self) -> str:
        client = APIClient(HTTP_HOST=APP, HTTP_USER_AGENT=AGENT)
        client.defaults["REMOTE_ADDR"] = "203.0.113.9"
        ticket = client.post(START, {"email": "JANE@example.com"}).data["ticket"]
        body = {"ticket": ticket, "code": code_from_mail()}
        session = client.post(CODE, body, format="json").data["session"]
        connection.set_tenant(self.tenant)
        return str(session)

    def test_two_workspaces_are_listed_and_entered_through_the_index(self):
        session = self._prove()
        assert self.unlock(session).status_code == 200
        listed = self.central("get", WORKSPACES, session=session).data["workspaces"]
        assert {item["name"]: item["unlocked"] for item in listed} == {
            "Acme PII": True,
            self.tenant.name: True,
        }
        raw = self.entry_pass(session).data["entry_pass"]
        assert self.redeem(raw).status_code == 200
        with schema_context("public"):
            for model in (CentralCode, CentralSession, EmailProof, EntryPass):
                assert_absent(model, "jane", "203.0.113.9", "laptop")
            stored = {(row.email, row.email_index) for row in EmailProof.objects.all()}
            assert stored == {("", email_index(EMAIL))}
            assert CentralCode.objects.get().email_index == email_index(EMAIL)

    def test_ip_and_user_agent_are_encrypted_and_read_in_clear(self):
        self._prove()
        with schema_context("public"):
            session = CentralSession.objects.get()
            assert (session.issued_ip, session.user_agent) == ("203.0.113.9", AGENT)
            assert_encrypted(CentralSession, session.pk, "issued_ip", "user_agent")

    def test_each_workspace_encrypts_and_indexes_with_its_own_keys(self):
        table = get_user_model()
        first = raw_value(table, self.user.pk, "email_index")
        with schema_context(SECOND):
            other = get_user_model().objects.get()
            second = raw_value(table, other.pk, "email_index")
            assert other.email == EMAIL
        assert first != second
        assert email_index(EMAIL) not in (first, second)
        assert first == index.index(EMAIL, "email")

    def test_an_unproven_address_gets_the_same_answer(self):
        client = APIClient(HTTP_HOST=APP)
        response = client.post(START, {"email": "nobody@example.com"})
        connection.set_tenant(self.tenant)
        assert response.status_code == 200 and "ticket" in response.data
        with schema_context("public"):
            assert_absent(CentralCode, "nobody")
