"""Sending a request: the encrypted screenshot, the number and the refusals."""

from __future__ import annotations

from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile

from tests.storage.helpers import override_tripaulx
from tripaulx.backlog.models import BacklogItem
from tripaulx.storage import crypto

from .helpers import ITEMS, PNG_MAGIC, BacklogTestCase


class SubmitTests(BacklogTestCase):
    def test_stores_the_screenshot_encrypted_with_the_page_data(self):
        response = self.send(self.reporter)

        self.assertEqual(response.status_code, 201, response.data)
        item = BacklogItem.objects.get()
        self.assertEqual(item.number, 1)
        self.assertEqual(item.created_by, self.reporter)
        self.assertEqual(item.created_by_label, "Ana Souza")
        self.assertEqual(item.page_url, "/orders?page=2")
        self.assertEqual(item.context, {"viewport": [1440, 900], "dpr": 2})
        self.assertEqual((item.screenshot_width, item.screenshot_height), (60, 30))
        self.assertTrue(response.data["has_screenshot"])
        ((key, stored),) = self.bucket.items()
        self.assertIn(f"/backlog/{item.id}/", key)
        self.assertTrue(stored.startswith(crypto.MAGIC))
        self.assertNotIn(PNG_MAGIC, stored)

    def test_number_is_sequential_and_never_reused(self):
        self.send(self.reporter, screenshot=False)
        self.send(self.admin, screenshot=False)
        BacklogItem.objects.get(number=2).delete()
        self.send(self.reporter, screenshot=False)
        self.assertEqual(
            sorted(BacklogItem.all_objects.values_list("number", flat=True)), [1, 2, 3]
        )

    def test_without_master_key_screenshot_is_503_and_text_goes_through(self):
        with override_tripaulx(FILE_ENCRYPTION_KEY=""):
            response = self.send(self.reporter)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(self.bucket, {})
            self.assertFalse(BacklogItem.objects.exists())
            response = self.send(self.reporter, screenshot=False)
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.data["has_screenshot"])

    def test_absolute_page_url_is_refused(self):
        for url in ("https://attacker.example/x", "//attacker.example/x"):
            response = self.send(self.reporter, page_url=url)
            self.assertEqual(response.status_code, 400, url)
        self.assertFalse(BacklogItem.objects.exists())

    def test_screenshot_that_is_not_an_image_is_400(self):
        data = {
            "kind": "fix",
            "description": "x",
            "screenshot": SimpleUploadedFile("x.png", b"not an image", "image/png"),
        }
        response = self.reporter_api.post(ITEMS, data, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(BacklogItem.objects.exists())
        self.assertEqual(self.bucket, {})

    def test_screenshot_over_the_limit_is_400(self):
        with override_tripaulx(BACKLOG_SCREENSHOT_MAX_BYTES=50):
            response = self.send(self.reporter)
        self.assertEqual(response.status_code, 400)
        self.assertIn("limit", response.data["detail"])
        self.assertFalse(BacklogItem.objects.exists())

    def test_description_and_kind_are_required(self):
        response = self.reporter_api.post(ITEMS, {"kind": "bug"}, format="multipart")
        self.assertEqual(response.status_code, 400)
        response = self.send(self.reporter, screenshot=False, kind="unknown")
        self.assertEqual(response.status_code, 400)

    def test_failed_insert_discards_the_stored_screenshot(self):
        with (
            patch(
                "tripaulx.backlog.services.items.BacklogItem.objects.create",
                side_effect=RuntimeError("boom"),
            ),
            self.assertRaises(RuntimeError),
        ):
            self.send(self.reporter)
        self.assertEqual(self.bucket, {})
