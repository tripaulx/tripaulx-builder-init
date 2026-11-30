"""Errors raised by the backlog services; the message is shown to the user."""

from __future__ import annotations


class BacklogError(Exception):
    """A rule of the backlog was broken (the API answers 400)."""


class ImageRejected(BacklogError):
    """The screenshot is not an accepted image or is too large."""


class StorageUnavailable(BacklogError):
    """The screenshot cannot be stored encrypted now (the API answers 503)."""


class IdentityNotConfirmed(BacklogError):
    """Wrong password, refused passkey or no method available."""


class NoticeEmailError(BacklogError):
    """A rule of the outside-address flow was broken."""


class DomainError(BacklogError):
    """A trusted domain could not be added."""
