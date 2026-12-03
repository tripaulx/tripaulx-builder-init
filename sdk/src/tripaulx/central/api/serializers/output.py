"""Response shapes of the central login, for the OpenAPI schema.

The views still build plain dicts; these only document them. In cookie mode
the session and device tokens are not in the body (``HttpOnly`` cookies), so
they are optional.
"""

from __future__ import annotations

from drf_spectacular.utils import PolymorphicProxySerializer
from rest_framework import serializers

from tripaulx.accounts.api.serializers import UserSerializer
from tripaulx.accounts.api.serializers.responses import (
    MfaChallengeResponse,
    SessionResponse,
)
from tripaulx.accounts.models import Role


class CentralInvitationSerializer(serializers.Serializer):
    """An informative invitation waiting for the e-mail in that workspace."""

    expires_at = serializers.DateTimeField()
    full_name = serializers.CharField(
        allow_blank=True, help_text="Name typed by whoever invited (a prefill)."
    )


class CentralWorkspaceSerializer(serializers.Serializer):
    """A workspace where the e-mail is proven, or where it is invited.

    An invitation entry carries ``invitation`` (``role`` is the invited one):
    accept it on ``invitations/accept/``, then enter as usual.
    """

    id = serializers.UUIDField()
    name = serializers.CharField()
    url = serializers.CharField(help_text="Base URL; append /api/... to it.")
    unlocked = serializers.BooleanField()
    passkey = serializers.BooleanField(help_text="Can be unlocked with a passkey.")
    role = serializers.ChoiceField(choices=Role.choices)
    invitation = CentralInvitationSerializer(
        required=False, help_text="Only on an invitation entry."
    )


class CentralWorkspacesResponse(serializers.Serializer):
    """The workspaces of the central session."""

    workspaces = CentralWorkspaceSerializer(many=True)


class CentralStartedResponse(serializers.Serializer):
    """A code is on its way (same answer for any address)."""

    ticket = serializers.CharField()
    expires_in = serializers.IntegerField()
    resend_in = serializers.IntegerField()


class CentralOpenedResponse(CentralWorkspacesResponse):
    """The central session is open."""

    session = serializers.CharField(
        required=False, help_text="Absent in cookie mode (HttpOnly cookie)."
    )
    expires_in = serializers.IntegerField()
    trusted_device = serializers.BooleanField(required=False)
    device_token = serializers.CharField(required=False)
    device_token_max_age = serializers.IntegerField(required=False)


CentralStartResponse = PolymorphicProxySerializer(
    component_name="CentralStartResponse",
    serializers=[CentralStartedResponse, CentralOpenedResponse],
    resource_type_field_name=None,
)


class CentralPasskeyOptionsResponse(serializers.Serializer):
    """WebAuthn request options for one workspace."""

    options = serializers.JSONField(
        help_text="PublicKeyCredentialRequestOptions (JSON)."
    )
    expires_in = serializers.IntegerField()


class EntryPassResponse(serializers.Serializer):
    """A single-use pass: post it to ``enter_url`` within ``expires_in``."""

    entry_pass = serializers.CharField()
    enter_url = serializers.URLField()
    expires_in = serializers.IntegerField()


class SupportSessionResponse(serializers.Serializer):
    """Platform staff in the support account: one access token, no refresh."""

    access = serializers.CharField()
    user = UserSerializer()
    staff_actor = serializers.EmailField()
    expires_in = serializers.IntegerField()


EnterResponse = PolymorphicProxySerializer(
    component_name="EnterResponse",
    serializers=[SessionResponse, MfaChallengeResponse, SupportSessionResponse],
    resource_type_field_name=None,
)


class StaffWorkspaceSerializer(serializers.Serializer):
    """A workspace, as platform staff see it."""

    id = serializers.UUIDField()
    name = serializers.CharField()
    can_enter = serializers.BooleanField()


class StaffWorkspacesResponse(serializers.Serializer):
    """Every active workspace."""

    workspaces = StaffWorkspaceSerializer(many=True)
