"""Sample context of the notification e-mail, for the DEBUG preview."""

from __future__ import annotations

from typing import Any

from tripaulx.mail.services import register_sample


def _notification() -> dict[str, Any]:
    return {
        "title": "Order shipped",
        "body": "",
        "url": "https://acme.example.com/orders/1",
        "preferences_url": "https://acme.example.com/settings/notifications",
    }


def register() -> None:
    """Register the sample (called once, from ``AppConfig.ready``)."""
    register_sample("notification", _notification)
