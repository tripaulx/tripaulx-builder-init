"""Push one notification to every phone the person is signed in on."""

from __future__ import annotations

import logging
from typing import Any

from django.conf import settings
from django.tasks import task
from django.utils import translation
from django_tenants.utils import get_tenant_model, tenant_context

from ..services import devices, inbox
from ..services.content import outside
from ..services.push import PushMessage, PushResult, provider_for
from .claim import claimed

logger = logging.getLogger(__name__)


def _send(device: Any, message: PushMessage) -> PushResult:
    """Send to one device; a failure never stops the others."""
    provider = provider_for(device.platform)
    if provider is None:
        return PushResult.FAILED
    try:
        return provider.send(device, message)
    except Exception as exc:  # noqa: BLE001 - depends on the push service
        # Only the class: the message of an HTTP error may carry the token.
        logger.error("Failed to send a push message: %s", type(exc).__name__)
        return PushResult.FAILED


@task()
def send_push(notification_id: str, *, schema: str) -> int:
    """Send a notification to the person's phones; return how many got it."""
    workspace = get_tenant_model().objects.get(schema_name=schema)
    with (
        tenant_context(workspace),
        translation.override(settings.LANGUAGE_CODE),
        claimed(notification_id, "pushed_at") as note,
    ):
        text = outside(note) if note is not None else None
        if note is None or text is None:
            return 0
        message = PushMessage(
            id=str(note.pk),
            kind=note.kind,
            title=text.title,
            body=text.body,
            url=note.url,
            badge=inbox.unread_count(note.user),
        )
        sent = 0
        for device in devices.reachable(note.user):
            result = _send(device, message)
            if result is PushResult.GONE:
                device.delete(hard=True)
            sent += result is PushResult.SENT
        return sent
