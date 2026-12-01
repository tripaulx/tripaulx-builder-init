"""Input of the partner endpoints."""

from __future__ import annotations

from rest_framework import serializers

from tripaulx.accounts.models import Role


class ClientSerializer(serializers.Serializer):
    """A new client workspace; the address is derived from the name when blank."""

    name = serializers.CharField(max_length=100)
    slug = serializers.CharField(
        max_length=30, required=False, allow_blank=True, default=""
    )


class SeatSerializer(serializers.Serializer):
    """A member of the partner and the role they get in the client."""

    member = serializers.CharField(max_length=64)
    role = serializers.ChoiceField(choices=Role.choices, default=Role.ADMIN)
