"""The push token a native app registers."""

import re

from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from tripaulx.notifications.models import PushEnvironment

#: FCM tokens are url-safe text with ":"; APNs tokens are hex.
_TOKEN = re.compile(r"^[A-Za-z0-9_:.\-]+$")


class PushDeviceSerializer(serializers.Serializer):
    """The token of this app on this phone.

    ``environment`` matters on iOS only: ``sandbox`` for a development build.
    """

    token = serializers.CharField(max_length=4096, write_only=True)
    environment = serializers.ChoiceField(
        choices=PushEnvironment.choices, default=PushEnvironment.PRODUCTION
    )

    def validate_token(self, value: str) -> str:
        """Refuse what no push service issues (it becomes part of a URL)."""
        if not _TOKEN.match(value):
            raise serializers.ValidationError(_("Invalid push token."))
        return value
