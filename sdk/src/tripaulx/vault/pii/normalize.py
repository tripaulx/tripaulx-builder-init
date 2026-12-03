"""The one rule set that turns personal values into index pre-images.

Stored values keep the form they were typed in (the e-mail keeps Django's
``normalize_email`` result); only blind indexes use these strict forms, so
two spellings of one address or document match the same row.
"""

from __future__ import annotations

from collections.abc import Callable
import re
import unicodedata
import uuid

_NOT_ALNUM = re.compile(r"[^0-9A-Za-z]")


def _clean(value: str | None) -> str:
    """NFKC-normalize and trim ``value`` (``None`` is empty)."""
    return unicodedata.normalize("NFKC", str(value or "")).strip()


def _domain(domain: str) -> str:
    """Return the domain as mail is delivered to it: IDNA (punycode), lower.

    IDNA drops the invisible code points mail delivery ignores (a soft
    hyphen, a zero-width space), so ``ex\u00adample.com`` is ``example.com``,
    the way Django's ``sanitize_address`` sends it. A domain IDNA refuses is
    kept as typed, case folded.
    """
    try:
        return domain.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return domain.casefold()


def normalize_email(value: str | None) -> str:
    """Return the canonical e-mail: NFKC, trimmed, case folded, IDNA domain.

    The local part is case folded; the domain is converted the way mail is
    delivered (:func:`_domain`), so two spellings of one mailbox share one
    index.
    """
    text = _clean(value)
    local, at, domain = text.rpartition("@")
    if not at:
        return text.casefold()
    return f"{local.casefold()}@{_domain(domain)}"


def email_domain(value: str | None) -> str:
    """Return the canonical domain of an e-mail (or of a bare domain)."""
    text = _clean(value)
    return _domain(text.rpartition("@")[2]) if text else ""


def normalize_name(value: str | None) -> str:
    """Return a name trimmed with inner spaces collapsed (never indexed)."""
    return " ".join(_clean(value).split())


def normalize_tax_id(value: str | None) -> str:
    """Return a document number with letters and digits only, upper case.

    ``"123.456.789-09"`` becomes ``"12345678909"``; alphanumeric ids keep
    their letters (upper case).
    """
    return _NOT_ALNUM.sub("", _clean(value)).upper()


def normalize_installation(value: str | None) -> str:
    """Return the canonical (lower case) form of an app installation id.

    The id is a UUID the app generates once; anything else, the nil UUID
    included, is empty (not an installation id).
    """
    try:
        parsed = uuid.UUID(_clean(value))
    except ValueError:
        return ""
    return "" if parsed.int == 0 else str(parsed)


def normalize_text(value: str | None) -> str:
    """Default for purposes without a rule: NFKC, trimmed, case folded."""
    return _clean(value).casefold()


NORMALIZERS: dict[str, Callable[[str | None], str]] = {
    "email": normalize_email,
    "email_domain": email_domain,
    "tax_id": normalize_tax_id,
    "installation": normalize_installation,
}


def for_purpose(purpose: str, value: str | None) -> str:
    """Normalize ``value`` with the rule of ``purpose`` (default: text)."""
    return NORMALIZERS.get(purpose, normalize_text)(value)
