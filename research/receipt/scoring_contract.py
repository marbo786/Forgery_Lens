"""Lock a blind scoring roster and seal complete predictions before evaluation."""

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from math import isfinite
from pathlib import Path
import re

from research.manifest import file_sha256, resolve_image


INPUT_FIELDS = ("score_id", "image_sha256")
PREDICTION_FIELDS = ("score_id", "status", "score")
STATUSES = {"ok", "unsupported", "failed"}
EVALUATION_ROLES = {"outer_test", "inner_validation", "test", "shifted_test", "xfund"}


def read_csv(path, fields):
    content = path.read_bytes()
    reader = csv.DictReader(StringIO(content.decode("utf-8-sig"), newline=""))
    if tuple(reader.fieldnames or ()) != fields:
        raise ValueError("Unexpected CSV columns in the blind scoring contract")
    rows = {}
    for row in reader:
        score_id = row["score_id"] or ""
        if None in row or None in row.values() or not re.fullmatch(r"[0-9a-f]{32}", score_id) or score_id in rows:
            raise ValueError("Each row needs a unique opaque score ID and complete fields")
        rows[score_id] = row
    if not rows:
        raise ValueError("The scoring table is empty")
    return rows, sha256(content).hexdigest()


def read_roster(path):
    rows, digest = read_csv(path, INPUT_FIELDS)
    if any(not re.fullmatch(r"[0-9a-f]{64}", row["image_sha256"]) for row in rows.values()):
        raise ValueError("Each input needs an encoded image SHA-256")
    return rows, digest


def check_images(roster, image_root, lock, lock_sha256):
    frozen = check_record(lock, lock_sha256)
    rows, roster_digest = read_roster(roster)
    if frozen.get("roster_sha256") != roster_digest:
        raise ValueError("The blind roster differs from the locked run")
    root = image_root.resolve()
    for score_id, row in rows.items():
        if file_sha256(resolve_image(root, f"{score_id}.image")) != row["image_sha256"]:
            raise ValueError("A staged image differs from the locked bytes")
    return {"verified_images": len(rows)}


def write_record(path, record):
    content = (json.dumps(record, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(content)
    return sha256(content).hexdigest()


def check_record(path, expected_sha256):
    content = path.read_bytes()
    if sha256(content).hexdigest() != expected_sha256:
        raise ValueError("The record differs from its recorded SHA-256")
    return json.loads(content)


def check_cohort(roster, crosswalk, fold_lock, fold, cohort):
    content = fold_lock.read_bytes()
    frozen = json.loads(content)
    if frozen.get("protocol") != "receipt-group-folds-v1" or cohort not in EVALUATION_ROLES:
        raise ValueError("Select a held-out role from an audited fold lock")
    assignments = fold_lock.with_name("assignments.csv").read_bytes()
    inventory = fold_lock.with_name("image_hashes.csv").read_bytes()
    if (sha256(assignments).hexdigest() != frozen["assignments_sha256"]
            or sha256(inventory).hexdigest() != frozen["image_hashes_sha256"]):
        raise ValueError("The private cohort tables differ from the fold lock")
    ids = {row["sample_id"] for row in csv.DictReader(StringIO(assignments.decode("utf-8")))
           if row["fold"] == fold and row["role"] == cohort}
    images = {row["sample_id"]: row["file_sha256"] for row in csv.DictReader(StringIO(inventory.decode("utf-8")))}
    mapping, crosswalk_digest = read_csv(crosswalk, ("score_id", "sample_id"))
    sample_ids = [row["sample_id"] for row in mapping.values()]
    if (mapping.keys() != roster.keys() or len(sample_ids) != len(ids) or set(sample_ids) != ids
            or any(roster[key]["image_sha256"] != images.get(row["sample_id"]) for key, row in mapping.items())):
        raise ValueError("The blind roster must contain the entire selected cohort with matching image hashes")
    return sha256(content).hexdigest(), crosswalk_digest


def lock_run(roster, crosswalk, fold_lock, checkpoint, calibration, output, *, fold, cohort, revision,
             preprocessing, threshold_1, threshold_5):
    if not cohort.strip() or not preprocessing.strip() or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Specify a cohort, preprocessing, and a full Git revision")
    if not all(map(isfinite, (threshold_1, threshold_5))) or threshold_1 < threshold_5:
        raise ValueError("The frozen thresholds must be finite and the 1% cutoff at least as high as the 5% cutoff")
    rows, digest = read_roster(roster)
    fold_digest, crosswalk_digest = check_cohort(rows, crosswalk, fold_lock, fold, cohort)
    return write_record(output, {
        "contract": "receipt-blind-scoring-v1",
        "fold": fold,
        "cohort": cohort,
        "revision": revision,
        "preprocessing": preprocessing,
        "roster_sha256": digest,
        "crosswalk_sha256": crosswalk_digest,
        "documents": len(rows),
        "fold_lock_sha256": fold_digest,
        "checkpoint_sha256": file_sha256(checkpoint),
        "calibration_sha256": file_sha256(calibration),
        "positive_rule": "score > threshold",
        "thresholds": {"0.01": threshold_1, "0.05": threshold_5},
        "failure_policy": "unsupported and failed rows remain in coverage denominators and never flag",
    })


def checked_predictions(roster, predictions, lock, lock_sha256):
    frozen = check_record(lock, lock_sha256)
    inputs, roster_digest = read_roster(roster)
    if (frozen.get("contract") != "receipt-blind-scoring-v1"
            or frozen.get("roster_sha256") != roster_digest or frozen.get("documents") != len(inputs)):
        raise ValueError("The blind roster differs from the locked run")
    output, digest = read_csv(predictions, PREDICTION_FIELDS)
    if output.keys() != inputs.keys():
        raise ValueError("Predictions must account for every locked input exactly once")
    counts = dict.fromkeys(sorted(STATUSES), 0)
    for row in output.values():
        status = row["status"]
        if status not in STATUSES:
            raise ValueError("Invalid prediction status")
        if status == "ok":
            if not isfinite(float(row["score"])):
                raise ValueError("Successful predictions need a finite score")
        elif row["score"]:
            raise ValueError("Unscored inputs need a blank score")
        counts[status] += 1
    return {"lock_sha256": lock_sha256, "predictions_sha256": digest, "statuses": counts}


def seal_run(roster, predictions, lock, lock_sha256, output):
    return write_record(output, checked_predictions(roster, predictions, lock, lock_sha256))


def verify_run(roster, predictions, lock, lock_sha256, seal, seal_sha256, crosswalk):
    recorded = check_record(seal, seal_sha256)
    if recorded != checked_predictions(roster, predictions, lock, lock_sha256):
        raise ValueError("The predictions differ from the sealed run")
    if file_sha256(crosswalk) != check_record(lock, lock_sha256)["crosswalk_sha256"]:
        raise ValueError("The private crosswalk differs from the locked run")
    return recorded


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    lock_parser = sub.add_parser("lock")
    for name in ("roster", "crosswalk", "fold_lock", "checkpoint", "calibration", "output"):
        lock_parser.add_argument(name, type=Path)
    for name in ("fold", "cohort", "revision", "preprocessing"):
        lock_parser.add_argument("--" + name, required=True)
    for suffix in ("1", "5"):
        lock_parser.add_argument("--threshold-" + suffix, type=float, required=True)
    images = sub.add_parser("check-images")
    for name in ("roster", "image_root", "lock"):
        images.add_argument(name, type=Path)
    images.add_argument("lock_sha256")
    for action in ("seal", "verify"):
        validation = sub.add_parser(action)
        for name in ("roster", "predictions", "lock"):
            validation.add_argument(name, type=Path)
        validation.add_argument("lock_sha256")
        if action == "seal":
            validation.add_argument("output", type=Path)
        else:
            validation.add_argument("seal", type=Path)
            validation.add_argument("seal_sha256")
            validation.add_argument("crosswalk", type=Path)
    args = vars(parser.parse_args())
    action = args.pop("action")
    print({"lock": lock_run, "check-images": check_images, "seal": seal_run, "verify": verify_run}[action](**args))
