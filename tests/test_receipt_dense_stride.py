import json

import numpy as np
import pytest

pytest.importorskip("torch")

from PIL import Image

from research.manifest import file_sha256
from research.receipt import dense, dense_stride


def test_coarser_stride_scores_fewer_tiles_inside_the_image():
    model = dense.DenseDetector().eval()
    image = Image.fromarray(np.random.default_rng(0).integers(0, 255, (300, 500, 3), dtype=np.uint8))
    _, box, coarse = dense_stride.predict(model, image)
    _, _, fine = dense_stride.predict(model, image, stride=dense.RECIPE["inference_stride"])
    assert coarse < fine
    assert 0 <= box[0] < box[2] <= image.width and 0 <= box[1] < box[3] <= image.height


def test_reserved_splits_need_the_stride_lock(tmp_path):
    fit = {"checkpoint_sha256": "abc"}
    dense_stride.check_lock(None, fit, "validation")
    with pytest.raises(ValueError):
        dense_stride.check_lock(None, fit, "test")
    lock = tmp_path / "lock.json"
    record = {"checkpoints": {"seed-1": "abc"}, "stride": dense_stride.STRIDE,
              "code_sha256": file_sha256(dense_stride.Path(dense_stride.__file__))}
    lock.write_text(json.dumps(record), encoding="utf-8")
    dense_stride.check_lock(lock, fit, "shifted_test")
    lock.write_text(json.dumps(record | {"stride": 56}), encoding="utf-8")
    with pytest.raises(ValueError):
        dense_stride.check_lock(lock, fit, "test")
