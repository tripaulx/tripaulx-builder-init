"""Personal ciphertexts are bound to their column; look-alikes are clear text."""

from django.contrib.auth import get_user_model
from django.db import connection
import pytest

from tests.migration_helpers import update_raw
from tests.pii_helpers import raw_value
from tests.project.sample.models import Contact
from tripaulx.core.testing import TenantTestCase
from tripaulx.vault.pii.crypto import is_ciphertext
from tripaulx.vault.pii.migration_ops import count_pending, encrypt_rows
from tripaulx.vault.services import VaultError, cipher

LOOKALIKE = "tv1.x@example.com"


class LookalikeTests(TenantTestCase):
    def test_a_value_shaped_like_a_prefix_is_encrypted_and_read_back(self):
        user = self.make_user(LOOKALIKE, first_name="tv1.1.Ana", last_name="tv2.")
        model = get_user_model()
        for column in ("email", "first_name", "last_name"):
            assert is_ciphertext(raw_value(model, user.pk, column))
        again = model.objects.get(pk=user.pk)
        assert (again.email, again.first_name) == (LOOKALIKE, "tv1.1.Ana")
        assert model.objects.get(email=LOOKALIKE).pk == user.pk

    def test_a_legacy_clear_look_alike_is_read_and_backfilled(self):
        user = self.make_user("ana@example.com")
        model = get_user_model()
        update_raw(model, user.pk, email=LOOKALIKE, email_index="")
        assert model.objects.get(pk=user.pk).email == LOOKALIKE
        assert count_pending(model)["clear"] == 1
        assert encrypt_rows(model, self.tenant.schema_name) == 1
        assert is_ciphertext(raw_value(model, user.pk, "email"))
        assert model.objects.get(email=LOOKALIKE).pk == user.pk


class BindingTests(TenantTestCase):
    def test_a_ciphertext_copied_to_another_column_does_not_decrypt(self):
        user = self.make_user("ana@example.com", first_name="Ana")
        model = get_user_model()
        update_raw(model, user.pk, last_name=raw_value(model, user.pk, "email"))
        with pytest.raises(VaultError):
            model.objects.get(pk=user.pk)

    def test_a_ciphertext_copied_to_another_row_still_decrypts(self):
        ana = self.make_user("ana@example.com", first_name="Ana")
        bob = self.make_user("bob@example.com", first_name="Bob")
        model = get_user_model()
        update_raw(model, bob.pk, first_name=raw_value(model, ana.pk, "first_name"))
        assert model.objects.get(pk=bob.pk).first_name == "Ana"

    def test_a_workspace_secret_planted_in_a_personal_column_is_refused(self):
        contact = Contact.objects.create(document="12.345.678/0001-90")
        secret = raw_value(Contact, contact.pk, "document")
        assert secret.startswith(f"{cipher.PREFIX}.")
        user = self.make_user("ana@example.com")
        update_raw(get_user_model(), user.pk, display_name=secret)
        with pytest.raises(VaultError):
            get_user_model().objects.get(pk=user.pk)

    def test_the_context_is_part_of_the_associated_data(self):
        token = cipher.encrypt("x", context="a|b")
        assert cipher.is_bound(token) and not cipher.is_bound(cipher.encrypt("x"))
        assert cipher.decrypt(token, context="a|b") == "x"
        for wrong in ({"context": "a|c"}, {}):
            with pytest.raises(VaultError):
                cipher.decrypt(token, **wrong)
        with pytest.raises(VaultError):
            cipher.decrypt(cipher.encrypt("x"), context="a|b")
        assert connection.schema_name == self.tenant.schema_name
