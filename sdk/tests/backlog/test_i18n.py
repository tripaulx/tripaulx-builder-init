"""pt-BR is a translation: labels, errors and e-mails follow the request."""

from __future__ import annotations

from django.core import mail

from .helpers import ITEMS, BacklogTestCase

PT = {"HTTP_ACCEPT_LANGUAGE": "pt-br"}


class PortugueseTests(BacklogTestCase):
    def test_labels_errors_and_e_mails_are_translated(self):
        data = {"kind": "bug", "description": "O botão salvar não responde."}
        with self.captureOnCommitCallbacks(execute=True):
            response = self.reporter_api.post(ITEMS, data, format="multipart", **PT)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["kind_label"], "Erro")
        self.assertEqual(response.data["status_label"], "Nova")
        (email,) = mail.outbox
        self.assertEqual(email.subject, "Acme · Nova solicitação #1 · Erro")
        self.assertIn("Chegou uma nova solicitação do tipo Erro.", email.body)

        response = self.api_client(self.other).post(
            ITEMS, data, format="multipart", **PT
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("permissão", response.data["detail"])
