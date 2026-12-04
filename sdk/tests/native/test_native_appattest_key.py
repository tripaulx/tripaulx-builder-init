"""An App Attest key as the device key: each refresh carries an assertion."""

import base64
import time

from tests.accounts.helpers import PASSWORD, code_from_mail
from tripaulx.accounts.models import AttestedKey, AuthSession
from tripaulx.accounts.services.sessions.device_keys import message

from .helpers import REFRESH
from .test_native_attestation import REPORT, AttestationTestCase


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


class AppAttestDeviceKeyTests(AttestationTestCase):
    tripaulx = REPORT

    def proof(self, refresh, counter=None):
        stamp = int(time.time())
        signed = self.device.assertion(message(refresh, stamp), counter)
        return f"{stamp}.{b64url(signed)}"

    def refresh(self, refresh, proof):
        app = self.app(HTTP_X_DEVICE_PROOF=proof)
        return app.post(REFRESH, {"refresh": refresh}, format="json")

    def test_the_attested_key_signs_every_refresh(self):
        assert self.register().status_code == 201
        header = self.device.evidence(self.challenge())
        app = self.app(
            HTTP_X_ATTESTATION=header,
            HTTP_X_DEVICE_KEY=f"appattest:{self.device.key_id}",
        )
        data = self.sign_in(app)
        row = AuthSession.objects.get(pk=data["session"]["id"])
        assert row.device_key.startswith("appattest:")
        assert row.attestation == "passed"
        done = self.refresh(data["refresh"], self.proof(data["refresh"]))
        assert done.status_code == 200, done.data
        # A replayed assertion (the counter did not grow) is refused.
        token = done.data["refresh"]
        stale = self.proof(token, counter=self.device.counter)
        assert self.refresh(token, stale).data["code"] == "device_proof_invalid"
        assert AttestedKey.objects.get().counter == self.device.counter

    def test_a_key_that_was_never_registered_is_refused(self):
        app = self.app(HTTP_X_DEVICE_KEY=f"appattest:{self.device.key_id}")
        body = {"email": self.user.email, "password": PASSWORD}
        ticket = app.post("/api/native/v1/auth/login/", body, format="json")
        step = {"ticket": ticket.data["ticket"], "code": code_from_mail()}
        resp = app.post("/api/native/v1/auth/login/verify/", step, format="json")
        assert resp.status_code == 400 and resp.data["code"] == "device_key_invalid"
