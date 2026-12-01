"""Errors of the partners app (answered by the API like the accounts ones)."""

from __future__ import annotations

from tripaulx.accounts.services.errors import AccountsError


class PartnerError(AccountsError):
    """A partner operation broke a rule."""
