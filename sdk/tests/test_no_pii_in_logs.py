"""No e-mail, name, document number or token reaches the logs.

The login, central, invitation, seat and audit flows run with every logger
captured. The SDK must not log personal data itself (raw messages), and the
redaction filter must mask what an exception carries (formatted output).
"""

from __future__ import annotations

import logging
import re
from smtplib import SMTPRecipientsRefused
from unittest.mock import patch

from django.core import mail

from tests.central.helpers import CentralTestCase
from tripaulx.accounts.services import invitations
from tripaulx.core.logs.redaction import RedactSecretsFilter
from tripaulx.tenants.services import audit

SEEDS = ("jane@example.com", "Jane", "Doe", "529.982.247-25", "bob@example.com")
FORMAT = logging.Formatter("%(levelname)s %(name)s %(message)s")


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class NoPersonalDataInLogsTests(CentralTestCase):
    def setUp(self):
        super().setUp()
        self.collect = _Collect()
        root = logging.getLogger()
        root.addHandler(self.collect)
        self.addCleanup(root.removeHandler, self.collect)
        self.user.first_name, self.user.last_name = "Jane", "Doe"
        self.user.tax_id = "529.982.247-25"
        self.user.save()

    def _run_flows(self) -> list[str]:
        session = self.signed_in()
        raw = self.entry_pass(session).data["entry_pass"]
        self.redeem(raw)
        self.redeem(raw)  # refused: logged with a reason, never the person
        owner = self.make_user(email="owner@example.com", role="owner")
        invitations.create(
            owner, "bob@example.com", "member", origin="http://x", workspace="A"
        )
        audit.record("x", schema=self.tenant.schema_name, actor_email=self.user.email)
        # An address with no code yet, so a new e-mail is attempted (and fails).
        refused = SMTPRecipientsRefused({"bob@example.com": (550, b"no")})
        with patch("tripaulx.central.services.mailer.send_templated_mail") as send:
            send.side_effect = refused
            self.central("post", "/api/central/start/", {"email": "bob@example.com"})
            assert send.called
        tokens = [session, raw, *re.findall(r"token=([\w-]+)", mail.outbox[-1].body)]
        return [str(token) for token in tokens if token]

    def test_flows_log_no_personal_data_and_no_token(self):
        tokens = self._run_flows()
        assert self.collect.records, "the flows should log something"
        for record in self.collect.records:
            message = record.getMessage()
            for needle in (*SEEDS, *tokens):
                assert needle not in message, (record.name, message)

    def test_the_filter_masks_what_an_exception_carries(self):
        self._run_flows()
        failed = [r for r in self.collect.records if r.exc_info]
        assert any("bob@example.com" in str(r.exc_info[1]) for r in failed)
        assert failed, "the refused SMTP send should be logged with its exception"
        for record in failed:
            RedactSecretsFilter().filter(record)
            output = FORMAT.format(record)
            assert "bob@example.com" not in output
