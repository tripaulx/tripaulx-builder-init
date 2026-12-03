"""The e-mail that carries the central login code."""

from __future__ import annotations

import logging

from django.utils.translation import gettext as _

from tripaulx.core.conf import app_settings as core_settings
from tripaulx.mail.services import send_templated_mail

from ..conf import app_settings
from . import directory, invitation_directory, limits
from .emails import email_index

logger = logging.getLogger(__name__)

TEMPLATE = "central_code"


def send_code(email: str, code: str) -> bool:
    """E-mail ``code`` to ``email`` and say whether it went out."""
    try:
        send_templated_mail(
            TEMPLATE,
            subject=f"{core_settings.APP_NAME} · {_('Your access code')}",
            to=[email],
            context={
                "code": code,
                "code_spaced": " ".join(code),
                "minutes": app_settings.CENTRAL_CODE_TTL_SECONDS // 60,
                "first_name": "",
            },
        )
    except Exception:
        logger.exception("central: the code e-mail could not be sent")
        return False
    return True


def deliver(email: str, code: str) -> bool:
    """Send the code to a known address; to an unknown one only within budget.

    An address with an informative invitation waiting is known: the code is
    how the invited person comes in.

    An address with no workspace gets the same answer from the API; whether
    the e-mail goes out is capped so that typed-in addresses cannot be used to
    make the sender bounce.
    """
    index = email_index(email)
    known = directory.has_workspace(index) or invitation_directory.has_invitation(index)
    if known or limits.unknown_send_allowed():
        return send_code(email, code)
    return False
