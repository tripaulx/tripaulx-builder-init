"""What the log redaction masks: credentials and personal data patterns.

Each entry is ``(pattern, replacement)``; a callable replacement may keep a
match that is not what it looks like (an IP-shaped version number that is
not a valid address stays).
"""

from __future__ import annotations

from collections.abc import Callable
import ipaddress
import re

MASK = "[redacted]"

Replacement = str | Callable[[re.Match[str]], str]


def _header(match: re.Match[str]) -> str:
    """Keep the header name and scheme, mask the credential."""
    scheme = f"{match.group(3)} " if match.group(3) else ""
    return f"{match.group(1)}{match.group(2)}{scheme}{MASK}"


def _address(match: re.Match[str]) -> str:
    """Mask a valid IP address; leave anything else as it was."""
    try:
        ipaddress.ip_address(match.group(0))
    except ValueError:
        return match.group(0)
    return f"{MASK}-ip"


CREDENTIALS: list[tuple[re.Pattern[str], Replacement]] = [
    (
        re.compile(
            r"(?i)(authorization|http_authorization)"
            r"(\s*[:=]\s*)(?:(bearer|token|basic)\s+)?\S+"
        ),
        _header,
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), f"Bearer {MASK}"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"), MASK),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}"), f"sk-{MASK}"),
    # Tokens in query strings or key=value pairs (invitation links, passes).
    (
        re.compile(
            r"(?i)\b(token|ticket|entry_pass|device_token|session|password)"
            r"([=:]\s*)[^\s&\"',;]{6,}"
        ),
        rf"\1\2{MASK}",
    ),
    (
        re.compile(r"(?i)\b(c[oó]digo|code|otp|token)(\s*[:=]?\s*)\d{6}\b"),
        rf"\1\2{MASK}",
    ),
]

PERSONAL: list[tuple[re.Pattern[str], Replacement]] = [
    # E-mails keep only the domain, which is still useful for investigation.
    # The local part takes every character RFC 5322 allows unquoted (atext).
    (
        re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@([\w-]+\.)+[\w-]{2,}\b"),
        f"{MASK}@...",
    ),
    # Brazilian CNPJ and CPF, formatted or as bare 14 / 11 digits.
    (re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"), f"{MASK}-doc"),
    (re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), f"{MASK}-doc"),
    (re.compile(r"(?<![\d.])(?:\d{14}|\d{11})(?![\d.])"), f"{MASK}-doc"),
    # IPv4 and IPv6 addresses (validated, so times and versions survive).
    (re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])"), _address),
    (
        re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])"),
        _address,
    ),
]

PATTERNS: list[tuple[re.Pattern[str], Replacement]] = CREDENTIALS + PERSONAL
