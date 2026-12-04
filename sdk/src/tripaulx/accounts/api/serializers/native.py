"""Shapes of the native API (``/api/native/v1/``), for the OpenAPI schema.

Native answers always carry both tokens in the body (no cookie), plus how
long each one lives in seconds, so the app never decodes a token. The views
build plain dicts; these serializers document them.
"""

from __future__ import annotations

from drf_spectacular.utils import PolymorphicProxySerializer
from rest_framework import serializers

from .responses import MfaChallengeResponse, SignupResponse
from .user import UserSerializer


class NativeRefreshSerializer(serializers.Serializer):
    """The refresh token the app keeps in the Keychain or the Keystore."""

    refresh = serializers.CharField()


class NativeLogoutSerializer(serializers.Serializer):
    """What to end: the family of ``refresh``, or every session of the user."""

    refresh = serializers.CharField(required=False, allow_blank=True, default="")
    everywhere = serializers.BooleanField(required=False, default=False)


class NativeSessionInfo(serializers.Serializer):
    """The session the tokens belong to."""

    id = serializers.UUIDField(help_text="Shown in the session list; `sid`.")
    expires_at = serializers.DateTimeField(
        help_text="Absolute end: no refresh renews the session past it."
    )


class NativeTokensResponse(serializers.Serializer):
    """A token pair of a native session."""

    access = serializers.CharField()
    refresh = serializers.CharField()
    token_type = serializers.CharField(help_text="`Bearer`.")
    access_expires_in = serializers.IntegerField(help_text="Seconds.")
    refresh_expires_in = serializers.IntegerField(help_text="Seconds.")
    session = NativeSessionInfo()


class NativeSessionResponse(NativeTokensResponse):
    """A completed native login: the tokens, the user and the step's extras."""

    user = UserSerializer()
    device_token = serializers.CharField(required=False)
    device_token_max_age = serializers.IntegerField(required=False)
    recovery_code_used = serializers.BooleanField(required=False)
    recovery_codes_remaining = serializers.IntegerField(required=False)


class NativePasswordChangedResponse(NativeTokensResponse):
    """Password changed: the next generation of this session."""

    detail = serializers.CharField()


class NativeRegistrationResponse(serializers.Serializer):
    """A new account; ``session`` holds the login when no code is needed."""

    email = serializers.EmailField()
    profile = serializers.CharField(allow_blank=True)
    email_verification_required = serializers.BooleanField()
    session = NativeSessionResponse(allow_null=True)


class NativeSignupResponse(SignupResponse):
    """A new workspace and its owner; ``session`` is a native login or null."""

    session = NativeSessionResponse(allow_null=True)


NativeLoginResponse = PolymorphicProxySerializer(
    component_name="NativeLoginResponse",
    serializers=[MfaChallengeResponse, NativeSessionResponse],
    resource_type_field_name=None,
)

NativeEnterResponse = PolymorphicProxySerializer(
    component_name="NativeEnterResponse",
    serializers=[NativeSessionResponse, MfaChallengeResponse],
    resource_type_field_name=None,
)
