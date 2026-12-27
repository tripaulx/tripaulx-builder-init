"""The list, the badge and "mark as read": always the caller's own."""

from tripaulx.notifications.services import mark_read, notify

from .helpers import API, NotificationTestCase


class InboxApiTests(NotificationTestCase):
    def setUp(self):
        super().setUp()
        self.api = self.api_client(self.user)
        self.other = self.make_user("bea@example.com")
        self.foreign = notify(self.other, "plain", "Not yours")

    def test_list_is_newest_first_and_only_mine(self):
        self.notify("plain", "One")
        self.notify("order", "Two", url="/orders/2", data={"order": 2})
        body = self.api.get(API).json()
        assert [n["title"] for n in body["results"]] == ["Two", "One"]
        assert set(body) == {"next", "previous", "results"}
        first = body["results"][0]
        assert set(first) == {
            "id",
            "kind",
            "tone",
            "title",
            "body",
            "url",
            "data",
            "read",
            "created_at",
        }
        assert first["data"] == {"order": 2}

    def test_pages_follow_the_cursor(self):
        for number in range(3):
            self.notify("plain", f"N{number}")
        page = self.api.get(API, {"page_size": 2}).json()
        rest = self.api.get(page["next"]).json()
        assert [n["title"] for n in page["results"]] == ["N2", "N1"]
        assert [n["title"] for n in rest["results"]] == ["N0"]

    def test_badge_and_reading_one_or_all(self):
        one = self.notify("plain", "One")
        self.notify("plain", "Two")
        self.notify("plain", "Three")
        assert self.api.get(f"{API}unread/").json() == {"count": 3}
        ids = {"ids": [str(one.pk), str(self.foreign.pk)]}
        assert self.api.post(f"{API}read/", ids, format="json").json() == {"updated": 1}
        left = self.api.get(API, {"unread": "true"}).json()["results"]
        assert [n["title"] for n in left] == ["Three", "Two"]
        assert self.api.post(f"{API}read/", {}, format="json").json() == {"updated": 2}
        assert self.api.get(f"{API}unread/").json() == {"count": 0}
        self.foreign.refresh_from_db()
        assert self.foreign.read is False

    def test_a_bad_id_is_a_400_and_anonymous_a_401(self):
        bad = self.api.post(f"{API}read/", {"ids": ["x"]}, format="json")
        assert bad.status_code == 400 and bad.json()["code"] == "invalid"
        for path in ("", "unread/", "preferences/"):
            assert self.anon_api_client().get(f"{API}{path}").status_code == 401

    def test_opening_the_page_reads_what_links_to_it(self):
        self.notify("plain", "A", url="/chat/1")
        self.notify("plain", "B", url="/chat/2")
        assert mark_read(self.user, url="/chat/1") == 1
        assert self.api.get(f"{API}unread/").json() == {"count": 1}
