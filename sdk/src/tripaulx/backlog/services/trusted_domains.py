"""Add and remove the domains whose addresses may receive notices.

Identity is confirmed BEFORE :func:`add` is called (see ``reauth``); the
general settings update never touches this list, so it cannot become a
shortcut around the password or passkey.
"""

from __future__ import annotations

from django.db import transaction
from django.utils.translation import gettext as _

from tripaulx.vault.pii.index import candidates

from ..conf import app_settings
from ..models import SINGLETON_PK, BacklogSettings, NoticeEmail
from .errors import DomainError


def _locked() -> BacklogSettings:
    BacklogSettings.load()
    return BacklogSettings.objects.select_for_update().get(pk=SINGLETON_PK)


def add(domain: str) -> None:
    """Add an already normalized ``domain``; a repeat changes nothing."""
    limit = app_settings.BACKLOG_MAX_TRUSTED_DOMAINS
    full = False
    with transaction.atomic():
        settings = _locked()
        domains = list(settings.trusted_domains or [])
        if domain not in domains:
            if len(domains) >= limit:
                full = True
            else:
                settings.trusted_domains = [*domains, domain]
                settings.save()
    if full:
        raise DomainError(
            _("The limit of %(limit)d domains was reached.") % {"limit": limit}
        )


def remove(domain: str) -> None:
    """Remove ``domain`` and, with it, the outside addresses of that domain."""
    domain = domain.strip().lower()
    with transaction.atomic():
        settings = _locked()
        settings.trusted_domains = [
            item for item in (settings.trusted_domains or []) if item != domain
        ]
        settings.save()
        NoticeEmail.objects.filter(
            email_domain_index__in=candidates(domain, "email_domain")
        ).delete()
