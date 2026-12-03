"""Registration uses a random user handle per account, never the primary key."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.test import RequestFactory
from django_tenants.utils import schema_context
import pytest
from webauthn import base64url_to_bytes

from tripaulx.accounts.models import PasskeyHandle
from tripaulx.accounts.services import passkeys
from tripaulx.accounts.services.errors import PasskeyError
from tripaulx.accounts.services.passkeys import handles

from .helpers import AccountsTestCase

VERIFY = "tripaulx.accounts.services.passkeys.ceremonies.verify_registration_response"


class PasskeyHandleTests(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.verified_user()
        self.request = RequestFactory().post("/", HTTP_HOST="sdk.test")

    def _public_twin(self):
        """Create an account of the public schema with the same primary key."""
        return get_user_model().objects.create_user(
            email="staff@example.com", password="x", id=self.user.pk
        )

    def test_registration_user_id_is_the_random_handle(self):
        options = passkeys.registration_options(self.user, self.request)
        user_id = base64url_to_bytes(options["user"]["id"])
        assert user_id != str(self.user.pk).encode()
        assert len(user_id) == 32
        assert options["user"]["id"] == PasskeyHandle.objects.get(user=self.user).handle

    def test_the_handle_is_stable(self):
        first = handles.handle_for(self.user)
        assert handles.handle_for(self.user) == first
        assert PasskeyHandle.objects.filter(user=self.user).count() == 1

    def test_same_pk_in_two_schemas_gets_two_handles(self):
        here = passkeys.registration_options(self.user, self.request)["user"]["id"]
        with schema_context("public"):
            twin = self._public_twin()
            there = passkeys.registration_options(twin, self.request)["user"]["id"]
        assert here != there

    def test_registration_challenges_of_two_schemas_do_not_collide(self):
        mine = passkeys.registration_options(self.user, self.request)["challenge"]
        with schema_context("public"):
            passkeys.registration_options(self._public_twin(), self.request)
        with mock.patch(VERIFY, side_effect=ValueError("stop")) as checked:
            with pytest.raises(PasskeyError):
                passkeys.verify_registration(
                    self.user, "{}", "Key", request=self.request
                )
        expected = checked.call_args.kwargs["expected_challenge"]
        assert expected == base64url_to_bytes(mine)
