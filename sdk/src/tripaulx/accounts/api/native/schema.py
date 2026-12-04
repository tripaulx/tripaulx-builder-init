"""OpenAPI of the native routes: their headers, tags, shapes and refusals.

A native view reuses the web view's documentation (request, responses,
errors) and :func:`document` layers on top of it, per HTTP method:

- the native headers (``X-Installation-Id`` required);
- a tag saying which base URL serves it (``native-auth``: the workspace, or
  the app host for platform staff; ``native-central`` and ``native-public``:
  the app host);
- the native request and success shapes that replace the web ones;
- the refusals every native route may answer (400, 403, 404, 426, 429).
"""

from __future__ import annotations

import functools
from typing import Any

from drf_spectacular.openapi import AutoSchema
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter

from ..openapi.errors import with_codes

HEADER = OpenApiParameter.HEADER
HEADERS = [
    OpenApiParameter(
        "X-Installation-Id",
        OpenApiTypes.UUID,
        HEADER,
        required=True,
        description="UUID the app generates on first run and keeps with the tokens.",
    ),
    OpenApiParameter("X-Client-Platform", str, HEADER, enum=["ios", "android"]),
    OpenApiParameter("X-Client-Version", str, HEADER, description="App version."),
    OpenApiParameter(
        "X-Device-Name",
        str,
        HEADER,
        description="Label of the device in the session list (percent-encoded).",
    ),
    OpenApiParameter(
        "X-Device-Key",
        str,
        HEADER,
        description=(
            "On sign-in: `es256:<public key>` or `appattest:<key id>`; binds the "
            "session to it (docs: mobile)."
        ),
    ),
    OpenApiParameter(
        "X-Attestation",
        str,
        HEADER,
        description="On sign-in, when attestation is on: the evidence (docs: mobile).",
    ),
]
#: What any native route may answer before reading the request.
REFUSALS = {
    400: ("installation_id_required", "parse_error", "device_key_invalid"),
    403: ("browser_not_allowed",),
    404: ("not_found",),
    426: ("client_update_required",),
    429: ("throttled",),
}
METHODS = ("get", "post", "put", "patch", "delete")


class NativeSchemaMixin:
    """Layer the native documentation over a view method's schema."""

    native_tag = "native-auth"
    native_request: Any = None
    native_responses: dict[int, Any] = {}
    native_parameters: list[OpenApiParameter] = []

    def get_request_serializer(self) -> Any:
        """Return the native request shape, when it differs from the web's."""
        if self.native_request is not None:
            return self.native_request
        return super().get_request_serializer()  # type: ignore[misc]

    def get_tags(self) -> list[str]:
        """Tag the operation with its base URL."""
        return [self.native_tag]

    def get_override_parameters(self) -> list[Any]:
        """Return the method's parameters, then the native headers."""
        found = list(super().get_override_parameters())  # type: ignore[misc]
        return [*found, *HEADERS, *self.native_parameters]

    def get_response_serializers(self) -> Any:
        """Return the method's responses with native shapes and refusals."""
        found = super().get_response_serializers()  # type: ignore[misc]
        responses = dict(found) if isinstance(found, dict) else {200: found}
        responses.update(self.native_responses)
        for status, codes in REFUSALS.items():
            responses[status] = with_codes(status, responses.get(status), codes)
        return responses


def _copy(function: Any) -> Any:
    """Return a copy of a view method that can carry its own schema."""

    @functools.wraps(function)
    def method(self: Any, *args: Any, **kwargs: Any) -> Any:
        return function(self, *args, **kwargs)

    method.kwargs = dict(getattr(function, "kwargs", {}))  # type: ignore[attr-defined]
    return method


def document(view: type, tag: str, responses: dict[int, Any], **attrs: Any) -> None:
    """Give every HTTP method of ``view`` its native schema (in place)."""
    for name in METHODS:
        function = getattr(view, name, None)
        if function is None:
            continue
        method = _copy(function)
        base = method.kwargs.get("schema") or AutoSchema
        method.kwargs["schema"] = type(
            "NativeSchema",
            (NativeSchemaMixin, base),
            {"native_tag": tag, "native_responses": responses, **attrs},
        )
        setattr(view, name, method)
