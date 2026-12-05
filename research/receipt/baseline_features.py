"""Fixed document features for the DCT and JPEG recompression controls."""

from io import BytesIO

import numpy as np
from PIL import Image
from scipy.fft import dctn


MAX_SIDE = 1024
JPEG_QUALITY = 90
BLOCK = 8


def document_features(image):
    image = image.convert("L")
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    pixels = np.asarray(image, dtype=np.float32) / 255
    height, width = pixels.shape
    padded = np.pad(pixels, ((0, -height % BLOCK), (0, -width % BLOCK)), mode="edge")
    h, w = padded.shape
    blocks = padded.reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK).transpose(0, 2, 1, 3)
    coefficients = np.abs(dctn(blocks, axes=(-2, -1), norm="ortho")[..., :4, :4]).reshape(-1, 16)[:, 1:]
    dct = np.concatenate((coefficients.mean(axis=0), coefficients.std(axis=0),
                          np.quantile(coefficients, .9, axis=0)))

    encoded = BytesIO()
    image.save(encoded, format="JPEG", quality=JPEG_QUALITY)
    with Image.open(encoded) as recompressed:
        error = np.abs(pixels - np.asarray(recompressed, dtype=np.float32) / 255)
    padded_error = np.pad(error, ((0, -height % BLOCK), (0, -width % BLOCK)), mode="edge")
    block_error = padded_error.reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK).mean(axis=(1, 3))
    ela = np.concatenate([
        [values.mean(), values.std(), *np.quantile(values, (.5, .9, .99)), values.max()]
        for values in (error, block_error)
    ])
    return dct, ela
