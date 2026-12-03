"""Serializers of signup, registration and invitations."""

from __future__ import annotations

from rest_framework import serializers

from ...models import Invitation, Role


class SignupSerializer(serializers.Serializer):
    """Owner's name and credentials, and the new workspace (optional slug)."""

    email = serializers.EmailField()
    # Blank passes here so the service answers with ``field: "full_name"``.
    full_name = serializers.CharField(max_length=301, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)
    workspace_name = serializers.CharField(max_length=100)
    slug = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=30
    )


class RegistrationSerializer(serializers.Serializer):
    """A new person's name and credentials, and the kind of account.

    The extra fields of a profile (``REGISTRATION_PROFILES``) travel in the
    same body; the service validates them with the user model's own fields.
    """

    email = serializers.EmailField()
    # Blank passes here so the service answers with ``field: "full_name"``.
    full_name = serializers.CharField(max_length=301, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)
    profile = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=64
    )


class InvitationSerializer(serializers.ModelSerializer):
    """An invitation as listed to workspace admins (never the token)."""

    email = serializers.EmailField(read_only=True)
    invited_by = serializers.EmailField(source="invited_by.email", read_only=True)
    full_name = serializers.CharField(read_only=True)
    is_pending = serializers.BooleanField(read_only=True)

    class Meta:
        model = Invitation
        fields = [
            "id",
            "email",
            "full_name",
            "role",
            "invited_by",
            "created_at",
            "expires_at",
            "is_pending",
        ]
        read_only_fields = fields


class InvitationCreateSerializer(serializers.Serializer):
    """Who to invite, with which role and, optionally, the person's name."""

    email = serializers.EmailField()
    role = serializers.ChoiceField(choices=Role.choices, default=Role.MEMBER)
    full_name = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=301,
        help_text="Prefills the invitee's name; the invitee's own name wins.",
    )


class InvitationAcceptSerializer(serializers.Serializer):
    """The token from the e-mailed link and the new account's password."""

    token = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    password_confirm = serializers.CharField(write_only=True, trim_whitespace=False)
    full_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=301
    )
    first_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
    last_name = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=150
    )
