import csv
import json

import numpy as np
import pytest

pytest.importorskip("sklearn")

from research.receipt import ensemble

FIELDS = ("sample_id", "source_group", "corpus", "label", "logit", "iou", "hit", "bbox", "milliseconds", "condition")


def write_role(dense, trufor, role, groups, seed, missing=()):
    rng = np.random.default_rng(seed)
    for path, model in ((dense / f"{role}.csv", "dense"), (trufor / f"trufor-{role}.csv", "trufor")):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            for group in range(groups):
                for label in (0, 1):
                    sample = f"{role}{group}:{label}"
                    if model == "trufor" and sample in missing:
                        continue
                    score = rng.normal(label, 1.)
                    value = 1 / (1 + np.exp(-score)) if model == "trufor" else score
                    writer.writerow((sample, f"{role}:{group}", "cord", label, value,
                                     "0.1", "1", "0 0 1 1", "5", "clean"))


def test_locked_ensemble_drops_incomplete_groups(tmp_path):
    dense, trufor, output = tmp_path / "dense", tmp_path / "trufor", tmp_path / "out"
    for index, role in enumerate(ensemble.ROLES):
        write_role(dense / "seed-1", trufor, role, 40, index, missing={f"{role}3:1"})
    with pytest.raises(SystemExit):
        ensemble.run(dense, trufor, output, 20, "held-out")
    validation = ensemble.run(dense, trufor, output, 20, "validation")
    assert validation["seed-1"]["cohort"]["validation"] == {"documents": 78, "dropped": 2}
    assert json.loads((output / "lock.json").read_text(encoding="utf-8"))["primary"] == "zmean"
    held_out = ensemble.run(dense, trufor, output, 20, "held-out")["seed-1"]
    for role in ensemble.HELD_OUT:
        assert set(held_out[role]) == set(ensemble.METHODS)
        assert 0 <= held_out[role]["zmean"]["auroc"] <= 1
        assert "delta_vs_trufor" in held_out[role]["zmean"]
