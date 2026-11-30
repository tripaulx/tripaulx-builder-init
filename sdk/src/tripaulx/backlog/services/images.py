"""The screenshot the browser sent, reduced and clean, ready to be encrypted.

The image is ALWAYS redrawn here and never passed along:

- opened only in the accepted formats (every extra decoder is attack surface);
- measured from the HEADER before decoding (a flat 20000x20000 PNG fits in a
  few KB and only "explodes" when drawn);
- reduced to the limits of the storage image door, since a screen captured at
  2x easily exceeds them;
- saved from scratch without metadata.

Screens stay PNG (sharp text edges); a PNG above the byte limit falls back to
JPEG.
"""

from __future__ import annotations

from dataclasses import dataclass
import io
import math
from typing import Any
import warnings

from django.utils.translation import gettext as _

from tripaulx.storage.conf import app_settings as storage_settings
from tripaulx.storage.exceptions import missing_dependency

from ..conf import app_settings
from .errors import ImageRejected

#: Formats the decoder accepts.
INPUT_FORMATS = ("PNG", "JPEG", "WEBP")

#: JPEG qualities, best first; the first one under the byte limit wins.
JPEG_QUALITIES = (85, 75, 65, 55)


@dataclass(frozen=True)
class NormalizedImage:
    """The image ready for the bucket: bytes, type and final dimensions."""

    content: bytes
    content_type: str
    extension: str
    width: int
    height: int


def normalize(file: Any) -> NormalizedImage:
    """Read ``file``, reduce it and save it again without metadata.

    Raises :class:`ImageRejected` for a file that is not an accepted image,
    has too many pixels, or does not fit the byte limit at the lowest quality.
    """
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise missing_dependency("pillow") from exc

    unreadable = _("The image could not be read. Send a PNG, JPEG or WebP file.")
    file.seek(0)
    with warnings.catch_warnings():
        # Pillow's bomb warning becomes an error: its limit is a second net,
        # the first one is the pixel check below.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(file, formats=INPUT_FORMATS) as original:
                _check_pixels(*original.size)
                keep_png = original.format == "PNG"
                image = original.copy()
        except ImageRejected:
            raise
        except (
            UnidentifiedImageError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            OSError,
            SyntaxError,
            ValueError,
            EOFError,
        ) as exc:
            raise ImageRejected(unreadable) from exc

    try:
        image = image.convert("RGBA" if _is_translucent(image) else "RGB")
        size = _target_size(*image.size)
        if size != image.size:
            image = image.resize(size, Image.Resampling.LANCZOS)
    except (OSError, ValueError) as exc:
        raise ImageRejected(unreadable) from exc
    image.info = {}
    return _save(image, keep_png)


def _check_pixels(width: int, height: int) -> None:
    limit = app_settings.BACKLOG_SCREENSHOT_MAX_INPUT_PIXELS
    if width * height > limit:
        raise ImageRejected(
            _(
                "The image is too large: %(width)dx%(height)d pixels. The limit "
                "is %(megapixels)s megapixels."
            )
            % {"width": width, "height": height, "megapixels": f"{limit / 1e6:g}"}
        )


def _is_translucent(image: Any) -> bool:
    """Whether the image has a pixel that is REALLY transparent."""
    if image.mode in ("RGBA", "LA", "PA"):
        return image.getchannel("A").getextrema()[0] < 255
    return "transparency" in image.info


def _target_size(width: int, height: int) -> tuple[int, int]:
    """Largest size within the side limit and the storage pixel limit."""
    side = app_settings.BACKLOG_SCREENSHOT_MAX_SIDE
    pixels = storage_settings.MAX_IMAGE_PIXELS
    scale = min(1.0, side / max(width, height), math.sqrt(pixels / (width * height)))
    if scale >= 1.0:
        return width, height
    return max(1, int(width * scale)), max(1, int(height * scale))


def _save(image: Any, keep_png: bool) -> NormalizedImage:
    """Save in the first format that fits the storage image byte limit."""
    limit = storage_settings.MAX_IMAGE_BYTES
    if keep_png:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", compress_level=6)
        if buffer.tell() <= limit:
            return _ready(buffer, "image/png", "png", image)
    if image.mode == "RGBA":
        image = _flatten(image)
    for quality in JPEG_QUALITIES:
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        if buffer.tell() <= limit:
            return _ready(buffer, "image/jpeg", "jpg", image)
    raise ImageRejected(
        _("The image is still too large after being reduced. Crop a smaller area.")
    )


def _flatten(image: Any) -> Any:
    """Paint an RGBA image over white (JPEG has no transparency)."""
    from PIL import Image

    background = Image.new("RGB", image.size, (255, 255, 255))
    background.paste(image, mask=image.getchannel("A"))
    return background


def _ready(
    buffer: io.BytesIO, kind: str, extension: str, image: Any
) -> NormalizedImage:
    width, height = image.size
    return NormalizedImage(
        content=buffer.getvalue(),
        content_type=kind,
        extension=extension,
        width=width,
        height=height,
    )
