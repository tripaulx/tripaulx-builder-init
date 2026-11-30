"""Shared setup of the backlog tests (no network: the bucket is a dict)."""

from __future__ import annotations

import io
from typing import Any
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile

from tests.storage.helpers import CREDENTIALS, KEY, image_bytes, override_tripaulx
from tripaulx.accounts.models import Role
from tripaulx.backlog.models import BacklogSettings
from tripaulx.core.testing import TenantAPITestCase
from tripaulx.storage.client import reset_client

API = "/api/v1/backlog/"
ITEMS = f"{API}items/"
SETTINGS = f"{API}settings/"
PASSWORD = "test-password"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class BacklogTestCase(TenantAPITestCase):
    """An admin, a reporter and a plain member, with an encrypting bucket."""

    def setUp(self) -> None:
        super().setUp()
        self.enterContext(override_tripaulx(**CREDENTIALS, FILE_ENCRYPTION_KEY=KEY))
        reset_client()
        self.addCleanup(reset_client)
        self.bucket: dict[str, bytes] = {}
        client = MagicMock()
        client.upload_fileobj.side_effect = lambda body, _bucket, key, **kw: (
            self.bucket.__setitem__(key, body.read())
        )
        client.get_object.side_effect = lambda Bucket, Key: {  # noqa: N803
            "Body": io.BytesIO(self.bucket[Key])
        }
        client.delete_object.side_effect = lambda Bucket, Key: (  # noqa: N803
            self.bucket.pop(Key, None)
        )
        self.enterContext(
            patch("tripaulx.storage.client.get_client", return_value=client)
        )

        self.admin = self.make_user(
            "admin@example.com", role=Role.ADMIN, first_name="Bea"
        )
        self.reporter = self.make_user(
            "reporter@example.com", first_name="Ana", last_name="Souza"
        )
        self.other = self.make_user("other@example.com")
        settings = BacklogSettings.load()
        settings.reporters.add(self.reporter)
        settings.notified_users.add(self.admin)
        self.admin_api = self.api_client(self.admin)
        self.reporter_api = self.api_client(self.reporter)

    def send(self, user: Any, screenshot: bool = True, **fields: Any) -> Any:
        """Send a request as ``user`` and run the on-commit notifications."""
        data = {
            "kind": "bug",
            "description": "The save button does not respond.",
            "page_url": "/orders?page=2",
            "page_title": "Orders list",
            "context": '{"viewport": [1440, 900], "dpr": 2}',
            **fields,
        }
        if screenshot:
            data["screenshot"] = SimpleUploadedFile(
                "crop.png", image_bytes(60, 30), "image/png"
            )
        with self.captureOnCommitCallbacks(execute=True):
            return self.api_client(user).post(ITEMS, data, format="multipart")
