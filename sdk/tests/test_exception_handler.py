"""The SDK exception handler, without a request."""

from django.core.signals import got_request_exception
from django.test import override_settings
from rest_framework import exceptions

from tripaulx.accounts.services.errors import LoginError
from tripaulx.central.services.errors import CentralLocked
from tripaulx.core.api import exception_handler
from tripaulx.core.api.envelope import validation_body


def test_a_service_error_in_any_view_gets_its_envelope():
    resp = exception_handler(LoginError("Nope.", code="ticket_expired"), {})
    assert resp.status_code == 400
    assert resp.data == {"detail": "Nope.", "code": "ticket_expired"}


def test_a_lockout_sends_retry_after():
    resp = exception_handler(CentralLocked("Wait.", retry_after=30), {})
    assert resp.status_code == 429
    assert resp.data["retry_after"] == 30 and resp["Retry-After"] == "30"


def test_a_list_body_becomes_non_field_errors():
    body = validation_body(["Something is off."])
    assert body["detail"] == "Something is off."
    assert body["non_field_errors"] == ["Something is off."]
    assert body["fields"] == {"non_field_errors": ["Something is off."]}


def test_nested_messages_are_found():
    body = validation_body({"profile": {"phone": ["Bad phone."]}})
    assert body["detail"] == "Bad phone." and body["code"] == "invalid"


def test_an_existing_code_is_kept():
    exc = exceptions.AuthenticationFailed({"detail": "x", "code": "token_not_valid"})
    assert exception_handler(exc, {}).data["code"] == "token_not_valid"


@override_settings(DEBUG=False)
def test_an_unexpected_error_answers_server_error_and_is_signalled():
    seen = []

    def receiver(**kwargs):
        seen.append(kwargs)

    got_request_exception.connect(receiver)
    try:
        resp = exception_handler(RuntimeError("secret detail"), {"request": None})
    finally:
        got_request_exception.disconnect(receiver)
    assert resp.status_code == 500
    assert resp.data["code"] == "server_error"
    assert "secret" not in str(resp.data)
    assert len(seen) == 1


@override_settings(DEBUG=True)
def test_with_debug_on_the_error_propagates():
    assert exception_handler(RuntimeError("boom"), {"request": None}) is None
