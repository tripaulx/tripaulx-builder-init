"""Input of the central login endpoints."""

from __future__ import annotations

from rest_framework import serializers


class StartSerializer(serializers.Serializer):
    """The address that asks for a code."""

    email = serializers.EmailField(max_length=254)


class CodeSerializer(serializers.Serializer):
    """The ticket of the first step and the code typed."""

    ticket = serializers.CharField(max_length=64)
    code = serializers.CharField(max_length=32)


class WorkspaceSerializer(serializers.Serializer):
    """A workspace, by its public id."""

    workspace = serializers.UUIDField()


class PasswordSerializer(WorkspaceSerializer):
    """A workspace and the password of the account in it."""

    password = serializers.CharField(max_length=256, trim_whitespace=False)


class EnterSerializer(serializers.Serializer):
    """The entry pass minted by the central login."""

    entry_pass = serializers.CharField(max_length=128)
