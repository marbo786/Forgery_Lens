from io import BytesIO

import pytest
from PIL import Image

from api import imaging
from api.imaging import ImageRejected, decode_image


def encoded(size=(10, 20), fmt="PNG", **options):
    buffer = BytesIO()
    Image.new("RGB", size, "white").save(buffer, format=fmt, **options)
    return buffer.getvalue()


def test_decodes_to_rgb_with_exif_orientation():
    exif = Image.Exif()
    exif[274] = 6
    image = decode_image(encoded(fmt="JPEG", exif=exif))
    assert image.mode == "RGB" and image.size == (20, 10)


@pytest.mark.parametrize(("content", "reason", "status"), [
    (b"", "empty", 400),
    (b"not an image", "unreadable", 415),
    (encoded(fmt="GIF"), "unreadable", 415),
])
def test_rejects_unusable_uploads(content, reason, status):
    with pytest.raises(ImageRejected) as rejected:
        decode_image(content)
    assert (rejected.value.reason, rejected.value.status) == (reason, status)
    assert isinstance(rejected.value, ValueError)


def test_rejects_animation_and_limits(monkeypatch):
    buffer = BytesIO()
    frame = Image.new("RGB", (8, 8))
    frame.save(buffer, format="PNG", save_all=True, append_images=[Image.new("RGB", (8, 8), "red")])
    with pytest.raises(ImageRejected) as animated:
        decode_image(buffer.getvalue())
    assert animated.value.reason == "animated"

    monkeypatch.setattr(imaging, "MAX_PIXELS", 199)
    with pytest.raises(ImageRejected) as pixels:
        decode_image(encoded())
    assert (pixels.value.reason, pixels.value.status) == ("too_large", 413)

    monkeypatch.setattr(imaging, "MAX_BYTES", 10)
    with pytest.raises(ImageRejected) as size:
        decode_image(encoded())
    assert (size.value.reason, size.value.status) == ("too_large", 413)
