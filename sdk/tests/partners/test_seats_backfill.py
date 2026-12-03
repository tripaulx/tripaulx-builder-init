"""The backfill refuses two active seats of one client that would share an index."""

from django.utils import timezone
from django_tenants.utils import schema_context
import pytest

from tests.migration_helpers import update_raw
from tripaulx.central.services.emails import email_index
from tripaulx.partners.models import PartnerClient, PartnerSeat
from tripaulx.vault.pii.migration_ops import PersonalDataConflict, encrypt_rows

from .helpers import PartnerTestCase


class SeatBackfillTests(PartnerTestCase):
    def _legacy_seats(self, *emails: str) -> list[PartnerSeat]:
        client = PartnerClient.objects.create(
            partner=self.partner, workspace=self.tenant
        )
        seats = []
        for number, email in enumerate(emails):
            seat = PartnerSeat.objects.create(
                client=client,
                email=f"placeholder{number}@example.com",
                member_id="1",
                user_id=str(number),
                role="member",
            )
            update_raw(PartnerSeat, seat.pk, email=email, email_index="")
            seats.append(seat)
        return seats

    def test_active_seats_differing_by_case_abort_with_ids_only(self):
        with schema_context("public"):
            seats = self._legacy_seats("ana@example.com", "ANA@example.com")
            with pytest.raises(PersonalDataConflict) as exc:
                encrypt_rows(PartnerSeat, "public")
        message = str(exc.value)
        assert all(str(seat.pk) in message for seat in seats)
        assert "ana@" not in message.lower()

    def test_a_revoked_seat_does_not_count(self):
        with schema_context("public"):
            seats = self._legacy_seats("ana@example.com", "ANA@example.com")
            PartnerSeat.objects.filter(pk=seats[0].pk).update(revoked_at=timezone.now())
            assert encrypt_rows(PartnerSeat, "public") == 2
            indexes = set(PartnerSeat.objects.values_list("email_index", flat=True))
        assert indexes == {email_index("ana@example.com")}
