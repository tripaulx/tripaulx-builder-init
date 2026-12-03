"""Response shapes of the login and session endpoints, for the OpenAPI schema.

The views still build plain dicts; these serializers only document them (a
contract test checks real answers against them). In cookie mode the
``refresh`` token is not in the body but in its ``HttpOnly`` cookie, which is
why it is optional everywhere.
"""

from __future__ import annotations

from drf_spectacular.utils import PolymorphicProxySerializer
from rest_framework import serializers

from .user import UserSerializer


class DetailResponse(serializers.Serializer):
    """A message for people, already translated."""

    detail = serializers.CharField()


class ErrorSerializer(serializers.Serializer):
    """Every error answer: branch on ``code``, show ``detail``."""

    detail = serializers.CharField()
    code = serializers.CharField()
    retry_after = serializers.IntegerField(
        required=False, help_text="Seconds to wait (429)."
    )
    fields = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()),
        required=False,
        help_text="Messages per field (validation errors).",
    )
    field = serializers.CharField(
        required=False,
        help_text="The input to fix, when a step refuses one (service errors).",
    )


class TokenPairResponse(serializers.Serializer):
    """An access token and, outside cookie mode, the rotated refresh token."""

    access = serializers.CharField()
    refresh = serializers.CharField(required=False)


class SessionResponse(TokenPairResponse):
    """A completed login: the tokens, the user and the extras of the step."""

    user = UserSerializer()
    device_token = serializers.CharField(required=False)
    device_token_max_age = serializers.IntegerField(required=False)
    recovery_code_used = serializers.BooleanField(required=False)
    recovery_codes_remaining = serializers.IntegerField(required=False)


class MfaChallengeResponse(serializers.Serializer):
    """The second factor is needed: post the code to ``login/verify/``."""

    mfa_required = serializers.BooleanField()
    ticket = serializers.CharField()
    mfa_method = serializers.ChoiceField(choices=["totp", "email"])
    masked_email = serializers.CharField(required=False)


LoginResponse = PolymorphicProxySerializer(
    component_name="LoginResponse",
    serializers=[MfaChallengeResponse, SessionResponse],
    resource_type_field_name=None,
)


class PasswordChangedResponse(TokenPairResponse):
    """Password changed: a fresh pair for this session."""

    detail = serializers.CharField()


class PasskeyLoginBeginResponse(serializers.Serializer):
    """The ticket of the ceremony and the WebAuthn request options."""

    ticket = serializers.CharField()
    options = serializers.JSONField(
        help_text="PublicKeyCredentialRequestOptions (JSON)."
    )


class RegistrationResponse(serializers.Serializer):
    """A new account; ``session`` holds the login when no code is needed."""

    email = serializers.EmailField()
    profile = serializers.CharField(allow_blank=True)
    email_verification_required = serializers.BooleanField()
    session = SessionResponse(allow_null=True)


class SignupResponse(serializers.Serializer):
    """A new workspace and its owner; ``session`` as in registration."""

    workspace_slug = serializers.CharField()
    workspace_id = serializers.UUIDField()
    workspace_name = serializers.CharField()
    workspace_domain = serializers.CharField()
    workspace_url = serializers.URLField()
    api_url = serializers.URLField()
    email = serializers.EmailField()
    email_verification_required = serializers.BooleanField()
    session = SessionResponse(allow_null=True)
