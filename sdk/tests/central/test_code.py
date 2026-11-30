"""The e-mail step: same answer for everyone, one code, limited guesses."""

from django.core import mail
from django.test import override_settings

from tests.accounts.helpers import code_from_mail
from tripaulx.central.models import CentralCode

from .helpers import CODE, EMAIL, START, CentralTestCase

UNKNOWN = "nobody@example.com"
TRIPAULX = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}


class StartTests(CentralTestCase):
    def test_unknown_address_gets_the_same_answer(self):
        known = self.central("post", START, {"email": EMAIL})
        unknown = self.central("post", START, {"email": UNKNOWN})
        assert known.status_code == unknown.status_code == 200
        assert (
            set(known.data)
            == set(unknown.data)
            == {
                "ticket",
                "expires_in",
                "resend_in",
            }
        )

    def test_unknown_address_gets_no_e_mail_without_budget(self):
        options = {**TRIPAULX, "CENTRAL_UNKNOWN_SENDS_PER_HOUR": 0}
        with override_settings(TRIPAULX=options):
            self.central("post", START, {"email": UNKNOWN})
            assert mail.outbox == []
            self.central("post", START, {"email": EMAIL})
        assert [message.to for message in mail.outbox] == [[EMAIL]]

    def test_unknown_address_proves_the_mailbox_but_lists_nothing(self):
        data = self.prove(UNKNOWN)
        assert data["workspaces"] == []

    def test_asking_again_inside_the_cooldown_sends_nothing_new(self):
        first = self.central("post", START, {"email": EMAIL}).data
        second = self.central("post", START, {"email": EMAIL}).data
        assert first["ticket"] == second["ticket"]
        assert len(mail.outbox) == 1

    def test_hourly_cap_of_codes_per_address(self):
        options = {**TRIPAULX, "CENTRAL_CODE_RESEND_COOLDOWN": 0}
        with override_settings(TRIPAULX=options):
            for _ in range(5):
                assert self.central("post", START, {"email": EMAIL}).status_code == 200
            assert self.central("post", START, {"email": EMAIL}).status_code == 429

    def test_invalid_address(self):
        assert (
            self.central("post", START, {"email": "not-an-e-mail"}).status_code == 400
        )

    def test_code_is_stored_as_a_hash(self):
        self.central("post", START, {"email": EMAIL})
        assert code_from_mail() not in CentralCode.objects.get().code_hash


class CodeTests(CentralTestCase):
    def setUp(self):
        super().setUp()
        self.ticket = self.central("post", START, {"email": EMAIL}).data["ticket"]

    def _try(self, code: str, ticket: str = ""):
        body = {"ticket": ticket or self.ticket, "code": code}
        return self.central("post", CODE, body)

    def test_wrong_code(self):
        assert self._try("000000").status_code == 400
        assert CentralCode.objects.get().attempts == 1

    def test_code_works_once(self):
        code = code_from_mail()
        assert self._try(code).status_code == 200
        assert self._try(code).status_code == 400

    def test_unknown_ticket(self):
        assert self._try(code_from_mail(), ticket="not-a-ticket").status_code == 400

    def test_too_many_wrong_codes_lock_the_right_one(self):
        code = code_from_mail()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            assert self._try(wrong).status_code == 400
        assert self._try(code).status_code == 429

    def test_code_of_one_address_does_not_open_another(self):
        code = code_from_mail()
        other = self.central("post", START, {"email": "nobody@example.com"}).data
        assert self._try(code, ticket=other["ticket"]).status_code == 400
