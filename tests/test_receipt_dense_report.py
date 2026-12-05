import csv
import json

import numpy as np
import pytest

pytest.importorskip("sklearn")

from research.receipt import dense_report

FIELDS = ("sample_id", "source_group", "corpus", "label", "logit", "iou", "hit", "bbox", "milliseconds", "condition")


def write_scores(path, prefix, shift, seed, groups=40):
    rng = np.random.default_rng(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        for group in range(groups):
            for label in (0, 1):
                logit = rng.normal(shift * label, 1.)
                writer.writerow((f"{group}:{label}", f"{prefix}:{group}", "cord", label, logit,
                                 .2 if label else "", 1 if label else "", "0 0 112 112", 50., "clean"))


def test_summary_reports_every_role_and_seed(tmp_path):
    run, artifacts = tmp_path / "run", tmp_path / "artifacts"
    for index, name in enumerate(("seed-1", "seed-2")):
        write_scores(run / name / "calibration.csv", "cal", 2., index)
        for role in dense_report.ROLES:
            write_scores(run / name / f"{role}.csv", role, 2., 10 + index)
        (run / name / "fit.json").write_text(json.dumps({
            "seed": index, "training_pairs": 5, "training_tiles": 30, "positive_tiles": 10,
            "losses": [1.], "checkpoint_sha256": str(index) * 64, "parameters": 927585}))
    for role, comparator in dense_report.ROLES.items():
        write_scores(artifacts / comparator, role, 0., 99)
    (run / "lock.json").write_text(json.dumps({"checkpoints": {"seed-1": "0", "seed-2": "1"}}))
    summary = dense_report.summarize(run, artifacts, tmp_path / "summary.json", repeats=20)
    assert set(summary["seeds"]) == {"seed-1", "seed-2"}
    validation = summary["mean_over_seeds"]["validation"]
    assert validation["auroc"]["mean"] > .8 and validation["paired_delta_vs_residual_42"]["mean"] > .2
    assert len(validation["auroc"]["per_seed"]) == 2
    queue = summary["seeds"]["seed-1"]["queue_per_1000"]
    seed = summary["seeds"]["seed-1"]["validation"]
    assert np.isclose(queue, 1000 * (.99 * seed["fpr_at_5pct"] + .01 * seed["recall_at_5pct"]))
    assert 0 <= seed["priority_recall"] <= seed["recall_at_5pct"] + 1e-12
    assert json.loads((tmp_path / "summary.json").read_text())["run"] == "receipt-dense-v1"
