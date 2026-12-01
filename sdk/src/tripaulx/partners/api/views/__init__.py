"""Views of the partners app."""

from .clients import ClientsView
from .seats import SeatsView, SeatView

__all__ = ["ClientsView", "SeatView", "SeatsView"]
