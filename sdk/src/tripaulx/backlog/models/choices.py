"""Kinds and statuses of a request.

Labels carry a translation context: short words such as "New" or "Done" are
translated differently elsewhere, and Django merges every app's catalog.
"""

from __future__ import annotations

from django.db import models
from django.utils.translation import pgettext_lazy


class RequestKind(models.TextChoices):
    """What the sender is asking for."""

    BUG = "bug", pgettext_lazy("request kind", "Bug")
    FIX = "fix", pgettext_lazy("request kind", "Fix")
    SUGGESTION = "suggestion", pgettext_lazy("request kind", "Suggestion")
    QUESTION = "question", pgettext_lazy("request kind", "Question")


class RequestStatus(models.TextChoices):
    """Where the request is in its handling."""

    NEW = "new", pgettext_lazy("request status", "New")
    IN_REVIEW = "in_review", pgettext_lazy("request status", "In review")
    IN_PROGRESS = "in_progress", pgettext_lazy("request status", "In progress")
    DONE = "done", pgettext_lazy("request status", "Done")
    DISMISSED = "dismissed", pgettext_lazy("request status", "Dismissed")

    @classmethod
    def open_states(cls) -> list[str]:
        """Statuses of a request that still waits for something."""
        return [cls.NEW, cls.IN_REVIEW, cls.IN_PROGRESS]

    @classmethod
    def closed_states(cls) -> list[str]:
        """Statuses that close a request (and notify whoever sent it)."""
        return [cls.DONE, cls.DISMISSED]
