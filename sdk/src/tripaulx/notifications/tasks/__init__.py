"""Background tasks of the notification center (``django.tasks``)."""

from .email import send_email
from .push import send_push

__all__ = ["send_email", "send_push"]
