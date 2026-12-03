"""The SDK ``EXCEPTION_HANDLER``: every error answer carries a stable ``code``.

Clients branch on ``code`` and show ``detail`` (translated). The handler only
adds keys; whatever DRF or SimpleJWT already put in a body stays:

1. a service error of the SDK (``AccountsError`` and its subclasses, in any
   view) answers ``{detail, code, **extra}`` with its own status, plus
   ``Retry-After`` when it has ``retry_after``;
2. a validation error keeps its field keys and gains ``code: "invalid"``,
   ``detail`` (the first message) and ``fields`` (every field's messages);
3. any other DRF error gains its code (``not_authenticated``,
   ``permission_denied``, ``not_found``, ``throttled`` with ``retry_after``...);
4. an unexpected exception, with ``DEBUG`` off, is logged and answered 500
   ``{detail, code: "server_error"}``. ``got_request_exception`` is still
   sent, so error trackers (and the test client) see it. With ``DEBUG`` on it
   propagates, as before.

``rest_framework()`` (``tripaulx.settings.rest``) sets it by default.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.signals import got_request_exception
from django.http import Http404
from django.utils.translation import gettext as _
from rest_framework import exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

from . import envelope

logger = logging.getLogger("tripaulx.api")


def is_service_error(exc: Exception) -> bool:
    """Whether ``exc`` is a service error of the SDK (``AccountsError``)."""
    from tripaulx.accounts.services.errors import AccountsError

    return isinstance(exc, AccountsError)


def service_error_response(exc: Any) -> Response:
    """Answer a service error with its status, message, code and extras."""
    body = {"detail": exc.message, "code": exc.code, **exc.extra}
    response = Response(body, status=exc.status_code)
    retry_after = exc.extra.get("retry_after")
    if retry_after is not None:
        response["Retry-After"] = str(int(retry_after))
    return response


def _add_code(exc: exceptions.APIException, response: Response) -> None:
    """Give a DRF error body its ``code`` (and ``retry_after`` when throttled)."""
    if not isinstance(response.data, dict):
        response.data = {"detail": envelope.first_message(response.data)}
    response.data.setdefault("code", envelope.code_of(exc))
    if isinstance(exc, exceptions.Throttled) and exc.wait is not None:
        response.data.setdefault("retry_after", max(0, math.ceil(exc.wait)))


def _server_error(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Log an unexpected error and answer 500; ``None`` (re-raise) in DEBUG."""
    if settings.DEBUG:
        return None
    set_rollback()
    request = context.get("request")
    logger.error("Unhandled API error", exc_info=exc)
    raw = getattr(request, "_request", request)
    got_request_exception.send(sender=None, request=raw)
    detail = _("Something went wrong. Try again in a moment.")
    return Response({"detail": detail, "code": "server_error"}, status=500)


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """Turn ``exc`` into the error envelope (see the module docstring)."""
    if is_service_error(exc):
        return service_error_response(exc)
    if isinstance(exc, Http404):
        exc = exceptions.NotFound(*exc.args)
    elif isinstance(exc, PermissionDenied):
        exc = exceptions.PermissionDenied(*exc.args)
    response = drf_exception_handler(exc, context)
    if response is None or not isinstance(exc, exceptions.APIException):
        return _server_error(exc, context)
    if isinstance(exc, exceptions.ValidationError):
        response.data = envelope.validation_body(response.data)
    else:
        _add_code(exc, response)
    return response
