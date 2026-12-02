"""Stable error codes, lockout timing and the role in the workspace list."""

from django.contrib.auth import get_user_model
from django.test import override_settings

from tests.accounts.helpers import PASSWORD

from .helpers import CODE, START, WORKSPACES, CentralTestCase

TRIPAULX = {"BASE_DOMAIN": "sdk.test", "APP_NAME": "Acme"}


class CentralErrorCodeTests(CentralTestCase):
    def test_a_missing_session_answers_session_expired(self):
        response = self.central("get", WORKSPACES, session="nope")
        assert response.status_code == 401
        assert response.data["code"] == "session_expired"

    def test_a_wrong_code_answers_invalid_code(self):
        ticket = self.central("post", START, {"email": "x@example.com"}).data
        response = self.central(
            "post", CODE, {"ticket": ticket["ticket"], "code": "000000"}
        )
        assert response.status_code == 400
        assert response.data["code"] == "invalid_code"

    def test_a_locked_workspace_answers_password_required(self):
        response = self.entry_pass(self.prove()["session"])
        assert response.status_code == 403
        assert response.data["code"] == "password_required"
        assert response.data["password_required"] is True

    def test_a_wrong_password_answers_invalid_password(self):
        response = self.unlock(self.prove()["session"], "wrong-password")
        assert response.status_code == 401
        assert response.data["code"] == "invalid_password"

    def test_the_lockout_says_how_long_to_wait(self):
        session = self.prove()["session"]
        with override_settings(
            TRIPAULX={
                **TRIPAULX,
                "CENTRAL_PASSWORD_MAX_FAILURES": 2,
                "CENTRAL_PASSWORD_WINDOW_SECONDS": 600,
            }
        ):
            for _ in range(2):
                self.unlock(session, "wrong-password")
            response = self.unlock(session, PASSWORD)
        assert response.status_code == 429
        assert response.data["code"] == "locked"
        assert 590 <= response.data["retry_after"] <= 600
        assert response["Retry-After"] == str(response.data["retry_after"])

    def test_too_many_codes_of_an_address_say_how_long_to_wait(self):
        options = {**TRIPAULX, "CENTRAL_CODE_RESEND_COOLDOWN": 0}
        with override_settings(
            TRIPAULX={**options, "CENTRAL_CODES_PER_EMAIL_PER_HOUR": 1}
        ):
            self.central("post", START, {"email": "a@example.com"})
            response = self.central("post", START, {"email": "a@example.com"})
        assert response.status_code == 429
        assert response.data["code"] == "too_many_codes"
        assert 3590 <= response.data["retry_after"] <= 3600

    def test_too_many_codes_say_how_long_to_wait(self):
        with override_settings(
            TRIPAULX={**TRIPAULX, "CENTRAL_STARTS_PER_IP_PER_HOUR": 1}
        ):
            self.central("post", START, {"email": "a@example.com"})
            response = self.central("post", START, {"email": "b@example.com"})
        assert response.status_code == 429
        assert response.data["code"] == "too_many_codes"
        assert 0 < response.data["retry_after"] <= 3600
        assert response["Retry-After"]

    def test_the_list_carries_the_role_of_the_account(self):
        get_user_model().objects.filter(pk=self.user.pk).update(role="admin")
        listed = self.prove()["workspaces"]
        assert [item["role"] for item in listed] == ["admin"]
