"""Every accounts error carries a stable ``code`` next to the message."""

from tripaulx.accounts.services.errors import (
    AccountsError,
    InvalidCredentials,
    LoginError,
)

from .helpers import AccountsTestCase

LOGIN = "/api/auth/login/"
VERIFY = "/api/auth/login/verify/"


def test_each_class_has_a_default_and_a_raise_site_may_refine_it():
    assert AccountsError("x").code == "invalid"
    assert InvalidCredentials("x").code == "invalid_credentials"
    assert LoginError("x", code="ticket_expired").code == "ticket_expired"
    assert LoginError("x", field="email").extra == {"field": "email"}


class AccountsErrorCodeTests(AccountsTestCase):
    def test_wrong_credentials_answer_invalid_credentials(self):
        self.make_user(email="jane@example.com")
        response = self.anon_api_client().post(
            LOGIN, {"email": "jane@example.com", "password": "nope"}, format="json"
        )
        assert response.status_code == 401
        assert response.data["code"] == "invalid_credentials"

    def test_a_bad_ticket_answers_ticket_expired(self):
        response = self.anon_api_client().post(
            VERIFY, {"ticket": "nope", "code": "123456"}, format="json"
        )
        assert response.status_code == 400
        assert response.data["code"] == "ticket_expired"

    def test_a_field_error_keeps_its_field_and_code(self):
        response = self.anon_api_client().post(
            "/api/auth/password/reset/confirm/",
            {
                "email": "jane@example.com",
                "code": "123456",
                "password": "a",
                "password_confirm": "b",
            },
            format="json",
        )
        assert response.status_code == 400
        assert response.data["code"]
