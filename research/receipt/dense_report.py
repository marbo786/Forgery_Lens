"""Evaluate receipt-dense-v1 per seed and summarize it against the ranked requirements.

Each seed is calibrated on its own calibration scores and evaluated on validation (development), the
retrospective test and WildReceipt (corpus shift), paired against residual-42 on the same receipts. The
summary keeps only aggregate numbers, so it can be published without the private score tables.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from research.manifest import file_sha256
from research.receipt.metrics import evaluate, read_scores

ROLES = {"validation": "receipt-study-v1/residual-42/validation.csv",
         "test": "receipt-retrospective-v1/test.csv", "shifted_test": "receipt-retrospective-v1/shifted_test.csv"}
GATE, PREVALENCE = .55, .01


def routed(scores, report):
    """Three-outcome routing: confidence gate on the Platt probability, then the nominal 5% review cutoff."""
    _, _, y, logits = read_scores(scores)
    calibration = report["calibration"]
    probability = 1 / (1 + np.exp(-(calibration["slope"] * logits + calibration["intercept"])))
    accepted = np.maximum(probability, 1 - probability) >= GATE
    prioritized = accepted & (logits > report["operating_points"]["0.05"]["logit_threshold"])
    return {"coverage": float(accepted.mean()), "priority_recall": float(prioritized[y == 1].mean()),
            "priority_fpr": float(prioritized[y == 0].mean())}


def seed_metrics(folder, artifacts, repeats):
    out = {}
    for role, comparator in ROLES.items():
        target = folder / f"{role}.metrics.json"
        if not target.exists():
            evaluate(folder / "calibration.csv", folder / f"{role}.csv", target, repeats, artifacts / comparator)
        report = json.loads(target.read_text(encoding="utf-8"))
        gate = next(row for row in report["risk_coverage"] if abs(row["confidence"] - GATE) < 1e-9)
        cut = report["operating_points"]["0.05"]
        out[role] = {
            "documents": report["documents"], "source_groups": report["source_groups"],
            "auroc": report["auroc"], "ap": report["ap"],
            "auroc_95": report["source_bootstrap_95"]["auroc"],
            "paired_delta_vs_residual_42": report["paired"]["auroc_delta"],
            "paired_delta_95": report["paired"]["source_bootstrap_95"]["paired_auroc_delta"],
            "recall_at_5pct": cut["recall"], "fpr_at_5pct": cut["fpr"], "macro_f1_at_5pct": cut["macro_f1"],
            "macro_f1_at_half": report["classification_at_probability_half"]["macro_f1"],
            "ece": report["reliability"]["ece"], "brier": report["reliability"]["brier"],
            "gate_coverage": gate["coverage"], "gate_accepted_error": gate["accepted_error"],
            "edit_hit_rate": report["edit_hit_rate"], "mean_edit_iou": report["mean_edit_iou"],
            "median_ms": report["processing_ms"][0], "p95_ms": report["processing_ms"][1],
            **routed(folder / f"{role}.csv", report),
            "metrics_sha256": file_sha256(target),
        }
    development = out["validation"]
    out["queue_per_1000"] = 1000 * ((1 - PREVALENCE) * development["fpr_at_5pct"]
                                    + PREVALENCE * development["recall_at_5pct"])
    return out


def summarize(run, artifacts, output, repeats):
    lock = run / "lock.json"
    seeds = {name: seed_metrics(run / name, artifacts, repeats)
             for name in sorted(json.loads(lock.read_text(encoding="utf-8"))["checkpoints"])}
    fits = {name: json.loads((run / name / "fit.json").read_text(encoding="utf-8")) for name in seeds}

    def spread(role, key):
        values = [seeds[name][role][key] if role else seeds[name][key] for name in seeds]
        if any(value is None for value in values):
            return {"per_seed": values}
        return {"mean": float(np.mean(values)), "sample_sd": float(np.std(values, ddof=1)), "per_seed": values}

    keys = ("auroc", "paired_delta_vs_residual_42", "recall_at_5pct", "fpr_at_5pct", "macro_f1_at_half",
            "ece", "gate_coverage", "gate_accepted_error", "priority_recall", "priority_fpr", "coverage",
            "edit_hit_rate", "median_ms")
    summary = {
        "run": "receipt-dense-v1", "lock_sha256": file_sha256(lock), "bootstrap_repetitions": repeats,
        "parameters": fits[next(iter(fits))]["parameters"],
        "training": {name: {key: fit[key] for key in ("seed", "training_pairs", "training_tiles", "positive_tiles",
                                                       "losses", "checkpoint_sha256")} for name, fit in fits.items()},
        "seeds": seeds,
        "mean_over_seeds": {role: {key: spread(role, key) for key in keys} for role in ROLES}
        | {"queue_per_1000": spread(None, "queue_per_1000")},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(summary, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--repeats", type=int, default=1000)
    arguments = parser.parse_args()
    summarize(arguments.run, arguments.artifacts, arguments.output, arguments.repeats)
