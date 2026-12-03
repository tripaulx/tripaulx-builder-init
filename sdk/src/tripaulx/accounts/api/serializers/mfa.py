"""Response shapes of the second-factor settings, for the OpenAPI schema.

The views build plain dicts; these only document them.
"""

from __future__ import annotations

from rest_framework import serializers


class RecoveryCodesLeftResponse(serializers.Serializer):
    """How many recovery codes are left."""

    remaining = serializers.IntegerField()


class RecoveryCodesResponse(RecoveryCodesLeftResponse):
    """A new list of recovery codes, shown this one time."""

    codes = serializers.ListField(child=serializers.CharField())


class TotpStatusResponse(serializers.Serializer):
    """Whether the authenticator app is active (never its secret)."""

    enabled = serializers.BooleanField()
    confirmed_at = serializers.DateTimeField(allow_null=True)
    recovery_codes_remaining = serializers.IntegerField()


class TotpConfirmedResponse(TotpStatusResponse):
    """The app is active; the new recovery codes are shown this one time."""

    recovery_codes = serializers.ListField(child=serializers.CharField())
