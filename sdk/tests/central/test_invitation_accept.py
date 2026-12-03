"""Accepting an informative invitation in the central login, then entering."""

import datetime

from django.contrib.auth import get_user_model
import pytest

from tests.pii_helpers import assert_encrypted
from tripaulx.accounts.models import Invitation
from tripaulx.accounts.services import invitations
from tripaulx.accounts.services.errors import MembershipError
from tripaulx.central.models import EmailProof, PendingInvitation
from tripaulx.central.services import proofs

from .helpers import ENTER, WORKSPACES
from .invitation_helpers import CPF, GUEST, NEW_PASSWORD, InvitationTestCase


class InvitationAcceptTests(InvitationTestCase):
    def test_accept_creates_the_member_and_the_enter_step_works(self):
        self.invite(role="admin")
        session = self.prove(GUEST)["session"]
        resp = self.accept(session)
        assert resp.status_code == 200, resp.data
        entry = [w for w in resp.data["workspaces"] if w["id"] == self.workspace_id]
        assert entry[0]["unlocked"] is True and "invitation" not in entry[0]
        user = get_user_model().objects.get(email=GUEST)
        assert (user.role, user.email_verified) == ("admin", True)
        assert (user.first_name, user.last_name) == ("Beatriz", "Souza")
        assert user.display_name == "Bia" and user.tax_id == "52998224725"
        assert user.birth_date == datetime.date(1990, 5, 17)
        assert_encrypted(get_user_model(), user.pk, "display_name", "tax_id")
        assert_encrypted(get_user_model(), user.pk, "birth_date", "first_name")
        assert proofs.is_proven(user, self.tenant.schema_name)
        assert EmailProof.objects.get(user_id=str(user.pk)).via == "central_invitation"
        assert Invitation.objects.get().accepted_at is not None
        assert not PendingInvitation.objects.exists()
        issued = self.central("post", ENTER, {"workspace": self.workspace_id}, session)
        assert issued.status_code == 200, issued.data
        entered = self.redeem(issued.data["entry_pass"])
        assert entered.status_code == 200, entered.data
        assert entered.data["user"]["email"] == GUEST

    def test_double_accept_is_refused(self):
        self.invite()
        session = self.prove(GUEST)["session"]
        assert self.accept(session).status_code == 200
        again = self.accept(session, tax_id="")
        assert again.status_code == 400 and again.data["code"] == "invitation_invalid"
        assert get_user_model().objects.filter(email=GUEST).count() == 1

    def test_revoked_between_listing_and_accept(self):
        invitation = self.invite()
        session = self.prove(GUEST)["session"]
        invitation.delete()
        resp = self.accept(session)
        assert resp.status_code == 400 and resp.data["code"] == "invitation_invalid"
        assert not get_user_model().objects.filter(email=GUEST).exists()

    def test_a_racing_acceptance_creates_nothing(self):
        invitation = self.invite()
        # Another request claimed it after this one read it as pending.
        Invitation.objects.filter(pk=invitation.pk).update(
            accepted_at=invitation.created_at
        )
        with pytest.raises(MembershipError):
            invitations.accept_proven(
                invitation,
                NEW_PASSWORD,
                NEW_PASSWORD,
                full_name="Bia Souza",
                extra={"tax_id": CPF},
            )
        assert not get_user_model().objects.filter(email=GUEST).exists()

    def test_another_e_mail_or_workspace_is_refused(self):
        self.invite()
        other = self.prove("other@example.com")["session"]
        resp = self.accept(other)
        assert resp.status_code == 400 and resp.data["code"] == "invitation_invalid"
        guest = self.prove(GUEST)["session"]
        wrong = self.accept(guest, workspace="00000000-0000-0000-0000-000000000000")
        assert wrong.data["code"] == "invitation_invalid"
        assert self.accept("nope").data["code"] == "session_expired"
        assert not get_user_model().objects.filter(email=GUEST).exists()

    def test_required_fields_and_password_rules(self):
        self.invite()
        session = self.prove(GUEST)["session"]
        for override, field in (
            ({"full_name": " "}, "full_name"),
            ({"tax_id": ""}, "tax_id"),
            ({"tax_id": "12"}, "tax_id"),
            ({"birth_date": "2999-01-01"}, "birth_date"),
            ({"password_confirm": "something-else-99"}, "password_confirm"),
            ({"password": "123", "password_confirm": "123"}, "password"),
        ):
            resp = self.accept(session, **override)
            assert resp.status_code == 400, override
            assert resp.data["field"] == field, (override, resp.data)
        assert self.accept(session).status_code == 200

    def test_protected_fields_are_ignored(self):
        self.invite(role="member")
        session = self.prove(GUEST)["session"]
        resp = self.accept(
            session, role="owner", is_staff=True, is_superuser=True, email="x@x.com"
        )
        assert resp.status_code == 200, resp.data
        user = get_user_model().objects.get(email=GUEST)
        assert user.role == "member" and not user.is_staff and not user.is_superuser

    def test_a_tax_id_in_use_answers_like_registration(self):
        self.make_user(email="ana@example.com", tax_id=CPF)
        self.invite()
        resp = self.accept(self.prove(GUEST)["session"])
        assert resp.status_code == 400 and resp.data["field"] == "tax_id"
        assert resp.data["detail"] == "This value is already in use."

    def test_link_mode_answers_404(self):
        session = self.prove(GUEST)["session"]
        with self.settings(TRIPAULX={"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}):
            assert self.accept(session).status_code == 404
        assert self.central("get", WORKSPACES, session=session).status_code == 200
