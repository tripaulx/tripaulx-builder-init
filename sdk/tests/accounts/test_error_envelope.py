"""Every error answer carries a stable ``code`` (the SDK exception handler)."""

from django.core.cache import cache
from django.utils import timezone

from tripaulx.vault.pii.network import ip_key

from .helpers import LOGIN, ME, REFRESH, AccountsTestCase

CLIENT = ip_key("127.0.0.1")


class ErrorEnvelopeTests(AccountsTestCase):
    def test_validation_keeps_the_fields_and_adds_code_detail_and_fields(self):
        resp = self.anon_api_client().post(LOGIN, {}, format="json")
        assert resp.status_code == 400
        assert resp.data["code"] == "invalid"
        assert resp.data["email"] == resp.data["fields"]["email"]
        assert set(resp.data["fields"]) == {"email", "password"}
        assert resp.data["detail"] == resp.data["fields"]["email"][0]

    def test_a_field_named_code_only_lives_in_fields(self):
        body = {"email": "jane@example.com"}
        resp = self.anon_api_client().post("/api/auth/email/verify/", body)
        assert resp.status_code == 400
        assert resp.data["code"] == "invalid"
        assert resp.data["fields"]["code"]
        assert isinstance(resp.data["fields"]["code"], list)

    def test_no_bearer_answers_not_authenticated(self):
        resp = self.anon_api_client().get(ME)
        assert resp.status_code == 401
        assert resp.data["code"] == "not_authenticated"

    def test_a_bad_bearer_keeps_the_simplejwt_code(self):
        client = self.anon_api_client()
        client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
        resp = client.get(ME)
        assert resp.status_code == 401
        assert resp.data["code"] == "token_not_valid"

    def test_permission_refusal_answers_permission_denied(self):
        resp = self.api_client(self.make_user()).get("/api/workspace/members/")
        assert resp.status_code == 403
        assert resp.data["code"] == "permission_denied"

    def test_wrong_method_answers_method_not_allowed(self):
        resp = self.anon_api_client().get(LOGIN)
        assert resp.status_code == 405
        assert resp.data["code"] == "method_not_allowed"

    def test_an_http404_answers_not_found(self):
        off = {"BASE_DOMAIN": "sdk.test", "CENTRAL_LOGIN_ENABLED": False}
        with self.settings(TRIPAULX=off):
            resp = self.anon_api_client().post("/api/auth/enter/", {})
        assert resp.status_code == 404
        assert resp.data["code"] == "not_found"

    def test_a_throttle_answers_throttled_with_retry_after(self):
        now = timezone.now().timestamp()
        cache.set(f"throttle_auth_refresh_{CLIENT}", [now] * 60, 3600)
        resp = self.anon_api_client().post(REFRESH, {"refresh": "x"}, format="json")
        assert resp.status_code == 429
        assert resp.data["code"] == "throttled"
        assert 0 < resp.data["retry_after"] <= 60
        assert resp["Retry-After"]
