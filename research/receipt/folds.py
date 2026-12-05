"""Audit contained receipt lineages and write private development folds."""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from random import Random

from research.manifest import file_sha256, resolve_image
from research.receipt.protocol import decoded_image, pixel_digest


DEVELOPMENT = {"train", "calibration", "validation"}
INNER_FOLDS = 8
CORPORA = {
    **dict.fromkeys(DEVELOPMENT | {"test"}, {"cord", "sroie"}),
    "shifted_test": {"wildreceipt"},
    "quarantined": {"cord", "sroie", "wildreceipt"},
    "xfund": {"xfund"},
}
REQUIRED = {"sample_id", "source_document_id", "source_group", "split", "source_dataset", "label", "image_path"}
ASSIGNMENT_FIELDS = ("fold", "role", "sample_id", "source_group")


def load_manifest(manifest, root, *, forms=False):
    root = root.resolve()
    with manifest.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not REQUIRED.issubset(reader.fieldnames or ()):
            raise ValueError("The manifest is missing required lineage columns")
        rows = list(reader)
    if not rows:
        raise ValueError("Empty lineage manifest")
    for row in rows:
        if None in row or not all(row[field] for field in REQUIRED):
            raise ValueError("Each document needs a complete lineage and image path")
        if forms:
            if row["split"] != "test":
                raise ValueError("XFUND must come from the reserved forms manifest")
            row["split"] = "xfund"
        elif row["split"] == "xfund":
            raise ValueError("XFUND requires its own reserved manifest and image root")
        if row["source_dataset"] not in CORPORA.get(row["split"], set()):
            raise ValueError("A corpus appears in an unexpected role")
        image_path = resolve_image(root, row["image_path"])
        content = image_path.read_bytes()
        decoded = pixel_digest(decoded_image(BytesIO(content)))
        if row.get("pixel_sha256") and row["pixel_sha256"] != decoded:
            raise ValueError("Decoded pixels disagree with the existing manifest")
        row["file_sha256"] = sha256(content).hexdigest()
        row["pixel_sha256"] = decoded
    return rows


def audit_lineages(rows):
    ids = set()
    by_source = defaultdict(list)
    by_group, by_digest = {}, {}
    for row in rows:
        sample = row["sample_id"]
        source = row["source_document_id"]
        group = row["source_group"]
        role = row["split"]
        if sample in ids:
            raise ValueError("Duplicate sample identity across manifests")
        ids.add(sample)
        by_source[source].append(row)
        if by_group.setdefault(group, role) != role:
            raise ValueError("A connected source group crosses existing cohort roles")
        for key in ("file_sha256", "pixel_sha256"):
            if by_digest.setdefault((key, row[key]), group) != group:
                raise ValueError("Exact or decoded duplicate crosses connected source groups")
    for pair in by_source.values():
        if sorted(row["label"] for row in pair) != ["genuine", "manipulated"]:
            raise ValueError("Each source must have one original and one edit")
        if len({(r["source_group"], r["source_dataset"]) for r in pair}) != 1:
            raise ValueError("An original/edit pair disagrees on cohort or lineage")


def group_splits(rows, folds, seed):
    groups = defaultdict(list)
    for row in rows:
        groups[row["source_group"]].append(row)
    lineage_counts = {group: Counter(row["source_dataset"] for row in members) for group, members in groups.items()}
    corpora = {row["source_dataset"] for row in rows}
    if any(sum(corpus in counts for counts in lineage_counts.values()) < folds for corpus in corpora):
        raise ValueError("Too few eligible groups per corpus for the requested folds")
    order = sorted(groups)
    Random(seed).shuffle(order)
    order.sort(key=lambda group: (-len(lineage_counts[group]), -len(groups[group])))
    partitions = [[] for _ in range(folds)]
    counts = [Counter() for _ in partitions]
    for group in order:
        lineage = lineage_counts[group]
        target = min(range(folds), key=lambda i: (
            -sum(corpus not in counts[i] for corpus in lineage),
            sum(counts[i][corpus] for corpus in lineage),
            len(partitions[i]),
        ))
        partitions[target].extend(groups[group])
        counts[target].update(lineage)
    if any(set(count) != corpora for count in counts):
        raise ValueError("The proposed fold assignment does not represent every development corpus")
    return [([row for i, part in enumerate(partitions) if i != j for row in part], held)
            for j, held in enumerate(partitions)]


def assignments(rows, folds, seed):
    development = [row for row in rows if row["split"] in DEVELOPMENT]
    if not development or not any(row["split"] == "calibration" for row in development):
        raise ValueError("Development and final calibration cohorts are required")
    labeled = []

    def assign(fold, role, cohort):
        labeled.extend({"fold": fold, "role": role, "sample_id": row["sample_id"],
                        "source_group": row["source_group"]} for row in cohort)

    for index, (training, held) in enumerate(group_splits(development, folds, seed), 1):
        fold = f"outer-{index}"
        inner = group_splits(training, INNER_FOLDS, seed + index)
        assign(fold, "outer_test", held)
        roles = ["calibration", "inner_validation", *(["fit"] * (INNER_FOLDS - 2))]
        for role, (_, cohort) in zip(roles, inner, strict=True):
            assign(fold, role, cohort)
    for row in rows:
        role = "fit" if row["split"] in {"train", "validation"} else row["split"]
        assign("final", role, (row,))
    return sorted(labeled, key=lambda row: (row["fold"], row["role"], row["sample_id"]))


def freeze_folds(manifest, image_root, output, *, forms=None, forms_root=None, folds=5, seed=42):
    if (forms is None) != (forms_root is None) or folds < 2:
        raise ValueError("Supply both XFUND paths or neither, and at least two outer folds")
    output = output.resolve()
    if any(output.is_relative_to(root.resolve()) for root in (image_root, forms_root) if root is not None):
        raise ValueError("Choose an output directory outside the image roots")
    manifest_hash = file_sha256(manifest)
    forms_hash = file_sha256(forms) if forms else None
    rows = load_manifest(manifest, image_root)
    if forms is not None:
        rows.extend(load_manifest(forms, forms_root, forms=True))
    rows.sort(key=lambda row: row["sample_id"])
    audit_lineages(rows)
    plan = assignments(rows, folds, seed)
    if file_sha256(manifest) != manifest_hash or (forms and file_sha256(forms) != forms_hash):
        raise ValueError("An input manifest changed during the audit")
    output.mkdir(parents=True, exist_ok=False)
    table = output / "assignments.csv"
    with table.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, ASSIGNMENT_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(plan)
    inventory = output / "image_hashes.csv"
    with inventory.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, ("sample_id", "file_sha256", "pixel_sha256"),
                                extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "protocol": "receipt-group-folds-v1",
        "folds": folds,
        "seed": seed,
        "inner_folds": INNER_FOLDS,
        "training_seeds": [17, 42, 71],
        "receipt_manifest_sha256": manifest_hash,
        "xfund_manifest_sha256": forms_hash,
        "assignments_sha256": file_sha256(table),
        "image_hashes_sha256": file_sha256(inventory),
        "counts": dict(sorted(Counter(f"{r['split']}/{r['source_dataset']}/{r['label']}" for r in rows).items())),
    }
    with (output / "fold_lock.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, sort_keys=True, indent=2)
        stream.write("\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "image_root", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--forms", type=Path)
    parser.add_argument("--forms-root", type=Path)
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=42)
    options = parser.parse_args()
    freeze_folds(**vars(options))
