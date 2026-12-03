"""Real answers of the central login fit their documented responses."""

from tests.accounts.helpers import code_from_mail
from tests.openapi_helpers import assert_documented
from tripaulx.central.api.serializers import (
    CentralOpenedResponse,
    CentralStartResponse,
    CentralWorkspacesResponse,
    EnterResponse,
    EntryPassResponse,
)

from .helpers import CODE, START, WORKSPACES, CentralTestCase
from .invitation_helpers import GUEST, InvitationTestCase


class CentralContractTests(CentralTestCase):
    def test_every_step(self):
        started = self.central("post", START, {"email": self.user.email})
        assert_documented(CentralStartResponse, started.data)
        body = {"ticket": started.data["ticket"], "code": code_from_mail()}
        opened = self.central("post", CODE, body)
        assert_documented(CentralOpenedResponse, opened.data)
        session = opened.data["session"]
        listed = self.central("get", WORKSPACES, session=session)
        assert_documented(CentralWorkspacesResponse, listed.data)
        assert_documented(CentralWorkspacesResponse, self.unlock(session).data)
        issued = self.entry_pass(session)
        assert_documented(EntryPassResponse, issued.data)
        entered = self.redeem(issued.data["entry_pass"])
        assert entered.status_code == 200, entered.data
        assert_documented(EnterResponse, entered.data)


class InvitationContractTests(InvitationTestCase):
    def test_invitation_entry_and_acceptance(self):
        self.invite()
        opened = self.prove(GUEST)
        assert_documented(CentralOpenedResponse, opened)
        accepted = self.accept(opened["session"])
        assert accepted.status_code == 200, accepted.data
        assert_documented(CentralWorkspacesResponse, accepted.data)
