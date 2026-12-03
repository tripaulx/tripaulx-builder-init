"""AI usage content, errors and actor labels are encrypted per workspace."""

from datetime import timedelta
from uuid import uuid4

from django.utils import timezone

from tests.pii_helpers import assert_absent, assert_encrypted
from tripaulx.ai.models import AIEvent
from tripaulx.ai.services import retention
from tripaulx.core.testing import TenantTestCase

PROMPT = "Summarize the contract of Ana Souza, CPF 529.982.247-25."


class EventPersonalDataTests(TenantTestCase):
    def _event(self) -> AIEvent:
        return AIEvent.objects.create(
            execution_id=uuid4(),
            origin="playground",
            status="error",
            system_prompt="You review contracts.",
            input_text=PROMPT,
            output_text="Ana Souza signed on 2026-01-02.",
            raw_response={"output": "Ana Souza"},
            error_message="Rejected input for Ana Souza",
            error_detail="trace: Ana Souza",
            user_label="Bea Lima",
        )

    def test_content_errors_and_label_are_ciphertexts(self):
        event = self._event()
        columns = (
            "system_prompt",
            "input_text",
            "output_text",
            "raw_response",
            "error_message",
            "error_detail",
            "user_label",
        )
        assert_encrypted(AIEvent, event.pk, *columns)
        assert_absent(AIEvent, "souza", "529.982", "bea lima")
        again = AIEvent.objects.get(pk=event.pk)
        assert (again.input_text, again.raw_response) == (
            PROMPT,
            {"output": "Ana Souza"},
        )

    def test_purging_the_content_still_works(self):
        event = self._event()
        AIEvent.objects.filter(pk=event.pk).update(
            created_at=timezone.now() - timedelta(days=40)
        )
        assert retention.purge_content(days=30) == 1
        again = AIEvent.objects.get(pk=event.pk)
        assert (again.input_text, again.raw_response) == ("", None)
        assert again.user_label == "Bea Lima"
