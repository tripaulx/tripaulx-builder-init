"""The list, the badge and "mark as read"."""

from rest_framework import serializers

from tripaulx.notifications.models import Notification

#: Most ids one "mark as read" takes.
MAX_IDS = 200


class NotificationSerializer(serializers.ModelSerializer):
    """One notification, as the person sees it."""

    read = serializers.BooleanField(read_only=True)

    class Meta:
        model = Notification
        fields = (
            "id",
            "kind",
            "tone",
            "title",
            "body",
            "url",
            "data",
            "read",
            "created_at",
        )
        read_only_fields = fields


class MarkReadSerializer(serializers.Serializer):
    """Which ones to mark; empty or missing marks all."""

    ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, max_length=MAX_IDS
    )


class UnreadSerializer(serializers.Serializer):
    """The number on the bell."""

    count = serializers.IntegerField()


class UpdatedSerializer(serializers.Serializer):
    """How many notifications changed to read."""

    updated = serializers.IntegerField()
