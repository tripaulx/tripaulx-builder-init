"""Preferences: the kind's defaults, the person's choice, the locked ones."""

from django.core import mail
from django.test import override_settings
import pytest

from tripaulx.notifications.services import NotificationKind

from .helpers import API, NotificationTestCase

URL = f"{API}preferences/"


class PreferenceTests(NotificationTestCase):
    def setUp(self):
        super().setUp()
        self.api = self.api_client(self.user)

    def choose(self, kind, channel, enabled):
        body = {"kind": kind, "channel": channel, "enabled": enabled}
        return self.api.patch(URL, body, format="json")

    def states(self, body):
        return {
            (k["kind"], c["channel"]): (c["enabled"], c["locked"])
            for k in body["kinds"]
            for c in k["channels"]
        }

    def test_defaults_come_from_the_kinds(self):
        body = self.api.get(URL).json()
        assert [c["channel"] for c in body["channels"]] == ["email", "push"]
        assert self.states(body) == {
            ("message", "email"): (True, False),
            ("message", "push"): (True, False),
            ("order", "email"): (True, False),
            ("digest", "email"): (False, False),
            ("security", "email"): (True, True),
        }

    def test_turning_a_channel_off_stops_it_and_keeps_the_list(self):
        response = self.choose("order", "email", False)
        assert self.states(response.json())[("order", "email")] == (False, False)
        assert self.notify("order", "Order 7") is not None
        assert mail.outbox == []
        self.choose("order", "email", True)
        self.notify("order", "Order 8")
        assert len(mail.outbox) == 1

    def test_opt_in_kinds_wait_for_the_person(self):
        self.notify("digest", "Week 1")
        assert mail.outbox == []
        self.choose("digest", "email", True)
        self.notify("digest", "Week 2")
        assert len(mail.outbox) == 1

    def test_impossible_choices_have_their_codes(self):
        for args, code in (
            (("security", "email", False), "channel_locked"),
            (("order", "push", True), "unknown_channel"),
            (("nope", "email", True), "unknown_kind"),
            (("order", "fax", True), "invalid"),
        ):
            response = self.choose(*args)
            assert response.status_code == 400
            assert response.json()["code"] == code

    def test_without_push_credentials_push_is_not_offered(self):
        with override_settings(TRIPAULX={"APP_NAME": "Acme"}):
            body = self.api.get(URL).json()
        assert [c["channel"] for c in body["channels"]] == ["email"]
        assert ("message", "push") not in self.states(body)


def test_a_kind_that_cannot_work_is_refused():
    for wrong in (
        {"slug": "Bad Slug"},
        {"tone": "loud"},
        {"channels": ("fax",)},
        {"opt_in": ("email",)},
        {"channels": ("email",), "opt_in": ("email",), "locked": ("email",)},
    ):
        with pytest.raises(ValueError):
            NotificationKind(**{"slug": "ok", "label": "Ok", **wrong})
