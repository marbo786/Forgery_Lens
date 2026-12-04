"""End-to-end run of the receipt study pipeline on a tiny synthetic dataset.

The published numbers come from protocol -> study -> retrospective on private AIForge data. This exercises the
same code path on generated receipts with a randomly initialized backbone, so changes that break a stage (or the
hand-offs between them) fail here instead of on the next private rerun. The metrics themselves are meaningless.
"""

import pytest

pytest.importorskip("torch")
pytest.importorskip("sklearn")

import csv
import json
from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import torch
from PIL import Image
from torchvision.models import mobilenet_v3_small

from research.manifest import file_sha256
from research.receipt import retrospective, study
from research.receipt.model import MODES, train
from research.receipt.protocol import freeze, verify_groups

SIZE = (240, 180)
EDIT = (150, 100, 200, 140)  # x0, y0, x1, y1: one edited field per receipt


def calibration_bound(source):
    """protocol.freeze moves a training source to calibration when this holds."""
    return int(sha256(f"forgerylens-calibration-v1:{source}".encode()).hexdigest()[:8], 16) % 5 == 0


def training_sources(calibration=3, train=6):
    names = (f"train-{index}" for index in range(10_000))
    chosen = {"calibration": [], "train": []}
    for name in names:
        role = "calibration" if calibration_bound(name) else "train"
        if len(chosen[role]) < (calibration if role == "calibration" else train):
            chosen[role].append(name)
        if len(chosen["calibration"]) == calibration and len(chosen["train"]) == train:
            return chosen["calibration"] + chosen["train"]
    raise AssertionError("not enough source names")


def write_pair(root, source, seed):
    rng = np.random.default_rng(seed)
    # Distinct, smooth-ish textures so no two originals look like perceptual duplicates.
    base = rng.integers(0, 256, (SIZE[1] // 10, SIZE[0] // 10, 3), dtype=np.uint8)
    original = Image.fromarray(base).resize(SIZE, Image.Resampling.BILINEAR)
    edited = original.copy()
    x0, y0, x1, y1 = EDIT
    edited.paste(Image.fromarray(rng.integers(0, 256, (y1 - y0, x1 - x0, 3), dtype=np.uint8)), (x0, y0))
    mask = Image.new("L", SIZE)
    mask.paste(255, EDIT)
    names = {kind: f"{source}-{kind}.png" for kind in ("original", "edited", "mask")}
    original.save(root / names["original"])
    edited.save(root / names["edited"])
    mask.save(root / names["mask"])
    return names


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp("receipts") / "images"
    root.mkdir()
    splits = {"train": training_sources(), **{split: [f"{split}-{index}" for index in range(4)]
                                               for split in ("validation", "test", "shifted_test")}}
    rows = []
    for split, sources in splits.items():
        for source in sources:
            names = write_pair(root, source, int(sha256(source.encode()).hexdigest()[:8], 16))
            common = {"source_document_id": source, "source_dataset": "cord" if split != "shifted_test" else "wild",
                      "split": split, "image_width": SIZE[0], "image_height": SIZE[1]}
            rows.append({**common, "sample_id": f"{source}:genuine", "label": "genuine", "generator": "",
                         "image_path": names["original"], "mask_path": "", "original_image_path": ""})
            rows.append({**common, "sample_id": f"{source}:manipulated", "label": "manipulated",
                         "generator": "fixture", "image_path": names["edited"], "mask_path": names["mask"],
                         "original_image_path": names["original"]})
    historical = root / "manifest-historical.csv"
    with historical.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    protocol = root.parent / "protocol"
    freeze(historical, root, protocol)
    torch.manual_seed(0)
    weights = root.parent / "mobilenet_v3_small-random.pth"
    torch.save(mobilenet_v3_small().state_dict(), weights)
    return SimpleNamespace(root=root, manifest=protocol / "manifest.csv", weights=weights, work=root.parent)


def test_protocol_assigns_calibration_and_keeps_groups_within_roles(dataset):
    verify_groups(dataset.manifest)
    with dataset.manifest.open(newline="", encoding="utf-8") as stream:
        roles = {(row["source_group"], row["split"]) for row in csv.DictReader(stream)}
    counts = {role: sum(1 for _, split in roles if split == role) for _, role in roles}
    assert counts == {"train": 6, "calibration": 3, "validation": 4, "test": 4, "shifted_test": 4}


def test_training_repeats_exactly_from_its_seed(dataset):
    args = dict(manifest=dataset.manifest, root=dataset.root, weights=dataset.weights, mode="residual",
                fraction=1., epochs=1, threads=2, batch_size=8)
    digests = []
    for name, seed in (("first", 42), ("repeat", 42), ("other-seed", 17)):
        output = dataset.work / f"seeded-{name}"
        train(SimpleNamespace(**args, seed=seed, output=output))
        fit = json.loads((output / "fit.json").read_text(encoding="utf-8"))
        assert fit["deterministic_algorithms"]
        weights = torch.load(output / "model.pt", weights_only=True)
        digests.append(sha256(b"".join(value.numpy().tobytes() for value in weights.values())).hexdigest())
    assert digests[0] == digests[1] != digests[2]


def test_study_then_retrospective(dataset):
    torch.set_num_threads(2)
    output = dataset.work / "study"
    study.run(SimpleNamespace(manifest=dataset.manifest, root=dataset.root, weights=dataset.weights,
                              output=output, epochs=1, threads=2, batch_size=8, seeds=[42, 17, 71],
                              modes=list(MODES), curve=False, stress_sources=0))
    matrix = json.loads((output / "matrix.json").read_text(encoding="utf-8"))
    assert set(matrix) == set(MODES)
    for mode, summary in matrix.items():
        assert [entry["seed"] for entry in summary["seeds"]] == [42, 17, 71]
        assert 0 <= summary["mean_auroc"] <= 1
        fit = json.loads((output / f"{mode}-42" / "fit.json").read_text(encoding="utf-8"))
        assert fit["training_manifest_sha256"] == file_sha256(dataset.manifest)
        assert fit["initial_weights_sha256"] == file_sha256(dataset.weights)
        assert fit["checkpoint_sha256"] == file_sha256(output / f"{mode}-42" / "model.pt")
    for mode in set(MODES) - {"full"}:
        assert (output / f"{mode}-42" / "paired-vs-full.json").is_file()

    frozen = dataset.work / "retrospective"
    retrospective.run(SimpleNamespace(manifest=dataset.manifest, root=dataset.root, study=output, output=frozen,
                                      threads=2, batch_size=8))
    lock = json.loads((frozen / "freeze.json").read_text(encoding="utf-8"))
    best = max(MODES, key=lambda mode: (matrix[mode]["mean_auroc"], matrix[mode]["mean_ap"]))
    assert lock["configuration"] == best and lock["seed"] == 42
    assert lock["checkpoint_sha256"] == file_sha256(output / f"{best}-42" / "model.pt")
    assert set(lock["operating_points"]) >= {"0.05"}
    for split in ("test", "shifted_test"):
        report = json.loads((frozen / f"{split}.json").read_text(encoding="utf-8"))
        assert report["documents"] == 8 and report["source_groups"] == 4
        assert 0 <= report["auroc"] <= 1
        assert report["calibration_sha256"] == lock["calibration_sha256"]
