"""Native attestation routes: a challenge, and registering an App Attest key.

Both answer 404 while ``ATTESTATION_MODE`` is ``off``. The challenge goes
into the evidence of the next sign-in (``X-Attestation``) or into the key
registration; it is single use and bound to this installation.
"""

from __future__ import annotations

from django.http import Http404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.core.throttling import ScopedRateThrottle

from ...services import attestation, sessions
from ...services.attestation.apple import AppAttestError, register
from ...services.attestation.errors import AttestationFailed
from ..openapi import errors
from ..serializers.attestation import (
    AttestChallengeResponse,
    AttestKeyResponse,
    AttestKeySerializer,
)
from ..views.base import AccountsAPIView
from .base import NativeMixin
from .schema import document


class _AttestView(NativeMixin, AccountsAPIView):
    """Anonymous, throttled, and off unless attestation is on."""

    authentication_classes: list[type] = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "native_attest"

    def initial(self, request: Request, *args: object, **kwargs: object) -> None:
        """Answer 404 while ``ATTESTATION_MODE`` is ``off``."""
        super().initial(request, *args, **kwargs)
        if attestation.mode() == "off":
            raise Http404


class NativeAttestChallengeView(_AttestView):
    """A one-time challenge for the attestation of this installation."""

    @extend_schema(request=None, responses={200: AttestChallengeResponse}, auth=[])
    def post(self, request: Request) -> Response:
        """Issue it."""
        challenge, ttl = attestation.issue(sessions.client_of(request))
        return Response({"challenge": challenge, "expires_in": ttl})


class NativeAttestKeyView(_AttestView):
    """Register an App Attest key of this installation (iOS, once per key)."""

    serializer_class = AttestKeySerializer

    @extend_schema(
        request=AttestKeySerializer,
        responses={
            201: AttestKeyResponse,
            **errors({400: ("invalid",), 403: ("attestation_failed",)}),
        },
        auth=[],
    )
    def post(self, request: Request) -> Response:
        """Check Apple's attestation and keep the key."""
        data = self.validated(AttestKeySerializer)
        client = sessions.client_of(request)
        if not attestation.consume(data["challenge"], client):
            raise AttestationFailed()
        try:
            key_id = register(
                data["key_id"], data["attestation"], data["challenge"], client
            )
        except AppAttestError as exc:
            raise AttestationFailed() from exc
        return Response({"key_id": key_id}, status=status.HTTP_201_CREATED)


document(NativeAttestChallengeView, "native-auth", {})
document(NativeAttestKeyView, "native-auth", {})
