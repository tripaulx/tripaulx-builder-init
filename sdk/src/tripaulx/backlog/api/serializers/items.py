"""Serializers of a request: what is read, what is sent and what is changed."""

from __future__ import annotations

import json
from typing import Any

from django.utils.translation import gettext as _
from rest_framework import serializers

from tripaulx.backlog.models import BacklogItem, RequestKind, RequestStatus

#: Ceiling of the technical-context JSON: it is screen metadata, not a store.
CONTEXT_MAX_LENGTH = 4000


class BacklogItemSerializer(serializers.ModelSerializer):
    """A request as the timeline and the detail read it (read-only)."""

    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    has_screenshot = serializers.BooleanField(read_only=True)
    # Encrypted text columns: declared so the API keeps its types.
    context = serializers.JSONField(read_only=True)

    class Meta:
        model = BacklogItem
        fields = (
            "id",
            "number",
            "kind",
            "kind_label",
            "description",
            "status",
            "status_label",
            "reply",
            "closed_at",
            "page_url",
            "page_title",
            "context",
            "created_by",
            "created_by_label",
            "created_at",
            "updated_at",
            "has_screenshot",
            "screenshot_width",
            "screenshot_height",
        )
        read_only_fields = fields


class SubmitItemSerializer(serializers.Serializer):
    """The text fields of a new request (the screenshot travels beside them)."""

    kind = serializers.ChoiceField(choices=RequestKind.choices)
    description = serializers.CharField(max_length=5000, trim_whitespace=True)
    page_url = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    page_title = serializers.CharField(max_length=300, required=False, allow_blank=True)
    context = serializers.CharField(
        max_length=CONTEXT_MAX_LENGTH, required=False, allow_blank=True
    )

    def validate_page_url(self, value: str) -> str:
        """Accept only a path inside the application.

        An absolute address would become a link to anywhere on the page the
        admins open.
        """
        if value and (not value.startswith("/") or value.startswith("//")):
            raise serializers.ValidationError(_("Send the path of the page (/…)."))
        return value

    def validate_context(self, value: str) -> dict[str, Any]:
        """Parse the JSON object sent as a string in the multipart body."""
        if not value:
            return {}
        try:
            data = json.loads(value)
        except ValueError as exc:
            raise serializers.ValidationError(_("Invalid context.")) from exc
        if not isinstance(data, dict):
            raise serializers.ValidationError(_("Invalid context."))
        return data


class UpdateItemSerializer(serializers.Serializer):
    """What an admin changes: the status and/or the reply."""

    status = serializers.ChoiceField(choices=RequestStatus.choices, required=False)
    reply = serializers.CharField(
        max_length=5000, required=False, allow_blank=True, trim_whitespace=True
    )


class PermissionSerializer(serializers.Serializer):
    """What the signed-in user may do in the backlog."""

    can_report = serializers.BooleanField()
    is_admin = serializers.BooleanField()
    new_count = serializers.IntegerField()
