"""Describe an exception for a log line without its message.

An exception message may echo the data that caused it (a name, a prompt, an
answer). :func:`describe` keeps what a developer needs to find the bug (the
class and the stack frames, file and line) and leaves the message out.
"""

from __future__ import annotations

import traceback


def class_path(exc: BaseException) -> str:
    """Return ``module.ClassName`` of ``exc``."""
    kind = type(exc)
    return f"{kind.__module__}.{kind.__qualname__}"


def describe(exc: BaseException) -> str:
    """Return the class path and the stack frames of ``exc``, no message."""
    frames = "".join(traceback.format_tb(exc.__traceback__)).rstrip()
    return f"{class_path(exc)}\n{frames}" if frames else class_path(exc)
