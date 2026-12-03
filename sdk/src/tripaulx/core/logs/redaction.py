"""Logging filter that masks secrets and personal data before output.

Production logs go to the CapRover console with no retention control. This
filter rewrites every record, replacing e-mails, document numbers (CPF,
CNPJ), IP addresses, bearer tokens, JWTs, API keys (``sk-``), authorization
headers, tokens in links and one-time codes next to an OTP keyword. It covers
the message **and** the formatted exception and stack (an SMTP error carrying
the recipient, for instance).

Names cannot be matched by a pattern: never log a user object, a name or a
request body. This is a safety net, not a licence to log content.
"""

from __future__ import annotations

import logging

from .patterns import MASK, PATTERNS

__all__ = ["MASK", "PATTERNS", "RedactSecretsFilter", "redact"]


def redact(text: str) -> str:
    """Apply every mask to ``text`` and return the result."""
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _redact_exception(record: logging.LogRecord) -> None:
    """Format the exception and the stack now, with personal data masked.

    ``Formatter.format`` keeps an ``exc_text`` that is already set, so the
    clear traceback is never rendered.
    """
    if record.exc_info and not record.exc_text:
        record.exc_text = logging.Formatter().formatException(record.exc_info)
    if record.exc_text:
        record.exc_text = redact(record.exc_text)
    if record.stack_info:
        record.stack_info = redact(record.stack_info)


class RedactSecretsFilter(logging.Filter):
    """Rewrite a record with secrets masked; never drops a record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact the formatted message, the exception and the stack in place."""
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - malformed args: leave untouched
            return True
        redacted = redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        _redact_exception(record)
        return True
