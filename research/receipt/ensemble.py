"""Combine the dense detector with pretrained TruFor, per dense seed, on the receipts both models scored.

Recipe, fixed before any split was evaluated:
  * TruFor's saved column is the sigmoid of its detection head; it is mapped back to a logit (clipped at
    1e-6). Each model's logit is standardized with the mean and SD of its own calibration-split scores.
  * Primary ("zmean"): the equal-weight mean of the two standardized logits. It has no fitted weights,
    because the calibration split is CORD/SROIE only, where TruFor is at chance, so a fitted combiner
    would learn to ignore it.
  * Comparator ("stack"): a logistic regression on the two standardized logits, fitted on calibration.
  * Cohort: source groups in which every receipt has a TruFor score. TruFor's 110 largest images were
    scored on a hosted GPU and only their aggregates were kept, so those groups are dropped. A
    sensitivity check keeps them and falls back to the dense score alone.
Validation is evaluated first; the lock records inputs and this file's hash before test and WildReceipt.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from research.manifest import file_sha256
from research.receipt.metrics import bootstrap, evaluate, read_scores

ROLES = ("calibration", "validation", "test", "shifted_test")
HELD_OUT = ("test", "shifted_test")
FIELDS = ("sample_id", "source_group", "corpus", "label", "logit", "iou", "hit", "bbox", "milliseconds", "condition")
METHODS = ("zmean", "stack", "dense", "trufor")


def read(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return {row["sample_id"]: row for row in csv.DictReader(stream)}


def trufor_logit(row):
    p = min(max(float(row["logit"]), 1e-6), 1 - 1e-6)
    return float(np.log(p / (1 - p)))


def covered(dense, trufor):
    """Sample IDs in source groups where TruFor scored every receipt."""
    groups = {}
    for sample, row in dense.items():
        groups.setdefault(row["source_group"], []).append(sample)
    return [sample for members in groups.values() if all(m in trufor for m in members) for sample in members]


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(dense_seed, trufor_dir, output):
    """Write one score table per method and role; return the full-cohort fallback AUROC per role."""
    tables = {role: (read(dense_seed / f"{role}.csv"), read(trufor_dir / f"trufor-{role}.csv")) for role in ROLES}
    calibration_dense, calibration_trufor = tables["calibration"]
    ids = covered(calibration_dense, calibration_trufor)
    d = np.array([float(calibration_dense[i]["logit"]) for i in ids])
    t = np.array([trufor_logit(calibration_trufor[i]) for i in ids])
    scale = {"dense": (float(d.mean()), float(d.std())), "trufor": (float(t.mean()), float(t.std()))}
    z = lambda value, model: (value - scale[model][0]) / scale[model][1]  # noqa: E731
    y = np.array([int(calibration_dense[i]["label"]) for i in ids])
    stack = LogisticRegression(C=1.).fit(np.c_[z(d, "dense"), z(t, "trufor")], y)
    recipe = {"scale": scale, "stack": {"coef": stack.coef_[0].tolist(), "intercept": float(stack.intercept_[0])}}
    fallback, kept = {}, {}
    for role, (dense, trufor) in tables.items():
        ids = covered(dense, trufor)
        kept[role] = {"documents": len(ids), "dropped": len(dense) - len(ids)}
        zd = {i: z(float(dense[i]["logit"]), "dense") for i in dense}
        zt = {i: z(trufor_logit(trufor[i]), "trufor") for i in ids}
        stacked = stack.decision_function([[zd[i], zt[i]] for i in ids])
        score = {"zmean": {i: (zd[i] + zt[i]) / 2 for i in ids},
                 "stack": {i: float(value) for i, value in zip(ids, stacked, strict=True)},
                 "dense": {i: float(dense[i]["logit"]) for i in ids},
                 "trufor": {i: trufor_logit(trufor[i]) for i in ids}}
        for method in METHODS:
            rows = []
            for i in ids:
                row = dict(dense[i], logit=repr(score[method][i]))
                if method == "trufor":
                    row.update({key: trufor[i][key] for key in ("iou", "hit", "bbox", "milliseconds")})
                elif method != "dense":
                    row["milliseconds"] = repr(float(dense[i]["milliseconds"]) + float(trufor[i]["milliseconds"]))
                rows.append(row)
            write(output / method / f"{role}.csv", rows)
        every = list(dense)
        labels = [int(dense[i]["label"]) for i in every]
        fallback[role] = float(roc_auc_score(labels, [(zd[i] + zt[i]) / 2 if i in zt else zd[i] for i in every]))
    return recipe, kept, fallback


def assess(folder, role, repeats):
    """Evaluate the two ensembles on one role, paired against dense and TruFor on the same receipts."""
    out = {}
    for method in METHODS:
        target = folder / method / f"{role}.metrics.json"
        compare = None if method == "dense" else folder / "dense" / f"{role}.csv"
        if not target.exists():
            evaluate(folder / method / "calibration.csv", folder / method / f"{role}.csv", target, repeats, compare)
        report = json.loads(target.read_text(encoding="utf-8"))
        gate = next(row for row in report["risk_coverage"] if abs(row["confidence"] - .55) < 1e-9)
        cut = report["operating_points"]["0.05"]
        entry = {"documents": report["documents"], "auroc": report["auroc"],
                 "auroc_95": report["source_bootstrap_95"]["auroc"], "recall_at_5pct": cut["recall"],
                 "fpr_at_5pct": cut["fpr"], "macro_f1_at_half": report["classification_at_probability_half"]["macro_f1"],
                 "ece": report["reliability"]["ece"], "gate_coverage": gate["coverage"],
                 "gate_accepted_error": gate["accepted_error"]}
        if compare:
            entry["delta_vs_dense"] = report["paired"]["auroc_delta"]
            entry["delta_vs_dense_95"] = report["paired"]["source_bootstrap_95"]["paired_auroc_delta"]
        if method in ("zmean", "stack"):
            _, groups, y, logits = read_scores(folder / method / f"{role}.csv")
            _, _, _, other = read_scores(folder / "trufor" / f"{role}.csv")
            entry["delta_vs_trufor"] = float(roc_auc_score(y, logits) - roc_auc_score(y, other))
            entry["delta_vs_trufor_95"] = bootstrap(groups, y, logits, repeats, paired=other)["paired_auroc_delta"]
        out[method] = entry
    return out


def run(dense_run, trufor_dir, output, repeats, stage):
    seeds = sorted(path.name for path in dense_run.glob("seed-*"))
    lock = output / "lock.json"
    if stage == "held-out" and not lock.exists():
        raise SystemExit("Evaluate validation and write the lock first")
    results = {}
    for seed in seeds:
        folder = output / seed
        recipe, kept, fallback = build(dense_run / seed, trufor_dir, folder)
        roles = ("validation",) if stage == "validation" else HELD_OUT
        results[seed] = {"recipe": recipe, "cohort": kept, "fallback_zmean_auroc": fallback,
                         **{role: assess(folder, role, repeats) for role in roles}}
    if stage == "validation":
        inputs = {str(path).replace("\\", "/"): file_sha256(path)
                  for seed in seeds for role in ROLES
                  for path in (dense_run / seed / f"{role}.csv", trufor_dir / f"trufor-{role}.csv")}
        lock.write_text(json.dumps({"primary": "zmean", "code_sha256": file_sha256(Path(__file__)),
                                    "inputs": inputs}, indent=2) + "\n", encoding="utf-8")
    elif json.loads(lock.read_text(encoding="utf-8"))["code_sha256"] != file_sha256(Path(__file__)):
        raise SystemExit("The ensemble code changed after the lock")
    (output / f"{stage}.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("stage", choices=("validation", "held-out"))
    parser.add_argument("--dense", type=Path, default=Path("runs/receipt-dense-v1"))
    parser.add_argument("--trufor", type=Path, default=Path("runs/receipt-trufor-full-v2"))
    parser.add_argument("--output", type=Path, default=Path("runs/receipt-ensemble-v1"))
    parser.add_argument("--repeats", type=int, default=1000)
    arguments = parser.parse_args()
    run(arguments.dense, arguments.trufor, arguments.output, arguments.repeats, arguments.stage)
