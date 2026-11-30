"""Sample contexts of the backlog e-mails, for the DEBUG preview and test sends."""

from __future__ import annotations

from typing import Any

from tripaulx.mail.services import register_sample

_URL = "https://acme.example.com/backlog?item=sample"


def _new_item() -> dict[str, Any]:
    return {"number": 12, "kind": "Bug", "url": _URL}


def _item_closed() -> dict[str, Any]:
    return {"number": 12, "kind": "Bug", "url": _URL, "done": True}


def _notice_code() -> dict[str, Any]:
    return {"who": "Ana", "code": "482", "code_spaced": "4 8 2", "minutes": 15}


def register() -> None:
    """Register the three samples (called once, from ``AppConfig.ready``)."""
    register_sample("backlog_new_item", _new_item)
    register_sample("backlog_item_closed", _item_closed)
    register_sample("backlog_notice_code", _notice_code)
