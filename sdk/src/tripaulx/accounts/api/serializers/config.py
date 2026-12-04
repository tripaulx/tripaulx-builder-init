"""Response shapes of the public configuration and the workspace lookup."""

from __future__ import annotations

from rest_framework import serializers


class RegistrationProfileSerializer(serializers.Serializer):
    """A registration profile and the extra fields it takes."""

    key = serializers.CharField()
    required = serializers.ListField(child=serializers.CharField())
    optional = serializers.ListField(child=serializers.CharField())


class InvitationFieldsSerializer(serializers.Serializer):
    """User-model fields asked when an informative invitation is accepted."""

    required = serializers.ListField(child=serializers.CharField())
    optional = serializers.ListField(child=serializers.CharField())


class AuthConfigResponse(serializers.Serializer):
    """Feature flags of the account flows and how to reach a workspace."""

    signup_enabled = serializers.BooleanField()
    registration_enabled = serializers.BooleanField()
    registration_profiles = RegistrationProfileSerializer(many=True)
    registration_fields = serializers.ListField(child=serializers.CharField())
    invitation_mode = serializers.ChoiceField(choices=["link", "informative"])
    invitation_fields = InvitationFieldsSerializer()
    email_verification_required = serializers.BooleanField()
    email_available = serializers.BooleanField()
    mfa_policy = serializers.CharField()
    base_domain = serializers.CharField()
    workspace_origin_template = serializers.CharField()
    workspace_routing = serializers.ChoiceField(choices=["subdomain", "path", "both"])
    workspace_url_template = serializers.CharField()
    central_login_enabled = serializers.BooleanField()
    central_session_cookie = serializers.BooleanField()
    refresh_cookie = serializers.BooleanField()
    native_api_enabled = serializers.BooleanField()
    native_min_versions = serializers.DictField(
        child=serializers.CharField(),
        help_text="Oldest app version served per platform (`ios`, `android`).",
    )
    attestation_mode = serializers.ChoiceField(choices=["off", "report", "enforce"])
    native_device_key = serializers.ChoiceField(choices=["optional", "required"])
    mobile_link_paths = serializers.ListField(
        child=serializers.CharField(),
        help_text="Paths that open the app (AASA syntax: `*` matches anything).",
    )


class WorkspaceLookupResponse(serializers.Serializer):
    """Whether a slug exists or can be taken; ``reason`` for an unusable one."""

    slug = serializers.CharField()
    exists = serializers.BooleanField()
    available = serializers.BooleanField()
    name = serializers.CharField(allow_blank=True)
    reason = serializers.CharField(allow_blank=True)
    workspace_id = serializers.CharField(allow_blank=True)
    workspace_url = serializers.CharField(allow_blank=True)
    api_url = serializers.CharField(allow_blank=True)
