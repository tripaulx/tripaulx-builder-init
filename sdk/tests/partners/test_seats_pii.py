"""Seats keep e-mails encrypted, matched by a global index, also after a rotation."""

from django.conf import settings
from django.test import override_settings
import pytest

from tests.accounts.helpers import PASSWORD
from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.accounts.services import passwords
from tripaulx.central.services.emails import email_index
from tripaulx.partners.models import PartnerClient, PartnerSeat
from tripaulx.partners.services import seats
from tripaulx.partners.services.errors import PartnerError
from tripaulx.vault.pii import peppers

from .helpers import OWNER, PartnerTestCase, seats_url

ANA = "ana@example.com"
OLD, NEW = peppers.generate_pepper(), peppers.generate_pepper()


def _tripaulx(**extra):
    return override_settings(TRIPAULX={**settings.TRIPAULX, **extra})


class SeatPersonalDataTests(PartnerTestCase):
    def test_seat_and_client_rows_hold_ciphertexts_and_global_indexes(self):
        client = self.client_workspace()
        seats.grant(client, self.member(ANA), role="admin", actor=self.owner)
        seat = PartnerSeat.objects.get(email=ANA)
        assert seat.email_index == email_index(ANA)
        assert_encrypted(PartnerSeat, seat.pk, "email", "granted_by_email")
        assert_absent(PartnerSeat, "ana@", "owner@")
        assert_absent(PartnerClient, "owner@")
        assert PartnerClient.objects.get().created_by_email == OWNER
        assert PartnerClient.objects.filter(created_by_email=OWNER.upper()).exists()

    def test_seats_are_listed_by_e_mail(self):
        client = self.client_workspace()
        for email in ("zoe@example.com", "Bob@example.com"):
            seats.grant(client, self.member(email), role="member", actor=self.owner)
        found = self.api_client(self.owner).get(seats_url(client)).data["seats"]
        # Seats keep the normalized address; the list is sorted in memory.
        assert [seat["email"] for seat in found] == [
            "bob@example.com",
            OWNER,
            "zoe@example.com",
        ]


class SeatRotationTests(PartnerTestCase):
    def setUp(self):
        with _tripaulx(PII_INDEX_PEPPER=OLD):
            super().setUp()
            self.client_ws = self.client_workspace()
            self.ana = self.member(ANA)
            seats.grant(self.client_ws, self.ana, role="admin", actor=self.owner)
        rotated = _tripaulx(PII_INDEX_PEPPER=NEW, PII_PREVIOUS_INDEX_PEPPERS=(OLD,))
        rotated.enable()
        self.addCleanup(rotated.disable)

    def test_the_password_still_reaches_the_seat(self):
        passwords.change_password(self.ana, PASSWORD, "another-strong-password-77")
        assert self.account_in(self.client_ws, ANA).password == self.ana.password

    def test_a_second_active_seat_is_still_refused(self):
        with pytest.raises(PartnerError):
            seats.grant(self.client_ws, self.ana, role="member", actor=self.owner)
        assert PartnerSeat.objects.filter(email=ANA).count() == 1
