"""The user's personal data is encrypted, yet login and the API still work."""

from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
import pytest

from tripaulx.vault.pii import index
from tripaulx.vault.pii.crypto import is_ciphertext

from .helpers import ME, PASSWORD, AccountsTestCase, code_from_mail

RESET = "/api/auth/password/reset/"
CONFIRM = "/api/auth/password/reset/confirm/"
REGISTER = "/api/auth/register/"
TAX = {
    "APP_NAME": "Acme",
    "BASE_DOMAIN": "sdk.test",
    "REGISTRATION_ENABLED": True,
    "REGISTRATION_FIELDS": ("tax_id", "display_name", "birth_date"),
}


def raw_email(user):
    with connection.cursor() as cursor:
        table = get_user_model()._meta.db_table
        cursor.execute(f"SELECT email FROM {table} WHERE id = %s", [user.pk])
        return cursor.fetchone()[0]


class UserPersonalDataTests(AccountsTestCase):
    def test_login_with_another_case_of_the_e_mail(self):
        user = self.verified_user("Jane@Example.com")
        assert is_ciphertext(raw_email(user))
        assert authenticate(username="jane@EXAMPLE.com", password=PASSWORD) == user
        resp = self.anon_api_client().post(
            "/api/auth/login/",
            {"email": "JANE@example.com", "password": PASSWORD},
            format="json",
        )
        assert resp.status_code == 200 and resp.data["mfa_required"] is True

    def test_me_returns_clear_values(self):
        user = self.verified_user(first_name="Jane", last_name="Doe")
        data = self.api_client(user).get(ME).data
        assert (data["email"], data["first_name"], data["last_name"]) == (
            "jane@example.com",
            "Jane",
            "Doe",
        )

    def test_e_mail_unique_whatever_the_case(self):
        self.make_user("ana@example.com")
        duplicate = get_user_model()(email="ANA@example.com")
        duplicate.set_password(PASSWORD)
        with pytest.raises(ValidationError) as exc:
            duplicate.full_clean()
        assert "email" in exc.value.message_dict
        with transaction.atomic(), pytest.raises(IntegrityError):
            duplicate.save()

    def test_tax_id_unique(self):
        self.make_user("a@example.com", tax_id="529.982.247-25")
        with transaction.atomic(), pytest.raises(IntegrityError):
            self.make_user("b@example.com", tax_id="52998224725")
        assert get_user_model().objects.get(tax_id="529 982 247 25").email == (
            "a@example.com"
        )

    def test_password_reset_with_another_case(self):
        self.make_user(self.email, password=PASSWORD)
        client = self.anon_api_client()
        assert client.post(RESET, {"email": "JANE@example.com"}).status_code == 200
        body = {
            "email": "Jane@Example.com",
            "code": code_from_mail(),
            "password": "new-strong-password-98",
            "password_confirm": "new-strong-password-98",
        }
        assert client.post(CONFIRM, body, format="json").status_code == 200


class RegistrationPersonalFieldsTests(AccountsTestCase):
    tripaulx = TAX

    def test_registration_profile_fields_are_encrypted_and_unique(self):
        body = {
            "email": "ana@example.com",
            "full_name": "Ana Souza",
            "password": "a-strong-password-31",
            "password_confirm": "a-strong-password-31",
            "tax_id": "529.982.247-25",
            "display_name": "Aninha",
            "birth_date": "1990-05-17",
        }
        client = self.anon_api_client()
        assert client.post(REGISTER, body, format="json").status_code == 201
        user = get_user_model().objects.by_email("ana@example.com").get()
        assert user.display_name == "Aninha" and user.tax_id == "52998224725"
        again = {**body, "email": "bia@example.com"}
        resp = client.post(REGISTER, again, format="json")
        assert resp.status_code == 400 and resp.data["field"] == "tax_id"


@pytest.mark.django_db(transaction=False)
def test_createsuperuser_in_public_uses_the_platform_scope(public_schema, monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "a-strong-password-31")
    call_command("createsuperuser", "--noinput", "--email", "Root@Example.com")
    user = get_user_model().objects.get_by_natural_key("root@example.com")
    assert is_ciphertext(raw_email(user)) and user.email == "Root@example.com"
    assert user.email_index == index.index("root@example.com", "email", "platform")
