"""The screenshot is redrawn: reduced, without metadata, PNG or JPEG."""

from __future__ import annotations

import io

from django.test import SimpleTestCase
from PIL import Image

from tests.storage.helpers import image_bytes, override_tripaulx
from tripaulx.backlog.services.errors import ImageRejected
from tripaulx.backlog.services.images import normalize


def opened(content: bytes) -> Image.Image:
    return Image.open(io.BytesIO(content))


class NormalizeTests(SimpleTestCase):
    def test_small_png_stays_png_with_its_size(self):
        image = normalize(io.BytesIO(image_bytes(60, 30)))
        self.assertEqual((image.content_type, image.extension), ("image/png", "png"))
        self.assertEqual((image.width, image.height), (60, 30))
        self.assertEqual(opened(image.content).size, (60, 30))

    def test_reduced_to_the_storage_pixel_limit(self):
        with override_tripaulx(MAX_IMAGE_PIXELS=10_000):
            image = normalize(io.BytesIO(image_bytes(400, 200)))
        self.assertLessEqual(image.width * image.height, 10_000)
        self.assertAlmostEqual(image.width / image.height, 2, delta=0.05)

    def test_reduced_to_the_longest_side(self):
        with override_tripaulx(BACKLOG_SCREENSHOT_MAX_SIDE=100):
            image = normalize(io.BytesIO(image_bytes(400, 200)))
        self.assertEqual((image.width, image.height), (100, 50))

    def test_metadata_is_dropped(self):
        buffer = io.BytesIO()
        source = Image.new("RGB", (20, 20), (1, 2, 3))
        exif = Image.Exif()
        exif[0x010F] = "Acme Camera"
        source.save(buffer, format="JPEG", exif=exif)
        image = normalize(buffer)
        self.assertEqual(image.content_type, "image/jpeg")
        self.assertNotIn(b"Acme Camera", image.content)
        self.assertEqual(dict(opened(image.content).getexif()), {})

    def test_png_over_the_byte_limit_becomes_jpeg(self):
        noisy = Image.effect_noise((300, 300), 90).convert("RGB")
        buffer = io.BytesIO()
        noisy.save(buffer, format="PNG")
        with override_tripaulx(MAX_IMAGE_BYTES=60_000):
            image = normalize(buffer)
        self.assertEqual(image.extension, "jpg")
        self.assertLessEqual(len(image.content), 60_000)

    def test_too_many_input_pixels_is_refused_before_decoding(self):
        with (
            override_tripaulx(BACKLOG_SCREENSHOT_MAX_INPUT_PIXELS=100),
            self.assertRaises(ImageRejected),
        ):
            normalize(io.BytesIO(image_bytes(20, 20)))

    def test_not_an_image_and_unaccepted_formats_are_refused(self):
        with self.assertRaises(ImageRejected):
            normalize(io.BytesIO(b"not an image"))
        with self.assertRaises(ImageRejected):
            normalize(io.BytesIO(image_bytes(8, 8, fmt="GIF")))
