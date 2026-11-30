"""Who sees which request, the screenshot route and the list filters."""

from __future__ import annotations

from tripaulx.backlog.models import BacklogItem

from .helpers import ITEMS, PNG_MAGIC, BacklogTestCase


class VisibilityTests(BacklogTestCase):
    def test_reporter_sees_only_their_own_and_admin_sees_all(self):
        self.send(self.reporter, screenshot=False)
        self.send(self.admin, screenshot=False)

        response = self.reporter_api.get(ITEMS)
        self.assertEqual(
            [item["created_by_label"] for item in response.data["results"]],
            ["Ana Souza"],
        )
        self.assertEqual(self.admin_api.get(ITEMS).data["count"], 2)

    def test_detail_of_another_user_is_404(self):
        self.send(self.admin)
        item = BacklogItem.objects.get()
        self.assertEqual(self.reporter_api.get(f"{ITEMS}{item.id}/").status_code, 404)
        self.assertEqual(
            self.reporter_api.get(f"{ITEMS}{item.id}/screenshot/").status_code, 404
        )

    def test_owner_reads_the_decrypted_screenshot(self):
        self.send(self.reporter)
        item = BacklogItem.objects.get()
        response = self.reporter_api.get(f"{ITEMS}{item.id}/screenshot/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content).startswith(PNG_MAGIC))
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")

    def test_item_without_screenshot_is_404_on_the_screenshot_route(self):
        self.send(self.reporter, screenshot=False)
        item = BacklogItem.objects.get()
        response = self.reporter_api.get(f"{ITEMS}{item.id}/screenshot/")
        self.assertEqual(response.status_code, 404)

    def test_filters(self):
        self.send(self.reporter, screenshot=False)
        self.send(self.admin, screenshot=False, kind="question")
        BacklogItem.objects.filter(kind="question").update(status="done")

        def count(**params: str) -> int:
            return self.admin_api.get(ITEMS, params).data["count"]

        self.assertEqual(count(open="1"), 1)
        self.assertEqual(count(status="done"), 1)
        self.assertEqual(count(kind="bug"), 1)
        self.assertEqual(count(created_by=str(self.reporter.pk)), 1)
        self.assertEqual(count(created_by="not-an-id"), 2)
        self.assertEqual(count(page_size="1"), 2)
        self.assertEqual(
            len(self.admin_api.get(ITEMS, {"page_size": "1"}).data["results"]), 1
        )


class HandlingTests(BacklogTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.send(self.reporter, screenshot=False)
        self.url = f"{ITEMS}{BacklogItem.objects.get().id}/"

    def test_only_admins_change_the_status(self):
        response = self.reporter_api.patch(self.url, {"status": "done"}, format="json")
        self.assertEqual(response.status_code, 403)
        response = self.admin_api.patch(
            self.url, {"status": "in_review", "reply": "Looking."}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status_label"], "In review")
        self.assertEqual(response.data["reply"], "Looking.")

    def test_put_is_not_allowed(self):
        response = self.admin_api.put(self.url, {"status": "done"}, format="json")
        self.assertEqual(response.status_code, 405)

    def test_soft_delete_is_for_admins_only(self):
        self.assertEqual(self.reporter_api.delete(self.url).status_code, 403)
        self.assertEqual(self.admin_api.delete(self.url).status_code, 204)
        self.assertFalse(BacklogItem.objects.exists())
        self.assertTrue(BacklogItem.all_objects.exists())
        self.assertEqual(self.reporter_api.get(self.url).status_code, 404)
