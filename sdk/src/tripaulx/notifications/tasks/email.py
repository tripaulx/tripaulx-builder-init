"""E-mail one notification (template ``notification``)."""

from __future__ import annotations

from django.conf import settings
from django.tasks import task
from django.utils import translation
from django_tenants.utils import get_tenant_model, tenant_context

from tripaulx.core.conf import app_settings as core_settings
from tripaulx.mail.services import send_templated_mail

from ..conf import app_settings
from ..services import links
from ..services.content import outside
from .claim import claimed


@task()
def send_email(notification_id: str, *, schema: str) -> bool:
    """Send the e-mail of a notification; return whether it was sent."""
    workspace = get_tenant_model().objects.get(schema_name=schema)
    with (
        tenant_context(workspace),
        translation.override(settings.LANGUAGE_CODE),
        claimed(notification_id, "emailed_at") as note,
    ):
        text = outside(note) if note is not None else None
        if note is None or text is None or not note.user.email:
            return False
        page = links.clean(app_settings.NOTIFICATIONS_PREFERENCES_PATH)
        # A subject is one line: a title may come from what a person typed.
        subject = " ".join(text.title.split())
        send_templated_mail(
            "notification",
            subject=f"{core_settings.APP_NAME} · {subject}",
            to=[note.user.email],
            context={
                "title": text.title,
                "body": text.body,
                "url": links.absolute(note.url),
                "preferences_url": links.absolute(page) if page else "",
            },
        )
        return True
