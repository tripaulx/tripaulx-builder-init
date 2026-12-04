"""Error responses of an operation, documented with their stable codes."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from drf_spectacular.utils import OpenApiResponse

from ..serializers.responses import ErrorSerializer

#: What each status means, before the list of its codes.
MEANING = {
    400: "Invalid input or a refused step",
    401: "Not authenticated, or the credential was refused",
    403: "Not allowed",
    404: "Not found",
    426: "The app is too old; update it to at least `min_version`",
    429: "Too many attempts; wait `retry_after` seconds",
}


class ErrorResponse(OpenApiResponse):
    """The error envelope of one status; remembers its codes."""

    def __init__(self, status: int, codes: Iterable[str]) -> None:
        """Describe ``status`` with the codes a client may receive."""
        self.codes = tuple(dict.fromkeys(codes))
        listed = ", ".join(f"`{code}`" for code in self.codes)
        description = f"{MEANING.get(status, 'Error')}. Codes: {listed}."
        super().__init__(ErrorSerializer, description=description)


def errors(by_status: dict[int, Iterable[str]]) -> dict[int, OpenApiResponse]:
    """Return ``{status: OpenApiResponse}`` with the error envelope.

    The description lists the codes a client may receive with that status.
    """
    return {status: ErrorResponse(status, codes) for status, codes in by_status.items()}


def with_codes(status: int, existing: Any, codes: Iterable[str]) -> ErrorResponse:
    """Return the response of ``status`` with ``codes`` added to ``existing``'s."""
    return ErrorResponse(status, (*getattr(existing, "codes", ()), *codes))
