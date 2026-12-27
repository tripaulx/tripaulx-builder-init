"""Shared setup of the notification tests."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from django.test import override_settings

from tests.native.helpers import ON
from tripaulx.core.testing import TenantAPITestCase
from tripaulx.notifications.services import NotificationKind, kinds, notify
from tripaulx.notifications.services.push import PushResult

API = "/api/v1/notifications/"
DEVICE = "/api/native/v1/notifications/device/"
TOKEN = "fcm-Token_1:abc"

SIGNAL = NotificationKind("message", "New message", channels=("email", "push"))
PREVIEW = NotificationKind(
    "order", "Order update", tone="success", channels=("email",), preview=True
)
QUIET = NotificationKind("digest", "Digest", channels=("email",), opt_in=("email",))
LOCKED = NotificationKind(
    "security", "Security", channels=("email",), locked=("email",)
)
PLAIN = NotificationKind("plain", "In-app only")


class FakeProvider:
    """A push provider that records what it sends."""

    sent: list[tuple[str, Any]] = []
    answer: Any = PushResult.SENT

    def configured(self) -> bool:
        return True

    def send(self, device: Any, message: Any) -> PushResult:
        if isinstance(self.answer, Exception):
            raise self.answer
        self.sent.append((device.token, message))
        return self.answer


PATH = "tests.notifications.helpers.FakeProvider"
PUSH = {**ON, "PUSH_PROVIDERS": {"ios": PATH, "android": PATH}}


class NotificationTestCase(TenantAPITestCase):
    """The kinds above, one member and working push."""

    tripaulx = PUSH

    def setUp(self) -> None:
        super().setUp()
        registry = {k.slug: k for k in (SIGNAL, PREVIEW, QUIET, LOCKED, PLAIN)}
        self.enterContext(patch.dict(kinds._kinds, registry, clear=True))
        self.enterContext(override_settings(TRIPAULX=self.tripaulx))
        FakeProvider.sent, FakeProvider.answer = [], PushResult.SENT
        self.user = self.make_user("ana@example.com")

    def notify(self, *args: Any, **kwargs: Any) -> Any:
        """Notify the member and run the deliveries (after commit)."""
        with self.captureOnCommitCallbacks(execute=True):
            return notify(self.user, *args, **kwargs)
