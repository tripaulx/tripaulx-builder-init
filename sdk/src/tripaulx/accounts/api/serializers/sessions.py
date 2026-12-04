"""Serializers of the session endpoints (refresh, logout, the session list)."""

from __future__ import annotations

from typing import Any

from rest_framework import serializers

from ...models import AuthSession
from ...services import sessions


class RefreshRequestSerializer(serializers.Serializer):
    """A refresh token; in cookie mode the body may leave it out."""

    refresh = serializers.CharField(
        help_text="Required unless the refresh token travels in its cookie."
    )


class LogoutSerializer(serializers.Serializer):
    """What to end: this session (default) or every session of the user."""

    refresh = serializers.CharField(required=False, allow_blank=True, default="")
    everywhere = serializers.BooleanField(required=False, default=False)


class AuthSessionSerializer(serializers.ModelSerializer):
    """One live session of the user, as shown in "where you are signed in"."""

    ip_hint = serializers.SerializerMethodField(
        help_text="The last address, masked (203.0.113.x, an IPv6 /48)."
    )
    current = serializers.SerializerMethodField(
        help_text="Whether this is the session of the request."
    )
    device_bound = serializers.SerializerMethodField(
        help_text="Whether every refresh must be signed by the device's key."
    )

    class Meta:
        model = AuthSession
        fields = (
            "id",
            "client_kind",
            "device_name",
            "app_version",
            "user_agent",
            "ip_hint",
            "method",
            "created_at",
            "last_seen_at",
            "expires_at",
            "current",
            "device_bound",
            "attestation",
        )
        read_only_fields = fields

    def get_ip_hint(self, obj: AuthSession) -> str:
        """Return the masked last IP address."""
        return sessions.ip_hint(obj.last_ip)

    def get_device_bound(self, obj: AuthSession) -> bool:
        """Return whether the session is bound to a device key."""
        return bool(obj.device_key)

    def get_current(self, obj: AuthSession) -> bool:
        """Return whether ``obj`` is the caller's own session."""
        current: Any = self.context.get("current")
        return bool(current) and str(obj.pk) == str(current)


class RevokedResponse(serializers.Serializer):
    """How many sessions were revoked, and whether old tokens are left."""

    revoked = serializers.IntegerField()
    legacy_remaining = serializers.BooleanField(
        help_text=(
            "The caller's token is from before sessions, so refresh tokens "
            "issued before them were left alive: refresh, then ask again."
        )
    )
