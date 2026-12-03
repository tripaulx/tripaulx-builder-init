"""The e-mail code of the central login: issue, send and check it once.

Nothing here knows whether the address has a workspace: ``start`` behaves the
same for everyone. The only difference, whether the e-mail really goes out, is
decided by the ``deliver`` callable. The code is stored as an HMAC that
includes the address's global blind index, so a code never matches another
address or any other kind of code in the system. The address itself is not
stored: rows keep its index (see :mod:`.emails`).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
import secrets
from uuid import UUID

from django.db.models import F, Sum
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.translation import gettext as _

from ..conf import HOUR, app_settings
from ..models import CentralCode
from .emails import email_candidates, email_index
from .errors import CentralError, CentralLocked

Deliver = Callable[[str], bool]


@dataclass(frozen=True)
class Started:
    """Answer of :func:`start`: same shape for any valid address."""

    ticket: str
    expires_in: int
    resend_in: int


def hash_code(index: str, code: str) -> str:
    """Return the HMAC stored for ``code`` sent to the address of ``index``."""
    return salted_hmac(
        "tripaulx.central.code", f"{index}:{code}", algorithm="sha256"
    ).hexdigest()


def _recent(indexes: list[str]):
    """Return the codes created for the address of ``indexes`` in the last hour."""
    since = timezone.now() - timedelta(seconds=HOUR)
    return CentralCode.objects.filter(email_index__in=indexes, created_at__gte=since)


def _started(code: CentralCode) -> Started:
    now = timezone.now()
    age = int((now - code.created_at).total_seconds())
    return Started(
        ticket=str(code.pk),
        expires_in=max(0, int((code.expires_at - now).total_seconds())),
        resend_in=max(0, app_settings.CENTRAL_CODE_RESEND_COOLDOWN - age),
    )


def start(email: str, *, deliver: Deliver) -> Started:
    """Open a challenge for ``email`` (already normalized and validated).

    ``deliver(code)`` sends the code, or decides not to, and says which. It is
    only called for a NEW code: asking again inside the cooldown returns the
    ticket of the code already sent. Raises :class:`CentralLocked` when the
    address used up its codes for this hour.
    """
    now = timezone.now()
    target, keys = email_index(email), email_candidates(email)
    current = CentralCode.objects.filter(
        email_index__in=keys, consumed_at__isnull=True, expires_at__gt=now
    ).first()
    cooldown = timedelta(seconds=app_settings.CENTRAL_CODE_RESEND_COOLDOWN)
    if current is not None and now - current.created_at < cooldown:
        return _started(current)
    recent = _recent(keys)
    if recent.count() >= app_settings.CENTRAL_CODES_PER_EMAIL_PER_HOUR:
        oldest = recent.order_by("created_at").first()
        wait = HOUR - int((now - oldest.created_at).total_seconds()) if oldest else HOUR
        raise CentralLocked(
            _("Too many codes requested. Try again later."),
            code="too_many_codes",
            retry_after=max(1, wait),
        )
    code = "".join(
        secrets.choice("0123456789") for _ in range(app_settings.CENTRAL_CODE_LENGTH)
    )
    delivered = bool(deliver(code))
    CentralCode.objects.filter(email_index__in=keys, consumed_at__isnull=True).update(
        consumed_at=now
    )
    CentralCode.objects.filter(expires_at__lt=now - timedelta(days=1)).delete()
    created = CentralCode.objects.create(
        email_index=target,
        code_hash=hash_code(target, code),
        delivered=delivered,
        expires_at=now + timedelta(seconds=app_settings.CENTRAL_CODE_TTL_SECONDS),
    )
    return _started(created)


def _invalid() -> CentralError:
    return CentralError(_("Invalid or expired code."), code="invalid_code")


def verify(ticket: str, raw_code: str) -> str:
    """Check the code, CONSUME it and return the proven e-mail's global index.

    Raises :class:`CentralError` (wrong, expired, unknown ticket) or
    :class:`CentralLocked` (too many wrong codes).
    """
    try:
        code = CentralCode.objects.filter(pk=UUID(str(ticket))).first()
    except ValueError:
        code = None
    if code is None or not code.is_active:
        raise _invalid()
    totals = _recent([code.email_index]).aggregate(total=Sum("attempts"))
    failures = totals["total"] or 0
    if (
        code.attempts >= app_settings.CENTRAL_CODE_MAX_ATTEMPTS
        or failures >= app_settings.CENTRAL_CODE_FAILURES_PER_EMAIL_PER_HOUR
    ):
        raise CentralLocked(
            _("Too many attempts. Request a new code."), code="code_locked"
        )
    digits = "".join(ch for ch in str(raw_code or "") if ch.isdigit())
    if not constant_time_compare(hash_code(code.email_index, digits), code.code_hash):
        CentralCode.objects.filter(pk=code.pk).update(attempts=F("attempts") + 1)
        raise _invalid()
    claimed = CentralCode.objects.filter(pk=code.pk, consumed_at__isnull=True).update(
        consumed_at=timezone.now()
    )
    if claimed != 1:
        raise _invalid()
    return str(code.email_index)
