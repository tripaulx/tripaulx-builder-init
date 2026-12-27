"""FCM and APNs: what is sent, what the answers mean, the settings check."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.test import override_settings
import jwt
import pytest

from tripaulx.notifications.checks import push_settings
from tripaulx.notifications.services.push import PushMessage, PushResult, apns, fcm

MESSAGE = PushMessage(id="n1", kind="order", title="Order", url="/orders/1", badge=3)
DEVICE = SimpleNamespace(token="device-token", environment="sandbox")
ACCOUNT = json.dumps({"project_id": "acme-app", "private_key": "x"})
PRIVATE = ec.generate_private_key(ec.SECP256R1())
PEM = PRIVATE.private_bytes(
    serialization.Encoding.PEM,
    serialization.PrivateFormat.PKCS8,
    serialization.NoEncryption(),
).decode()
APNS = {
    "APNS_KEY": PEM.replace("\n", "\\n"),
    "APNS_KEY_ID": "KEY1234567",
    "APNS_TEAM_ID": "TEAM123456",
    "APNS_TOPIC": "com.example.app",
}


def answer(status, body=None):
    return SimpleNamespace(status_code=status, json=lambda: body or {})


GONE = {"error": {"details": [{"errorCode": "UNREGISTERED"}]}}


@pytest.mark.parametrize(
    ("response", "result"),
    [
        (answer(200), PushResult.SENT),
        (answer(404, GONE), PushResult.GONE),
        (answer(404, {"error": {"message": "no project"}}), PushResult.FAILED),
        (answer(503), PushResult.FAILED),
    ],
)
@override_settings(TRIPAULX={"FCM_CREDENTIALS": ACCOUNT})
def test_fcm(response, result):
    http = MagicMock()
    http.post.return_value = response
    with patch.object(fcm, "_session", return_value=(http, "acme-app")):
        assert fcm.FcmProvider().send(DEVICE, MESSAGE) is result
    url, body = http.post.call_args.args[0], http.post.call_args.kwargs["json"]
    assert url.endswith("/projects/acme-app/messages:send")
    assert body["message"]["token"] == "device-token"
    assert body["message"]["notification"] == {"title": "Order"}
    assert body["message"]["data"]["url"] == "/orders/1"


@pytest.mark.parametrize(
    ("response", "result"),
    [
        ((200, ""), PushResult.SENT),
        ((410, "Unregistered"), PushResult.GONE),
        ((400, "BadDeviceToken"), PushResult.GONE),
        ((400, "DeviceTokenNotForTopic"), PushResult.FAILED),
        ((500, ""), PushResult.FAILED),
    ],
)
@override_settings(TRIPAULX=APNS)
def test_apns(response, result):
    with patch.object(apns, "_post", return_value=response) as post:
        assert apns.ApnsProvider().send(DEVICE, MESSAGE) is result
    url, headers, body = post.call_args.args
    assert url == "https://api.sandbox.push.apple.com/3/device/device-token"
    assert headers["apns-topic"] == "com.example.app"
    assert body["aps"]["alert"] == {"title": "Order"} and body["aps"]["badge"] == 3
    token = headers["authorization"].removeprefix("bearer ")
    claims = jwt.decode(token, PRIVATE.public_key(), algorithms=["ES256"])
    assert claims["iss"] == "TEAM123456"
    assert jwt.get_unverified_header(token)["kid"] == "KEY1234567"


def test_the_check_reports_what_could_never_send():
    with override_settings(TRIPAULX={}):
        assert push_settings() == []
        assert not fcm.FcmProvider().configured()
    with override_settings(TRIPAULX={**APNS, "FCM_CREDENTIALS": ACCOUNT}):
        assert push_settings() == []
    wrong = {"APNS_KEY": PEM, "FCM_CREDENTIALS": "{}"}
    with override_settings(TRIPAULX=wrong):
        found = push_settings()
        assert not apns.ApnsProvider().configured()
    assert [item.id for item in found] == ["tripaulx.E009"] * 2
    assert "APNS_TOPIC" in found[1].msg
