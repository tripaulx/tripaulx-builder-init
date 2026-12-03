"""Steps 1 and 2: the e-mail and the code that proves it."""

from __future__ import annotations

from typing import Any

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from ...models import CentralSession
from ...services import challenge, devices, flow, sessions
from .. import openapi
from ..serializers import CentralCodeSerializer, DeviceSerializer, StartSerializer
from .base import CentralAPIView


def opened(request: Request, session: CentralSession, token: str) -> dict[str, Any]:
    """Body of a just-opened central session."""
    return {
        "session": token,
        "expires_in": sessions.seconds_left(session),
        "workspaces": flow.workspaces(request, session),
    }


def respond(request: Request, body: dict[str, Any]) -> Response:
    """Answer with ``body``; the session and device tokens may go in cookies."""
    response = Response(body)
    sessions.attach(request, response, body)
    devices.attach(request, response, body)
    return response


class StartView(CentralAPIView):
    """Ask for a code. Every valid address gets the same answer.

    The answer never tells whether the address has a workspace: it always
    carries a ``ticket`` for the next step. The one exception is a valid
    ``device_token`` of that address (a browser trusted before): the code is
    skipped and the answer already is the central session.
    """

    throttle_scope = "central_start"
    serializer_class = StartSerializer

    @openapi.START
    def post(self, request: Request) -> Response:
        """Open the challenge, or the session of a trusted browser."""
        data = self.validated(StartSerializer)
        device_token = ""
        if not data["require_code"]:
            device_token = devices.from_request(request, data["device_token"])
        started = flow.start(request, data["email"], device_token)
        if not isinstance(started, challenge.Started):
            body = {**opened(request, *started), "trusted_device": True}
            return respond(request, body)
        return Response(
            {
                "ticket": started.ticket,
                "expires_in": started.expires_in,
                "resend_in": started.resend_in,
            }
        )


class CodeView(CentralAPIView):
    """Check the code. Answers with the central session and its workspaces.

    ``session`` goes back in the ``X-Central-Session`` header of the next
    steps. It opens no workspace by itself. ``trust_device`` also returns a
    ``device_token`` that skips the code on this browser next time (in
    cookie mode the token goes in its HttpOnly cookie, not in the body).
    """

    throttle_scope = "central_code"
    serializer_class = CentralCodeSerializer

    @openapi.CODE
    def post(self, request: Request) -> Response:
        """Prove the e-mail."""
        data = self.validated(CentralCodeSerializer)
        session, token = flow.prove(request, data["ticket"], data["code"])
        body = opened(request, session, token)
        if data["trust_device"]:
            device_token = devices.trust(request, session.email_index)
            if device_token is not None:
                body["device_token"] = device_token
                body["device_token_max_age"] = devices.max_age()
        return respond(request, body)


class ForgetDeviceView(CentralAPIView):
    """Stop trusting a browser: the code is asked again next time."""

    throttle_scope = "central_read"
    serializer_class = DeviceSerializer

    @openapi.FORGET_DEVICE
    def post(self, request: Request) -> Response:
        """Forget the device; the answer is the same for an unknown token."""
        given = self.validated(DeviceSerializer)["device_token"]
        devices.forget(devices.from_request(request, given))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        devices.detach(response, request)
        return response
