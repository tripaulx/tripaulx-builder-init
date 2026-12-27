"""Push: registered per session, gone with it, a signal like the e-mail."""

from django.test import override_settings

from tests.native.helpers import INSTALL, OTHER_INSTALL, app_headers
from tripaulx.accounts.services import sessions
from tripaulx.accounts.services.sessions.client import mark, native_client
from tripaulx.accounts.services.tokens import refresh_for
from tripaulx.notifications.models import PushDevice
from tripaulx.notifications.services.push import PushResult

from .helpers import DEVICE, PUSH, TOKEN, FakeProvider, NotificationTestCase


class PushTests(NotificationTestCase):
    def app(self, user=None, installation=INSTALL):
        """Return an app client signed in natively as ``user``."""
        from django.test import RequestFactory

        headers = app_headers(installation)
        request = RequestFactory().post("/", **headers)
        mark(request, native_client(request))
        access = refresh_for(user or self.user, request=request).access_token
        client = self.anon_api_client()
        client.credentials(**headers, HTTP_AUTHORIZATION=f"Bearer {access}")
        client.sid = access["sid"]
        return client

    def register(self, client, token=TOKEN, **extra):
        return client.put(DEVICE, {"token": token, **extra}, format="json")

    def test_a_message_reaches_every_signed_in_phone_as_a_signal(self):
        assert self.register(self.app()).status_code == 204
        self.register(self.app(installation=OTHER_INSTALL), "other-token")
        note = self.notify("message", "Jane wrote", body="Secret", url="/chat/1")
        assert {token for token, _ in FakeProvider.sent} == {TOKEN, "other-token"}
        message = FakeProvider.sent[0][1]
        assert (message.title, message.body) == ("New message", "")
        assert message.badge == 1
        assert message.payload() == {
            "notification_id": str(note.pk),
            "kind": "message",
            "url": "/chat/1",
        }
        assert "New message" not in repr(message)

    def test_a_new_token_replaces_the_old_one(self):
        client = self.app()
        self.register(client)
        self.register(client, "renewed", environment="sandbox")
        device = PushDevice.objects.get()
        assert (device.token, device.environment) == ("renewed", "sandbox")

    def test_the_next_account_on_the_phone_takes_the_token(self):
        other = self.make_user("bea@example.com")
        self.register(self.app())
        self.register(self.app(other))
        self.notify("message", "For Ana")
        assert FakeProvider.sent == []

    def test_signing_out_or_asking_stops_the_messages(self):
        client = self.app()
        self.register(client)
        assert client.delete(DEVICE).status_code == 204
        assert not PushDevice.objects.exists()
        self.register(client)
        sessions.revoke_one(self.user, client.sid)
        assert not PushDevice.all_objects.exists()

    def test_a_dead_token_is_forgotten_and_a_failure_is_not(self):
        self.register(self.app())
        FakeProvider.answer = OSError("boom")
        self.notify("message", "One")
        assert PushDevice.objects.exists()
        FakeProvider.answer = PushResult.GONE
        self.notify("message", "Two")
        assert not PushDevice.all_objects.exists()

    def test_only_native_sessions_with_a_real_token_register(self):
        web = self.api_client(self.user)
        web.credentials(**web._credentials, **app_headers())
        refused = self.register(web)
        assert refused.status_code == 400
        assert refused.json()["code"] == "session_required"
        assert self.register(self.app(), "../../x y").status_code == 400
        assert self.app().put(DEVICE, {}, HTTP_ORIGIN="https://a").status_code == 403

    def test_the_route_is_off_with_the_native_api(self):
        client = self.app()
        with override_settings(TRIPAULX={**PUSH, "NATIVE_API_ENABLED": False}):
            assert self.register(client).status_code == 404
