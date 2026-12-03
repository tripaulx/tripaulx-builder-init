"""Shapes of the native central steps (``/api/native/v1/central/``).

Native routes never use cookies: the central session and the trusted-device
token always travel in the body, so they are required where the web
documents them as optional (absent in cookie mode).
"""

from __future__ import annotations

from drf_spectacular.utils import PolymorphicProxySerializer
from rest_framework import serializers

from .output import CentralOpenedResponse, CentralStartedResponse


class NativeCentralOpenedResponse(CentralOpenedResponse):
    """The central session is open; send ``session`` as ``X-Central-Session``."""

    session = serializers.CharField(
        help_text="Send it as `X-Central-Session` to the next steps."
    )


NativeCentralStartResponse = PolymorphicProxySerializer(
    component_name="NativeCentralStartResponse",
    serializers=[CentralStartedResponse, NativeCentralOpenedResponse],
    resource_type_field_name=None,
)


class NativeDeviceSerializer(serializers.Serializer):
    """The trusted-device token to forget (an app has no cookie)."""

    device_token = serializers.CharField(max_length=128)
