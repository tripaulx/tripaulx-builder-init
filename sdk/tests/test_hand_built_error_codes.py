"""Errors answered by hand (not raised) carry a stable ``code`` too."""

from tripaulx.backlog.api.views.common import error
from tripaulx.legal.api.views.base import LegalAPIView


def test_backlog_errors_carry_the_code_of_their_status():
    assert error("Nope.").data == {"detail": "Nope.", "code": "invalid"}
    assert error("Gone.", 404).data["code"] == "not_found"
    assert error("Later.", 503).data["code"] == "unavailable"


def test_a_missing_legal_document_answers_not_found():
    response = LegalAPIView().document_response(None)
    assert response.status_code == 404
    assert response.data["code"] == "not_found"
