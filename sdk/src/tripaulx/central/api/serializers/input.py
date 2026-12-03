"""Input of the central login endpoints."""

from __future__ import annotations

from rest_framework import serializers


class StartSerializer(serializers.Serializer):
    """The address that asks for a code."""

    email = serializers.EmailField(max_length=254)
    device_token = serializers.CharField(
        max_length=128, required=False, allow_blank=True, default=""
    )


class CentralCodeSerializer(serializers.Serializer):
    """The ticket of the first step and the code typed.

    Not ``CodeSerializer``: the accounts API has one, and two OpenAPI
    components of the same name would collide.
    """

    ticket = serializers.CharField(max_length=64)
    code = serializers.CharField(max_length=32)
    trust_device = serializers.BooleanField(required=False, default=False)


#: Former name, kept for imports.
CodeSerializer = CentralCodeSerializer


class DeviceSerializer(serializers.Serializer):
    """The token of a trusted browser (in cookie mode it comes in the cookie)."""

    device_token = serializers.CharField(
        max_length=128, required=False, allow_blank=True, default=""
    )


class WorkspaceSerializer(serializers.Serializer):
    """A workspace, by its public id."""

    workspace = serializers.UUIDField()


class PasswordSerializer(WorkspaceSerializer):
    """A workspace and the password of the account in it."""

    password = serializers.CharField(max_length=256, trim_whitespace=False)


class PasskeyUnlockSerializer(WorkspaceSerializer):
    """A workspace and the browser's assertion for it."""

    credential = serializers.JSONField()


class EnterSerializer(serializers.Serializer):
    """The entry pass minted by the central login."""

    entry_pass = serializers.CharField(max_length=128)
