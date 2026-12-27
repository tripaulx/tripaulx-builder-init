"""The push token of the calling app (native route: never a browser)."""

from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from tripaulx.accounts.api.native.base import NativeMixin
from tripaulx.accounts.api.native.schema import document
from tripaulx.accounts.api.views.base import AccountsAPIView
from tripaulx.accounts.services import sessions
from tripaulx.core.throttling import ScopedRateThrottle
from tripaulx.notifications.services import devices

from ..serializers import PushDeviceSerializer


class NativePushDeviceView(NativeMixin, AccountsAPIView):
    """Register or forget the push token of the current session."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "notifications"

    @extend_schema(request=PushDeviceSerializer, responses={204: None})
    def put(self, request: Request) -> Response:
        """Bind the token to this session (repeat it whenever it changes)."""
        data = self.validated(PushDeviceSerializer)
        sid = sessions.sid_of(request)
        devices.register(request.user, sid, data["token"], data["environment"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={204: None})
    def delete(self, request: Request) -> Response:
        """Stop push messages here (signing out does it too)."""
        devices.forget(request.user, sessions.sid_of(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


document(NativePushDeviceView, "native-notifications", {})
