"""Adding and confirming the outside addresses that receive the notice.

Flow: an admin adds the address, a 3-digit code goes to it, its owner passes
the code back, the admin types it, and the address starts receiving.

The address is encrypted (see :class:`~..models.NoticeEmail`); comparing it
goes through its blind index. The code is kept as an HMAC (never in clear),
expires in 15 minutes and
accepts at most 5 wrong attempts; after that only a new code works. With 3
digits (1,000 combinations) that limit is what stops guessing. Resending has a
minimum interval so it cannot be used to flood an inbox.
"""

from __future__ import annotations

from datetime import timedelta
import hashlib
import hmac
import logging
import secrets
from typing import Any
import uuid

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from ..conf import app_settings
from ..models import BacklogSettings, NoticeEmail
from . import notifications
from .errors import NoticeEmailError
from .recipients import email_domain

logger = logging.getLogger(__name__)

VALIDITY = timedelta(minutes=15)
RESEND_INTERVAL = timedelta(seconds=60)
MAX_ATTEMPTS = 5
DIGITS = 3


def _hash(email: str, code: str) -> str:
    key = settings.SECRET_KEY.encode()
    return hmac.new(key, f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def _new_code() -> str:
    return f"{secrets.randbelow(10**DIGITS):0{DIGITS}d}"


def add(email: str, *, by: Any) -> NoticeEmail:
    """Add (or re-add, while pending) an address and send it a code."""
    email = email.strip().lower()
    domain = email_domain(email)
    if domain not in (BacklogSettings.load().trusted_domains or []):
        raise NoticeEmailError(
            _("The domain %(domain)s is not trusted. Add it first.")
            % {"domain": domain}
        )
    existing = NoticeEmail.objects.filter(email=email).first()
    if existing is not None and existing.confirmed:
        raise NoticeEmailError(_("This e-mail is already confirmed."))
    limit = app_settings.BACKLOG_MAX_NOTICE_EMAILS
    if existing is None and NoticeEmail.objects.count() >= limit:
        raise NoticeEmailError(
            _("The limit of %(limit)d e-mails was reached.") % {"limit": limit}
        )
    item = existing or NoticeEmail(email=email, added_by=by)
    item.save()
    return resend(item, by=by, ignore_interval=existing is None)


def resend(item: NoticeEmail, *, by: Any, ignore_interval: bool = False) -> NoticeEmail:
    """Issue a new code (the previous one stops working) and e-mail it."""
    if item.confirmed:
        raise NoticeEmailError(_("This e-mail is already confirmed."))
    now = timezone.now()
    if (
        not ignore_interval
        and item.code_sent_at
        and now - item.code_sent_at < RESEND_INTERVAL
    ):
        raise NoticeEmailError(_("Wait a minute before asking for another code."))
    code = _new_code()
    item.code_hash = _hash(item.email, code)
    item.code_sent_at = now
    item.code_expires_at = now + VALIDITY
    item.attempts = 0
    item.save()
    try:
        notifications.send_notice_code(
            item.email, code=code, by=by, minutes=int(VALIDITY.total_seconds() // 60)
        )
    except Exception as exc:
        logger.exception("Failed to send the backlog confirmation code")
        raise NoticeEmailError(
            _("The code could not be sent now. Try again in a moment.")
        ) from exc
    return item


def confirm(item_id: uuid.UUID, code: str) -> NoticeEmail:
    """Check the code: a miss counts an attempt, a hit releases the address.

    The error is raised OUTSIDE the ``atomic`` block: raising inside would
    roll back the attempt counter and the limit would never be reached.
    """
    code = (code or "").strip()
    error: str | None = None
    with transaction.atomic():
        item = NoticeEmail.objects.select_for_update().get(pk=item_id)
        if item.confirmed:
            return item
        if not item.code_hash or not item.code_expires_at:
            error = _("Ask for a new code.")
        elif timezone.now() > item.code_expires_at:
            error = _("The code expired. Ask for a new one.")
        elif item.attempts >= MAX_ATTEMPTS:
            error = _("Too many wrong attempts. Ask for a new code.")
        elif not hmac.compare_digest(item.code_hash, _hash(item.email, code)):
            item.attempts += 1
            item.save(update_fields=["attempts"])
            error = _wrong_code(MAX_ATTEMPTS - item.attempts)
        else:
            item.confirmed_at = timezone.now()
            item.code_hash = ""
            item.code_expires_at = None
            item.attempts = 0
            item.save()
    if error:
        raise NoticeEmailError(error)
    return item


def _wrong_code(left: int) -> str:
    if left <= 0:
        return _("Wrong code. Ask for a new code.")
    return ngettext(
        "Wrong code. %(count)d attempt left.",
        "Wrong code. %(count)d attempts left.",
        left,
    ) % {"count": left}
