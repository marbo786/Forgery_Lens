import csv
import json

import pytest
from PIL import Image

from research.receipt.folds import freeze_folds
from research.receipt.scoring_contract import check_images, lock_run, seal_run, verify_run


def write_table(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return path


def read_table(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture
def source_data(tmp_path):
    images = tmp_path / "sources"
    images.mkdir()
    forms_images = tmp_path / "forms"
    forms_images.mkdir()

    def pair(index, *, dataset, split, root, group=None):
        rows = []
        for label_index, label in enumerate(("genuine", "manipulated")):
            key = f"{index}:{label}"
            name = f"{index}-{label}.png"
            Image.new("RGB", (2, 3), (index, label_index, 0)).save(root / name)
            rows.append({
                "sample_id": key, "source_document_id": str(index), "source_group": str(group or index),
                "split": split, "source_dataset": dataset, "label": label, "image_path": name,
            })
        return rows

    receipts = []
    for index in range(1, 31):
        split = "calibration" if index in {1, 16} else "train"
        receipts.extend(pair(index, dataset="cord" if index <= 15 else "sroie", split=split, root=images,
                             group=2 if index in {3, 17} else None))
    receipts.extend(pair(31, dataset="cord", split="test", root=images))
    receipts.extend(pair(32, dataset="wildreceipt", split="shifted_test", root=images))
    receipts.extend(pair(33, dataset="cord", split="quarantined", root=images))
    forms = pair(34, dataset="xfund", split="test", root=forms_images)
    return receipts, images, forms, forms_images


def test_group_folds_and_reserved_cohorts(tmp_path, source_data):
    receipts, images, forms, forms_images = source_data
    manifest = write_table(tmp_path / "receipts.csv", receipts)
    forms_manifest = write_table(tmp_path / "forms.csv", forms)
    output = tmp_path / "folds"
    freeze_folds(manifest, images, output, forms=forms_manifest, forms_root=forms_images)
    plan = read_table(output / "assignments.csv")
    seen = {}
    for row in plan:
        key = row["fold"], row["source_group"]
        assert seen.setdefault(key, row["role"]) == row["role"]
        if row["fold"] != "final":
            assert int(row["source_group"]) <= 30
    assert {seen["final", str(group)] for group in range(31, 35)} == {
        "test", "shifted_test", "quarantined", "xfund",
    }
    eligible = {row["sample_id"] for row in receipts[:60]}
    held = [row["sample_id"] for row in plan if row["role"] == "outer_test"]
    assert set(held) == eligible and len(held) == len(eligible)

    reordered = write_table(tmp_path / "reversed.csv", receipts[::-1])
    repeat = tmp_path / "repeat"
    freeze_folds(reordered, images, repeat, forms=forms_manifest, forms_root=forms_images)
    assert (repeat / "assignments.csv").read_bytes() == (output / "assignments.csv").read_bytes()


@pytest.mark.parametrize("same_group", [False, True])
def test_reject_cross_cohort_aliases(tmp_path, source_data, same_group):
    receipts, images, _, _ = source_data
    held = next(row for row in receipts if row["source_group"] == "31")
    if same_group:
        held["source_group"] = "1"
    else:
        with Image.open(images / receipts[0]["image_path"]) as image:
            image.save(images / held["image_path"], compress_level=0)
    manifest = write_table(tmp_path / "receipts.csv", receipts)
    with pytest.raises(ValueError, match="crosses"):
        freeze_folds(manifest, images, tmp_path / "folds")
    assert not (tmp_path / "folds").exists()


def test_blind_scoring_lock_and_seal(tmp_path, source_data):
    receipts, images, _, _ = source_data
    audit = tmp_path / "audit"
    freeze_folds(write_table(tmp_path / "receipts.csv", receipts), images, audit)
    hashes = {r["sample_id"]: r["file_sha256"] for r in read_table(audit / "image_hashes.csv")}
    reserved = [row for row in receipts if row["split"] == "test"]
    crosswalk = [{"score_id": f"{i:032x}", "sample_id": row["sample_id"]} for i, row in enumerate(reserved, 1)]
    blind = [{"score_id": row["score_id"], "image_sha256": hashes[row["sample_id"]]} for row in crosswalk]
    roster = write_table(tmp_path / "roster.csv", blind)
    mapping = write_table(tmp_path / "private.csv", crosswalk)
    staged = tmp_path / "blind"
    staged.mkdir()
    for raw, row in zip(reserved, crosswalk, strict=True):
        (staged / f"{row['score_id']}.image").write_bytes((images / raw["image_path"]).read_bytes())
    calibration, checkpoint = tmp_path / "calibration", tmp_path / "checkpoint"
    calibration.write_bytes(b"synthetic calibration")
    checkpoint.write_bytes(b"synthetic checkpoint")
    lock, seal = tmp_path / "lock.json", tmp_path / "seal.json"
    options = dict(fold="final", cohort="test", revision="a" * 40, preprocessing="fixture",
                   threshold_1=0.9, threshold_5=0.7)
    swapped = write_table(tmp_path / "swapped.csv", [dict(blind[0], image_sha256=blind[1]["image_sha256"]), blind[1]])
    with pytest.raises(ValueError, match="matching image hashes"):
        lock_run(swapped, mapping, audit / "fold_lock.json", checkpoint, calibration, lock, **options)
    lock_hash = lock_run(roster, mapping, audit / "fold_lock.json", checkpoint, calibration, lock, **options)
    assert check_images(roster, staged, lock, lock_hash) == {"verified_images": 2}
    first = {"score_id": blind[0]["score_id"], "status": "ok", "score": ".125"}
    second = {"score_id": blind[1]["score_id"], "status": "unsupported", "score": ""}
    scores = write_table(tmp_path / "scores.csv", [first])
    with pytest.raises(ValueError, match="every locked input"):
        seal_run(roster, scores, lock, lock_hash, seal)
    write_table(scores, [dict(first, score="nan"), second])
    with pytest.raises(ValueError, match="finite"):
        seal_run(roster, scores, lock, lock_hash, seal)
    write_table(scores, [first, second])
    seal_hash = seal_run(roster, scores, lock, lock_hash, seal)
    assert verify_run(roster, scores, lock, lock_hash, seal, seal_hash, mapping)["statuses"] == {
        "ok": 1, "unsupported": 1, "failed": 0,
    }
    mapping.write_text(mapping.read_text().replace("31:", "32:"), encoding="utf-8")
    with pytest.raises(ValueError, match="crosswalk differs"):
        verify_run(roster, scores, lock, lock_hash, seal, seal_hash, mapping)
    write_table(scores, [dict(first, score=".75"), second])
    with pytest.raises(ValueError, match="sealed run"):
        verify_run(roster, scores, lock, lock_hash, seal, seal_hash, mapping)
    (staged / f"{blind[0]['score_id']}.image").write_bytes(b"changed")
    with pytest.raises(ValueError, match="locked bytes"):
        check_images(roster, staged, lock, lock_hash)
    assert json.loads(lock.read_bytes())["thresholds"] == {"0.01": 0.9, "0.05": 0.7}
