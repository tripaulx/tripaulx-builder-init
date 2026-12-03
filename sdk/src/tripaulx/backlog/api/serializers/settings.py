"""Serializers of the backlog settings, trusted domains and outside addresses."""

from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from rest_framework import serializers

from tripaulx.backlog.models import BacklogSettings, NoticeEmail
from tripaulx.backlog.services import items
from tripaulx.backlog.services.recipients import normalize_domain

User = get_user_model()


class UserSummarySerializer(serializers.ModelSerializer):
    """A user as the people pickers of the settings show it."""

    name = serializers.SerializerMethodField()
    email = serializers.EmailField(read_only=True)
    is_admin = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "name", "email", "is_admin")

    def get_name(self, user: Any) -> str:
        """Full name, or the e-mail when there is no name."""
        return items.label_of(user)

    def get_is_admin(self, user: Any) -> bool:
        """Whether the user handles the backlog."""
        return items.is_admin(user)


class BacklogSettingsSerializer(serializers.ModelSerializer):
    """Who is notified and who reports.

    ``trusted_domains`` is READ-ONLY here: the general update must never be a
    shortcut around the password or passkey that adding a domain requires.
    """

    notified_users = serializers.PrimaryKeyRelatedField(
        many=True, queryset=User.objects.filter(is_active=True)
    )
    reporters = serializers.PrimaryKeyRelatedField(
        many=True, queryset=User.objects.filter(is_active=True)
    )
    trusted_domains = serializers.ListField(
        child=serializers.CharField(), read_only=True
    )

    class Meta:
        model = BacklogSettings
        fields = ("notified_users", "reporters", "trusted_domains", "updated_at")
        read_only_fields = ("updated_at",)


class NoticeEmailSerializer(serializers.ModelSerializer):
    """An outside address and whether it was confirmed (never the code)."""

    confirmed = serializers.BooleanField(read_only=True)

    class Meta:
        model = NoticeEmail
        fields = ("id", "email", "confirmed", "confirmed_at", "code_expires_at")
        read_only_fields = fields


class ReauthMethodsSerializer(serializers.Serializer):
    """Which identity proofs the signed-in account can give."""

    password = serializers.BooleanField()
    passkey = serializers.BooleanField()


class SettingsResponseSerializer(BacklogSettingsSerializer):
    """The whole settings screen, returned by every ``settings/`` route."""

    users = UserSummarySerializer(many=True, read_only=True)
    notice_emails = NoticeEmailSerializer(many=True, read_only=True)
    reauth = ReauthMethodsSerializer(read_only=True)

    class Meta(BacklogSettingsSerializer.Meta):
        fields = (
            *BacklogSettingsSerializer.Meta.fields,
            "users",
            "notice_emails",
            "reauth",
        )


class AddDomainSerializer(serializers.Serializer):
    """A domain plus the identity proof (password OR passkey)."""

    domain = serializers.CharField(max_length=253)
    password = serializers.CharField(
        required=False, allow_blank=True, trim_whitespace=False
    )
    ticket = serializers.CharField(required=False, allow_blank=True)
    credential = serializers.JSONField(required=False)

    def validate_domain(self, value: str) -> str:
        """Normalize the domain, refusing anything that is not one."""
        domain = normalize_domain(value)
        if domain is None:
            raise serializers.ValidationError(
                _("Enter only the domain, e.g. example.com")
            )
        return domain


class AddNoticeEmailSerializer(serializers.Serializer):
    """The outside address to add."""

    email = serializers.EmailField(max_length=254)


class ConfirmCodeSerializer(serializers.Serializer):
    """The 3-digit code; a malformed one never counts as an attempt."""

    code = serializers.RegexField(
        r"^\s*\d{3}\s*$",
        error_messages={"invalid": gettext_lazy("The code has 3 digits.")},
    )


class PasskeyChallengeSerializer(serializers.Serializer):
    """A WebAuthn challenge and the ticket that completes it."""

    ticket = serializers.CharField()
    options = serializers.JSONField()
