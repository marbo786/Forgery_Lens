import csv
import json
from hashlib import sha256
from math import exp
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "web/frontend/data"
SOURCES = {
    "development": "artifacts/receipt-study-v1/residual-42/metrics.json",
    "development_scores": "artifacts/receipt-study-v1/residual-42/validation.csv",
    "frozen_policy": "artifacts/receipt-retrospective-v1/freeze.json",
    "id": "artifacts/receipt-retrospective-v1/test.json",
    "shifted": "artifacts/receipt-retrospective-v1/shifted_test.json",
    "pareto": "artifacts/receipt-pareto-v1/summary.json",
    "stress": "artifacts/receipt-residual-stress-v1/summary.json",
    "model": "artifacts/receipt-study-v1/residual-42/fit.json",
    "model_card": "docs/MODEL_CARD.md",
    "targets": "docs/REQUIREMENTS.md",
    "trufor_validation": "results/trufor-full-v1/trufor-validation.metrics.json",
    "trufor_test": "results/trufor-full-v1/trufor-test.metrics.json",
    "trufor_shifted": "results/trufor-full-v1/trufor-shifted_test.metrics.json",
    "dense": "results/receipt-dense-v1/summary.json",
}


def source(path):
    """Fingerprint evidence files only: prose edits must not make the published numbers look changed."""
    entry = {"path": path}
    if path.startswith("artifacts/"):
        entry["sha256"] = sha256((ROOT / path).read_bytes()).hexdigest()
    return entry


def read(key):
    return json.loads((ROOT / SOURCES[key]).read_text(encoding="utf-8"))


def cohort(key, name, published=None):
    data = read(key)
    values = (round(data["auroc"], 4), round(data["classification_at_probability_half"]["macro_f1"], 4),
              round(data["reliability"]["ece"], 4))
    if published is not None and values != published:
        raise ValueError(f"{key} aggregate differs from the published model card")
    return dict(name=name, auroc=values[0], macro_f1=values[1], ece=values[2], documents=data["documents"])


def external_baseline(cohorts, development):
    """TruFor beside residual-42 on the same documents; the paired delta recovers residual-42's AUROC."""
    published = {cohort["name"]: cohort["auroc"] for cohort in cohorts}
    published["CORD / SROIE development"] = round(development["auroc"], 4)
    rows = []
    for key, name in (("trufor_validation", "CORD / SROIE development"), ("trufor_test", "CORD / SROIE"),
                      ("trufor_shifted", "WildReceipt")):
        data = read(key)
        residual = round(data["auroc"] - data["paired_auroc_delta"], 4)
        if residual != published[name]:
            raise ValueError(f"{key} comparator differs from the published residual-42 AUROC")
        low, high = data["fixed_calibration_95"]["auroc"]
        delta_low, delta_high = data["fixed_calibration_95"]["paired_auroc_delta"]
        point = data["operating_point"]
        rows.append(dict(name=name, documents=data["documents"], trufor=round(data["auroc"], 4),
                         trufor_interval=[round(low, 4), round(high, 4)], residual=residual,
                         delta=round(data["paired_auroc_delta"], 4),
                         delta_interval=[round(delta_low, 4), round(delta_high, 4)],
                         recall=round(point["recall"], 4), fpr=round(point["fpr"], 4)))
    return rows


def follow_up(cohorts, development):
    """The dense mask-supervised detector: seed mean and spread, plus the seed-42 pairing with residual-42."""
    published = {cohort["name"]: cohort["auroc"] for cohort in cohorts}
    published["CORD / SROIE development"] = round(development["auroc"], 4)
    dense = read("dense")
    rows = []
    for role, name in (("validation", "CORD / SROIE development"), ("test", "CORD / SROIE"),
                       ("shifted_test", "WildReceipt")):
        mean, seed = dense["mean_over_seeds"][role], dense["seeds"]["seed-42"][role]
        residual = round(seed["auroc"] - seed["paired_delta_vs_residual_42"], 4)
        if residual != published[name]:
            raise ValueError(f"dense {role} comparator differs from the published residual-42 AUROC")
        rows.append(dict(name=name, documents=seed["documents"], dense=round(mean["auroc"]["mean"], 4),
                         dense_sd=round(mean["auroc"]["sample_sd"], 4), dense_seed42=round(seed["auroc"], 4),
                         residual=residual, delta=round(seed["paired_delta_vs_residual_42"], 4),
                         delta_interval=[round(value, 4) for value in seed["paired_delta_95"]],
                         recall=round(mean["recall_at_5pct"]["mean"], 4), fpr=round(mean["fpr_at_5pct"]["mean"], 4)))
    return rows


def review_points(development):
    scores = ROOT / SOURCES["development_scores"]
    if sha256(scores.read_bytes()).hexdigest() != development["evaluation_sha256"]:
        raise ValueError("Development score digest differs from the saved evaluation")
    frozen = read("frozen_policy")
    slope, intercept = (frozen["calibration"][key] for key in ("slope", "intercept"))
    threshold = development["operating_points"]["0.05"]["logit_threshold"]
    if threshold != frozen["operating_points"]["0.05"]:
        raise ValueError("Development and frozen review cutoffs differ")
    with scores.open(newline="", encoding="utf-8") as stream:
        rows = [(float(row["logit"]), int(row["label"])) for row in csv.DictReader(stream)]
    if len(rows) != development["documents"]:
        raise ValueError("Development document count differs")

    def confidence(logit):
        probability = 1 / (1 + exp(-max(-60., min(60., slope * logit + intercept))))
        return max(probability, 1 - probability)

    scored = [(confidence(logit), logit > threshold, label) for logit, label in rows]
    points = []
    for point in development["risk_coverage"]:
        accepted = [row for row in scored if row[0] >= point["confidence"]]
        if abs(len(accepted) / len(scored) - point["coverage"]) > 1e-12:
            raise ValueError("Confidence coverage differs from the saved risk curve")
        review = [label for _, flag, label in accepted if flag]
        points.append({**{key: point[key] for key in ("confidence", "coverage", "accepted_error")},
                       "review_count": len(review), "edits_caught": sum(review),
                       "false_flags": len(review) - sum(review)})
    genuine, edited = development["operating_points"]["0.05"]["confusion"]
    if (points[0]["false_flags"], points[0]["edits_caught"]) != (genuine[1], edited[1]):
        raise ValueError("Ungated counts differ from the saved operating point")
    return points


def main():
    development = read("development")
    pareto = read("pareto")
    stress = read("stress")
    shifted = read("shifted")
    targets = (ROOT / SOURCES["targets"]).read_text(encoding="utf-8")
    policy = (ROOT / SOURCES["model_card"]).read_text(encoding="utf-8")
    parameters = int(read("model")["parameters"])
    expected = ("90%", "0.75", "100 ms", "50% coverage", "10%", "105.15", "1% assumed prevalence")
    if not all(value in targets for value in expected):
        raise ValueError("Review the published requirements before exporting the limits")
    if not all(value in policy for value in ("prioritized zero", "six genuine and six edited", "2,660")):
        raise ValueError("Review the published routing replay before exporting the limits")
    development_gate = next(row for row in development["risk_coverage"] if row["confidence"] == .55)
    shifted_gate = next(row for row in shifted["risk_coverage"] if row["confidence"] == .55)
    cohorts = [cohort("id", "CORD / SROIE", (.5134, .5063, .0029)),
               cohort("shifted", "WildReceipt", (.5015, .4863, .0106))]
    data = {
        "sources": {key: source(value) for key, value in SOURCES.items()},
        "cohorts": cohorts,
        "external_baseline": external_baseline(cohorts, development),
        "follow_up": follow_up(cohorts, development),
        "reliability": development["reliability"]["bins"],
        "constant_reliability": development["constant_reliability"]["bins"],
        "risk": review_points(development),
        "development_documents": development["documents"],
        "pareto": [{key: row[key] for key in ("checkpoint_mib", "median_ms", "p95_ms", "recall")} | {"id": id}
                   for id, row in pareto["results"].items()],
        "review_budget": pareto["review_budget_documents"],
        "stress": [dict(id=id, **{key: row[key] for key in ("auroc", "recall", "fpr")})
                   for id, row in stress["stress"].items()],
        "stress_pairs": stress["pairs"],
        "limits": {
            "priority_recall": {"observed": 0, "target": .9},
            "shifted_f1": {"observed": round(shifted["classification_at_probability_half"]["macro_f1"], 4),
                           "target": .75},
            "coverage": {"observed": development_gate["coverage"], "target": .5},
            "accepted_error": {"observed": development_gate["accepted_error"], "target": .1},
            "queue_load": {"observed": 105.15, "target": 100},
            "shifted_ece": {"observed": round(shifted["reliability"]["ece"], 4), "target": .1},
            "median_ms": {"observed": round(pareto["results"]["residual-fp32"]["median_ms"], 2),
                          "target": pareto["target_median_ms"]},
            "parameters": {"observed": parameters, "target": 25_000_000},
        },
        "published_shift": {
            "coverage": round(shifted_gate["coverage"], 4),
            "accepted_error": shifted_gate["accepted_error"],
            "binary_fpr": round(shifted["operating_points"]["0.05"]["fpr"], 3),
            "binary_recall": round(shifted["operating_points"]["0.05"]["recall"], 3),
        },
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, allow_nan=False)
    (OUTPUT / "results.json").write_text(text + "\n", encoding="utf-8", newline="\r\n")


if __name__ == "__main__":
    main()
