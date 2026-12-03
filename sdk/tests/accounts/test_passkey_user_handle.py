"""An assertion's ``userHandle`` must be the account's handle, new or legacy."""

import json
from types import SimpleNamespace
from unittest import mock

import pytest
from webauthn.helpers import bytes_to_base64url

from tripaulx.accounts.services.errors import PasskeyError
from tripaulx.accounts.services.passkeys import check_assertion, handles

from .helpers import AccountsTestCase, make_passkey

WEBAUTHN = (
    "tripaulx.accounts.services.passkeys.assertions.verify_authentication_response"
)
CRED = "Y3JlZC1h"


class UserHandleTests(AccountsTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.verified_user()
        self.other = self.verified_user("other@example.com")
        make_passkey(self.user, CRED)

    def _check(self, user_handle=None):
        response = {} if user_handle is None else {"userHandle": user_handle}
        credential = json.dumps({"id": CRED, "response": response})
        verified = SimpleNamespace(new_sign_count=1)
        with mock.patch(WEBAUTHN, return_value=verified):
            return check_assertion(
                credential, challenge="Y2hhbA", rp_id="sdk.test", origins=["x"]
            )

    def test_the_legacy_primary_key_handle_still_works(self):
        legacy = bytes_to_base64url(str(self.user.pk).encode())
        assert self._check(legacy).user == self.user

    def test_the_new_handle_works(self):
        assert self._check(handles.handle_for(self.user)).user == self.user

    def test_no_handle_in_the_answer_is_accepted(self):
        assert self._check().user == self.user
        assert self._check("").user == self.user

    def test_a_foreign_handle_is_refused(self):
        foreign = bytes_to_base64url(str(self.other.pk).encode())
        with pytest.raises(PasskeyError):
            self._check(foreign)
        with pytest.raises(PasskeyError):
            self._check(handles.handle_for(self.other))

    def test_a_malformed_handle_is_refused(self):
        with pytest.raises(PasskeyError):
            self._check("***")
