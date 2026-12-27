"""The preferences screen and one choice on it."""

from rest_framework import serializers

from tripaulx.notifications.models import Channel
from tripaulx.notifications.models.notification import KIND_MAX


class ChannelSerializer(serializers.Serializer):
    """A channel the project can deliver."""

    channel = serializers.CharField()
    label = serializers.CharField()


class ChannelStateSerializer(serializers.Serializer):
    """A channel of a kind; ``locked`` cannot be turned off."""

    channel = serializers.CharField()
    enabled = serializers.BooleanField()
    locked = serializers.BooleanField()


class KindPreferenceSerializer(serializers.Serializer):
    """A kind and its channels."""

    kind = serializers.CharField()
    label = serializers.CharField()
    description = serializers.CharField(allow_blank=True)
    channels = ChannelStateSerializer(many=True)


class PreferencesSerializer(serializers.Serializer):
    """The whole preferences screen."""

    channels = ChannelSerializer(many=True)
    kinds = KindPreferenceSerializer(many=True)


class PreferenceChoiceSerializer(serializers.Serializer):
    """Turn one channel of one kind on or off."""

    kind = serializers.CharField(max_length=KIND_MAX)
    # Plain text in the schema: a "channel" enum would clash across clients.
    channel = serializers.CharField(max_length=16)
    enabled = serializers.BooleanField()

    def validate_channel(self, value: str) -> str:
        """Accept only a known channel."""
        if value not in Channel.values:
            raise serializers.ValidationError("Unknown channel.")
        return value
