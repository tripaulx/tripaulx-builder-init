"""E-mails of the backlog: new request, closed request and confirmation code.

The first two are only a SIGNAL: they carry the number, the kind and a link.
Never the description, the page, who sent it, the reply or the screenshot: a
screen may show sensitive data, and the notice may go to addresses outside
the application. The content stays behind the login. A send failure is logged
and swallowed: the request is already saved and shows on the page anyway.
"""

from __future__ import annotations

import logging
from typing import Any

from django.utils.translation import gettext as _

from tripaulx.core.conf import app_settings as core_settings
from tripaulx.mail.services import send_templated_mail

from ..conf import app_settings
from ..models import BacklogItem, RequestStatus
from .items import label_of
from .recipients import new_item_recipients

logger = logging.getLogger(__name__)


def _subject(text: str) -> str:
    """Return ``text`` prefixed with the brand, like every SDK e-mail."""
    return f"{core_settings.APP_NAME} · {text}"


def item_link(base_url: str, item: BacklogItem) -> str:
    """Return the address of the page with ``item`` open."""
    path = app_settings.BACKLOG_PAGE_PATH
    return f"{base_url.rstrip('/')}{path}?item={item.id}"


def notify_new(item: BacklogItem, base_url: str) -> int:
    """Tell the chosen users and outside addresses; return how many were sent."""
    kind = item.get_kind_display()
    subject = _subject(
        _("New request #%(number)d · %(kind)s") % {"number": item.number, "kind": kind}
    )
    context = {"number": item.number, "kind": kind, "url": item_link(base_url, item)}
    return sum(
        1
        for recipient in new_item_recipients()
        if _send("backlog_new_item", subject, recipient, context)
    )


def notify_closed(item: BacklogItem, base_url: str) -> bool:
    """Tell whoever sent the request that it was done or dismissed."""
    user = item.created_by
    if user is None or not user.is_active or not user.email:
        return False
    done = item.status == RequestStatus.DONE
    text = (
        _("Your request #%(number)d is done")
        if done
        else _("Your request #%(number)d was dismissed")
    )
    context = {
        "number": item.number,
        "kind": item.get_kind_display(),
        "url": item_link(base_url, item),
        "done": done,
    }
    subject = _subject(text % {"number": item.number})
    return _send("backlog_item_closed", subject, user.email, context)


def send_notice_code(email: str, *, code: str, by: Any, minutes: int) -> None:
    """E-mail the confirmation ``code``; failures are raised to the caller."""
    send_templated_mail(
        "backlog_notice_code",
        subject=_subject(_("Confirm your e-mail to receive notices")),
        to=[email],
        context={
            "who": label_of(by) or _("Someone"),
            "code": code,
            "code_spaced": " ".join(code),
            "minutes": minutes,
        },
    )


def _send(name: str, subject: str, recipient: str, context: dict[str, Any]) -> bool:
    """Send one e-mail per recipient, so addresses never see each other."""
    try:
        send_templated_mail(name, subject=subject, to=[recipient], context=context)
    except Exception:  # noqa: BLE001 - depends on the mail provider
        logger.exception("Failed to send a backlog e-mail")
        return False
    return True
