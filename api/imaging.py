"""Shared upload limits and image decoding for the API and the local receipt demo.

Dependency-light on purpose: the public API image installs neither torch nor the research package.
The frozen reference-comparison policy keeps its own decoder in research/reference_verification.py.
"""

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MAX_PIXELS = 16_000_000
FORMATS = ("PNG", "JPEG", "WEBP")


class ImageRejected(ValueError):
    """An upload outside the accepted formats or limits, with the HTTP status and a stable reason code."""

    def __init__(self, reason: str, status: int, message: str):
        super().__init__(message)
        self.reason = reason
        self.status = status


def decode_image(content: bytes) -> Image.Image:
    """Decode one still JPEG, PNG or WebP image, apply its EXIF orientation and return RGB."""
    if not content:
        raise ImageRejected("empty", 400, "Choose a nonempty image.")
    if len(content) > MAX_BYTES:
        raise ImageRejected("too_large", 413, "Choose an image no larger than 8 MiB.")
    try:
        with Image.open(BytesIO(content), formats=FORMATS) as image:
            if image.width * image.height > MAX_PIXELS:
                raise ImageRejected("too_large", 413, "Choose an image of at most 16 megapixels.")
            if getattr(image, "is_animated", False):
                raise ImageRejected("animated", 415, "Choose a single-frame JPEG, PNG or WebP image.")
            return ImageOps.exif_transpose(image).convert("RGB")
    except Image.DecompressionBombError as error:
        raise ImageRejected("too_large", 413, "Choose an image of at most 16 megapixels.") from error
    except ImageRejected:
        raise
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as error:
        raise ImageRejected("unreadable", 415, "Choose a readable JPEG, PNG or WebP image.") from error
