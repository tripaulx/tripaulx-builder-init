"""Sessions bound to a device key: every refresh is signed by the device."""

import base64
import time

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from tests.accounts.helpers import PASSWORD, code_from_mail
from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.services.sessions.device_keys import message
from tripaulx.accounts.signals import device_proof_failed

from .helpers import COOKIES, LOGIN, REFRESH, NativeTestCase


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


class DeviceKeyTests(NativeTestCase):
    def setUp(self):
        super().setUp()
        self.key = ec.generate_private_key(ec.SECP256R1())
        spki = self.key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.header = f"es256:{b64url(spki)}"

    def bound(self, header=None):
        app = self.app(HTTP_X_DEVICE_KEY=header or self.header)
        return self.sign_in(app)

    def proof(self, refresh, seconds=None, key=None):
        stamp = int(time.time()) if seconds is None else seconds
        signed = (key or self.key).sign(
            message(refresh, stamp), ec.ECDSA(hashes.SHA256())
        )
        return f"{stamp}.{b64url(signed)}"

    def refresh(self, refresh, proof=""):
        extra = {"HTTP_X_DEVICE_PROOF": proof} if proof else {}
        return self.app(**extra).post(REFRESH, {"refresh": refresh}, format="json")

    def test_a_signed_refresh_rotates(self):
        data = self.bound()
        row = AuthSession.objects.get(pk=data["session"]["id"])
        assert row.device_key.startswith("es256:")
        done = self.refresh(data["refresh"], self.proof(data["refresh"]))
        assert done.status_code == 200, done.data
        again = self.refresh(done.data["refresh"], self.proof(done.data["refresh"]))
        assert again.status_code == 200

    def test_a_refresh_off_the_device_changes_nothing(self):
        seen = []

        def receiver(sender, **kwargs):
            seen.append(kwargs)

        device_proof_failed.connect(receiver)
        self.addCleanup(device_proof_failed.disconnect, receiver)
        data = self.bound()
        bare = self.refresh(data["refresh"])
        assert bare.status_code == 401 and bare.data["code"] == "device_proof_required"
        stranger = ec.generate_private_key(ec.SECP256R1())
        forged = self.refresh(
            data["refresh"], self.proof(data["refresh"], key=stranger)
        )
        assert forged.data["code"] == "device_proof_invalid"
        stale = self.proof(data["refresh"], seconds=int(time.time()) - 3600)
        assert (
            self.refresh(data["refresh"], stale).data["code"] == "device_proof_invalid"
        )
        # The app that holds the key goes on with the same token.
        ok = self.refresh(data["refresh"], self.proof(data["refresh"]))
        assert ok.status_code == 200
        assert [item["reason"] for item in seen] == ["missing", "invalid", "stale"]

    def test_a_proof_of_another_token_is_refused(self):
        data = self.bound()
        other = self.proof("another-refresh-token")
        assert (
            self.refresh(data["refresh"], other).data["code"] == "device_proof_invalid"
        )

    def test_the_raw_ios_point_is_accepted(self):
        point = self.key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        data = self.bound(f"es256:{b64url(point)}")
        row = AuthSession.objects.get(pk=data["session"]["id"])
        assert row.device_key == self.header
        assert (
            self.refresh(data["refresh"], self.proof(data["refresh"])).status_code
            == 200
        )

    def test_a_malformed_key_is_refused_before_anything(self):
        body = {"email": self.user.email, "password": "x"}
        for header in ("es256:bm9wZQ", "rsa:abc", "appattest:short"):
            app = self.app(HTTP_X_DEVICE_KEY=header)
            resp = app.post(LOGIN, body, format="json")
            assert resp.status_code == 400 and resp.data["code"] == "device_key_invalid"

    def test_without_a_key_nothing_changes(self):
        data = self.sign_in()
        assert AuthSession.objects.get(pk=data["session"]["id"]).device_key == ""
        assert self.refresh(data["refresh"]).status_code == 200


class RequiredDeviceKeyTests(NativeTestCase):
    tripaulx = {**COOKIES, "NATIVE_DEVICE_KEY": "required"}

    def test_a_sign_in_without_a_key_is_refused(self):
        app = self.app()
        body = {"email": self.user.email, "password": PASSWORD}
        ticket = app.post(LOGIN, body, format="json").data["ticket"]
        step = {"ticket": ticket, "code": code_from_mail()}
        resp = app.post(f"{LOGIN}verify/", step, format="json")
        assert resp.status_code == 400 and resp.data["code"] == "device_key_required"
