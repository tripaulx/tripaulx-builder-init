"""App attestation of native sign-ins: off, report and enforce."""

from tests.accounts.helpers import PASSWORD, code_from_mail
from tripaulx.accounts.models import AuthSession
from tripaulx.accounts.signals import attestation_failed

from .attest_helpers import APP_ID, FakeDevice, evidence
from .helpers import COOKIES, LOGIN, OTHER_INSTALL, N, NativeTestCase

CHALLENGE = f"{N}attest/challenge/"
KEY = f"{N}attest/key/"
APPS = {**COOKIES, "MOBILE_APPS": {"ios": [APP_ID]}}
REPORT = {**APPS, "ATTESTATION_MODE": "report"}
ENFORCE = {**APPS, "ATTESTATION_MODE": "enforce"}


class Broken:
    """A verifier that raises (it must fail closed)."""

    def verify(self, evidence, *, client):
        raise RuntimeError("down")


class AttestationTestCase(NativeTestCase):
    tripaulx = ENFORCE

    def setUp(self):
        super().setUp()
        self.device = FakeDevice()
        self.seen = []
        attestation_failed.connect(self._seen)
        self.addCleanup(attestation_failed.disconnect, self._seen)

    def _seen(self, sender, **kwargs):
        self.seen.append(kwargs)

    def challenge(self, installation=None):
        app = self.app(installation) if installation else self.app()
        resp = app.post(CHALLENGE, {}, format="json")
        assert resp.status_code == 200, resp.data
        return resp.data["challenge"]

    def register(self, installation=None):
        challenge = self.challenge(installation)
        body = {
            "challenge": challenge,
            "key_id": self.device.key_id,
            "attestation": self.device.attestation(challenge),
        }
        app = self.app(installation) if installation else self.app()
        with self.device.trusting():
            return app.post(KEY, body, format="json")

    def signed_in(self, header=""):
        extra = {"HTTP_X_ATTESTATION": header} if header else {}
        return self.sign_in(self.app(**extra))

    def attempt(self, header=""):
        """Sign in and return the answer of the step that opens the session."""
        extra = {"HTTP_X_ATTESTATION": header} if header else {}
        app = self.app(**extra)
        body = {"email": self.user.email, "password": PASSWORD}
        ticket = app.post(LOGIN, body, format="json").data["ticket"]
        step = {"ticket": ticket, "code": code_from_mail()}
        return app.post(f"{N}login/verify/", step, format="json")


class AttestationOffTests(AttestationTestCase):
    tripaulx = APPS

    def test_off_reads_nothing_and_hides_the_routes(self):
        assert self.app().post(CHALLENGE, {}, format="json").status_code == 404
        session = self.signed_in()["session"]["id"]
        assert AuthSession.objects.get(pk=session).attestation == ""
        assert self.seen == []


class AttestationReportTests(AttestationTestCase):
    tripaulx = REPORT

    def test_report_records_and_signals_but_lets_in(self):
        session = self.signed_in()["session"]["id"]
        assert AuthSession.objects.get(pk=session).attestation == "missing"
        assert self.seen[0]["reason"] == "missing"
        assert self.seen[0]["enforced"] is False


class AttestationEnforceTests(AttestationTestCase):
    def test_a_registered_key_signs_the_sign_in(self):
        assert self.register().status_code == 201
        header = self.device.evidence(self.challenge())
        session = self.signed_in(header)["session"]["id"]
        assert AuthSession.objects.get(pk=session).attestation == "passed"

    def test_no_evidence_or_a_spent_challenge_is_refused(self):
        self.register()
        missing = self.attempt()
        assert missing.status_code == 403
        assert missing.data["code"] == "attestation_required"
        header = self.device.evidence(self.challenge())
        assert self.attempt(header).status_code == 200
        again = self.attempt(header)
        assert again.status_code == 403 and again.data["code"] == "attestation_failed"

    def test_a_challenge_of_another_installation_is_refused(self):
        self.register()
        header = self.device.evidence(self.challenge(OTHER_INSTALL))
        assert self.attempt(header).data["code"] == "attestation_failed"

    def test_a_key_belongs_to_the_installation_that_registered_it(self):
        assert self.register().status_code == 201
        assert self.register().status_code == 201  # the same app retried
        taken = self.register(OTHER_INSTALL)
        assert taken.status_code == 403 and taken.data["code"] == "attestation_failed"

    def test_a_forged_attestation_is_refused(self):
        challenge = self.challenge()
        body = {
            "challenge": challenge,
            "key_id": self.device.key_id,
            "attestation": self.device.attestation(challenge),
        }
        resp = self.app().post(KEY, body, format="json")  # the real Apple root
        assert resp.status_code == 403

    def test_a_broken_verifier_fails_closed(self):
        verifiers = {"ios": f"{__name__}.Broken"}
        with self.settings(TRIPAULX={**ENFORCE, "ATTESTATION_VERIFIERS": verifiers}):
            resp = self.attempt(evidence(self.challenge(), token="x"))
        assert resp.status_code == 403 and resp.data["code"] == "attestation_failed"
        assert self.seen[-1]["reason"] == "error"
