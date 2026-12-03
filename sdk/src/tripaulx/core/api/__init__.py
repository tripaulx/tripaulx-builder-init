"""REST API glue shared by every SDK app (the error envelope)."""

from .exceptions import exception_handler, service_error_response

__all__ = ["exception_handler", "service_error_response"]
