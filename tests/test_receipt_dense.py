import csv
import json
from types import SimpleNamespace

import pytest

pytest.importorskip("torch")

import numpy as np
import torch
from PIL import Image

from research.receipt import dense

FIELDS = ("sample_id", "label", "image_path", "mask_path", "source_group", "source_dataset", "split")


def write_pair(root, spec, split="train", size=(300, 260)):
    rng = np.random.default_rng(int(spec))
    original = rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)
    edit, mask = original.copy(), np.zeros(original.shape[:2], np.uint8)
    edit[100:160, 120:190] = 255 - edit[100:160, 120:190]
    mask[100:160, 120:190] = 255
    for name, pixels in ((f"{spec}-o.png", original), (f"{spec}-e.png", edit), (f"{spec}-m.png", mask)):
        Image.fromarray(pixels).save(root / name)
    group = f"cord:{spec}"
    return [
        {"sample_id": f"{spec}:original", "label": "genuine", "image_path": f"{spec}-o.png", "mask_path": "",
         "source_group": group, "source_dataset": "cord", "split": split},
        {"sample_id": f"{spec}:edited", "label": "manipulated", "image_path": f"{spec}-e.png",
         "mask_path": f"{spec}-m.png", "source_group": group, "source_dataset": "cord", "split": split},
    ]


def write_manifest(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_training_tiles_differ_only_inside_the_edit(tmp_path):
    rows = write_pair(tmp_path, "1") + write_pair(tmp_path, "2")
    x, y, pairs = dense.training_crops(rows, tmp_path, seed=0)
    assert pairs == 2 and len(y) % 3 == 0 and len(y) > 0
    assert torch.equal(y.view(-1, 3), torch.tensor([[1., 0., 0.]]).expand(len(y) // 3, 3))
    edited, matched = x[0::3], x[1::3]
    assert (edited != matched).flatten(1).any(1).all()  # every positive tile contains edited pixels


def test_unpaired_specs_are_rejected(tmp_path):
    rows = write_pair(tmp_path, "1")[:1]
    with pytest.raises(ValueError, match="pair"):
        list(dense.matched_pairs(rows))


def test_tiles_cover_the_whole_receipt():
    origins = dense.tile_origins(300, 130)
    side = dense.RECIPE["side"]
    assert max(x for x, _ in origins) + side == 300 and max(y for _, y in origins) + side == 130
    assert dense.tile_origins(50, 40) == [(0, 0)]


def test_predict_returns_a_box_inside_the_image():
    model = dense.DenseDetector().eval()
    image = Image.fromarray(np.random.default_rng(0).integers(0, 255, (150, 230, 3), dtype=np.uint8))
    logit, box = dense.predict(model, image)
    assert np.isfinite(logit)
    assert 0 <= box[0] < box[2] <= 230 and 0 <= box[1] < box[3] <= 150


def test_reserved_splits_need_a_matching_lock(tmp_path):
    fit = {"checkpoint_sha256": "a" * 64, "code_sha256": "b" * 64}
    dense.check_lock(None, fit, "validation")
    with pytest.raises(ValueError, match="lock"):
        dense.check_lock(None, fit, "test")
    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"checkpoints": {"seed-42": "c" * 64}, "code_sha256": "b" * 64}))
    with pytest.raises(ValueError, match="not covered"):
        dense.check_lock(lock, fit, "shifted_test")
    lock.write_text(json.dumps({"checkpoints": {"seed-42": "a" * 64}, "code_sha256": "b" * 64}))
    dense.check_lock(lock, fit, "shifted_test")


def test_train_and_score_end_to_end(tmp_path, monkeypatch):
    rows = [row for spec in ("1", "2", "3") for row in write_pair(tmp_path, spec)]
    rows += write_pair(tmp_path, "4", split="validation")
    manifest = tmp_path / "manifest.csv"
    write_manifest(manifest, rows)
    weights = tmp_path / "init.pth"
    torch.save(dense.mobilenet_v3_small().state_dict(), weights)
    monkeypatch.setitem(dense.RECIPE, "crops_per_pair", 2)
    run = tmp_path / "seed-1"
    dense.train(SimpleNamespace(manifest=manifest, root=tmp_path, weights=weights, seed=1, epochs=1,
                                threads=1, output=run))
    fit = json.loads((run / "fit.json").read_text())
    assert fit["mode"] == "dense" and fit["training_pairs"] == 3 and fit["parameters"] == 927585
    scores = tmp_path / "validation.csv"
    dense.score(SimpleNamespace(checkpoint=run, root=tmp_path, manifest=manifest, split="validation",
                                lock=None, output=scores))
    with scores.open(newline="") as stream:
        written = list(csv.DictReader(stream))
    assert [row["label"] for row in written] == ["0", "1"] and written[1]["hit"] in {"0", "1"}
    with pytest.raises(ValueError, match="lock"):
        dense.score(SimpleNamespace(checkpoint=run, root=tmp_path, manifest=manifest, split="test",
                                    lock=None, output=tmp_path / "test.csv"))
