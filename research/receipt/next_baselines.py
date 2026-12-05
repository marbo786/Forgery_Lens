"""Run fixed, matched receipt baselines on the audited development folds."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from time import perf_counter
from types import SimpleNamespace
from uuid import uuid4

import joblib
import numpy as np
from PIL import Image, ImageOps
import scipy
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
import torch
from threadpoolctl import threadpool_limits

from research.data import ManifestDocuments
from research.manifest import file_sha256, resolve_image
from research.receipt.baseline_features import document_features
from research.receipt.candidate_review import load_rows, write_rows
from research.receipt.metrics import frozen_thresholds
from research.receipt.model import inference_tiles, load_detector, pooled_logit, tile_logits, train, training_data
from research.receipt.scoring_contract import lock_run, seal_run, verify_run, write_record


WEIGHTS_SHA = "047dcff4addef86ea5bc2eff13c9614dc11f47ab1160d0a71a25e7db994f4e1f"
SEED = 42
BOOTSTRAPS = 500
EPOCHS = 3
BATCH_SIZE = 64
BLOCK = 32


def locked_folds(manifest, directory, expected_sha):
    lock_path = directory / "fold_lock.json"
    lock_bytes = lock_path.read_bytes()
    if sha256(lock_bytes).hexdigest() != expected_sha:
        raise ValueError("Fold lock differs from the verified evidence")
    lock = json.loads(lock_bytes)
    files = {"receipt_manifest": manifest, "assignments": directory / "assignments.csv",
             "image_hashes": directory / "image_hashes.csv"}
    for key, path in files.items():
        if file_sha256(path) != lock[key + "_sha256"]:
            raise ValueError(f"Locked {key} hash mismatch")
    rows = {row["sample_id"]: row for row in load_rows(manifest)}
    hashes = {row["sample_id"]: row["file_sha256"] for row in load_rows(files["image_hashes"])}
    folds = defaultdict(lambda: defaultdict(list))
    for row in load_rows(files["assignments"]):
        fold, role, key = (row[k] for k in ("fold", "role", "sample_id"))
        if fold == "final":
            continue
        if rows[key]["split"] not in {"train", "calibration", "validation"} or row["source_group"] != rows[key]["source_group"]:
            raise ValueError("Ineligible row in development fold")
        folds[fold][role].append(rows[key])
    expected = {row["sample_id"] for row in rows.values() if row["split"] in {"train", "calibration", "validation"}}
    held = Counter(row["sample_id"] for roles in folds.values() for row in roles["outer_test"])
    if len(folds) != lock["folds"] or set(held) != expected or set(held.values()) != {1}:
        raise ValueError("Each development document must be held out exactly once")
    for roles in folds.values():
        group_roles = {}
        for role, cohort in roles.items():
            for row in cohort:
                if group_roles.setdefault(row["source_group"], role) != role:
                    raise ValueError("A lineage overlaps fold roles")
        documents = [r["sample_id"] for cohort in roles.values() for r in cohort]
        if len(documents) != len(expected) or set(documents) != expected:
            raise ValueError("A fold does not cover every development document exactly once")
    return lock, folds, hashes


def open_input(root, image_path, expected_digest):
    raw = resolve_image(root, image_path).read_bytes()
    if sha256(raw).hexdigest() != expected_digest:
        raise ValueError("Development image differs from its audited hash")
    with Image.open(BytesIO(raw)) as source:
        source_format = source.format or "unknown"
        tables = getattr(source, "quantization", None)
        format_signature = (source_format, json.dumps(tables, sort_keys=True) if tables else None)
        return ImageOps.exif_transpose(source).convert("RGB"), format_signature


def labels(rows):
    return np.asarray([r["label"] == "manipulated" for r in rows], dtype=int)


def metrics(y, scores, cuts):
    result = {"auroc": float(roc_auc_score(y, scores)),
              "ap": float(average_precision_score(y, scores)),
              "pauc_05": float(roc_auc_score(y, scores, max_fpr=.05))}
    for key, suffix in (("0.01", "01"), ("0.05", "05")):
        flagged = scores > cuts[key]
        result["recall_" + suffix] = float(flagged[y == 1].mean())
        result["fpr_" + suffix] = float(flagged[y == 0].mean())
    return result


def compression_summary(rows, features):
    formats = Counter()
    pairs = defaultdict(list)
    for row in rows:
        signature = features[row["sample_id"]][2]
        formats[f"{row['source_dataset']}/{row['label']}/{signature[0]}"] += 1
        pairs[row["source_document_id"]].append(signature)
    return {"formats": dict(formats),
            "pairs_with_format_mismatch": sum(a[0] != b[0] for a, b in pairs.values()),
            "jpeg_pairs": sum(a[0] == b[0] == "JPEG" for a, b in pairs.values()),
            "jpeg_pairs_with_table_mismatch": sum(a[0] == b[0] == "JPEG" and a[1] != b[1]
                                                   for a, b in pairs.values())}


def reserve_fold(folder, held, hashes):
    keys = [uuid4().hex for _ in held]
    roster = folder / "roster.csv"
    crosswalk = folder / "crosswalk.csv"
    write_rows(roster, [{"score_id": key, "image_sha256": hashes[row["sample_id"]]}
                        for key, row in zip(keys, held, strict=True)], ("score_id", "image_sha256"))
    write_rows(crosswalk, [{"score_id": key, "sample_id": row["sample_id"]}
                           for key, row in zip(keys, held, strict=True)], ("score_id", "sample_id"))
    return keys, roster, crosswalk


def lock_arm(arm, cfg, fold, roster, crosswalk, checkpoint, cal, y_cal, description):
    cuts = frozen_thresholds(y_cal, cal)
    calibration = arm / "calibration.json"
    write_record(calibration, {"scores": cal.tolist(), "labels": y_cal.tolist(), "fold": fold})
    lock = arm / "scoring_lock.json"
    lock_sha = lock_run(roster, crosswalk, cfg.fold_lock, checkpoint, calibration, lock, fold=fold,
                        cohort="outer_test", revision=cfg.revision, preprocessing=description,
                        threshold_1=cuts["0.01"], threshold_5=cuts["0.05"])
    return cuts, lock, lock_sha


def seal_arm(arm, keys, roster, crosswalk, scores, lock, lock_sha):
    path = arm / "predictions.csv"
    write_rows(path, [{"score_id": key, "status": "ok", "score": score}
                      for key, score in zip(keys, scores, strict=True)], ("score_id", "status", "score"))
    seal = arm / "seal.json"
    seal_sha = seal_run(roster, path, lock, lock_sha, seal)
    verified = verify_run(roster, path, lock, lock_sha, seal, seal_sha, crosswalk)
    return {"lock_sha256": lock_sha, "seal_sha256": seal_sha, **verified}


def residual_inputs(cfg, fit, folder):
    manifest = folder / "fit_manifest.csv"
    write_rows(manifest, [dict(row, split="train") for row in fit], tuple(fit[0]))
    masks = {row["sample_id"]: file_sha256(resolve_image(cfg.root, row["mask_path"]))
             for row in fit if row["label"] == "manipulated"}
    write_record(folder / "fit_mask_hashes.json", masks)
    prepared = training_data(ManifestDocuments(manifest, cfg.root, "train"), 1., "residual")
    if any(file_sha256(resolve_image(cfg.root, row["mask_path"])) != masks[row["sample_id"]]
           for row in fit if row["sample_id"] in masks):
        raise ValueError("Fitting mask changed during patch preparation")
    return manifest, prepared


def residual_scores(models, rows, cfg, hashes):
    output = [[] for _ in models]
    for row in rows:
        image, _ = open_input(cfg.root, row["image_path"], hashes[row["sample_id"]])
        _, tiles = inference_tiles(image, "residual")
        for model, scores in zip(models, output, strict=True):
            scores.append(pooled_logit(tile_logits(model, tiles, BATCH_SIZE)))
    return [np.asarray(scores) for scores in output]


def run_fold(fold, roles, cfg, hashes, features):
    folder = cfg.output / fold
    folder.mkdir()
    fit, cal, held = (roles[key] for key in ("fit", "calibration", "outer_test"))
    keys, roster, crosswalk = reserve_fold(folder, held, hashes)
    y_fit, y_cal = labels(fit), labels(cal)
    outcomes, locks = {}, {}
    print(f"{fold}: fitting DCT and ELA", flush=True)
    for index, name in enumerate(("dct", "ela")):
        arm = folder / name
        arm.mkdir()
        matrices = [np.stack([features[r["sample_id"]][index] for r in rows]) for rows in (fit, cal, held)]
        model = make_pipeline(StandardScaler(), LogisticRegression(C=1., max_iter=2000))
        model.fit(matrices[0], y_fit)
        checkpoint = arm / "model.joblib"
        joblib.dump(model, checkpoint)
        cuts, lock, lock_sha = lock_arm(arm, cfg, fold, roster, crosswalk, checkpoint,
                                      model.decision_function(matrices[1]), y_cal, name + "-grayscale-v1")
        scores = model.decision_function(matrices[2])
        locks[name] = seal_arm(arm, keys, roster, crosswalk, scores, lock, lock_sha)
        outcomes[name] = (scores, cuts)

    print(f"{fold}: fitting residual controls", flush=True)
    manifest, prepared = residual_inputs(cfg, fit, folder)
    models, arms = [], []
    for seed in cfg.seeds:
        name = f"residual-{seed}"
        arm = folder / name
        train(SimpleNamespace(manifest=manifest, root=cfg.root, weights=cfg.weights, output=arm,
                              mode="residual", fraction=1., seed=seed, epochs=EPOCHS,
                              batch_size=BATCH_SIZE, threads=cfg.threads), prepared)
        models.append(load_detector(arm))
        arms.append((name, arm))
    del prepared
    print(f"{fold}: scoring residual calibration", flush=True)
    estimates = []
    for (_, arm), scores in zip(arms, residual_scores(models, cal, cfg, hashes), strict=True):
        estimates.append(lock_arm(arm, cfg, fold, roster, crosswalk, arm / "model.pt", scores,
                                  y_cal, "native-112-residual-top3"))
    print(f"{fold}: scoring residual holdout", flush=True)
    for (name, arm), (cuts, lock, lock_sha), scores in zip(arms, estimates, residual_scores(models, held, cfg, hashes),
                                                       strict=True):
        locks[name] = seal_arm(arm, keys, roster, crosswalk, scores, lock, lock_sha)
        outcomes[name] = (scores, cuts)

    y = labels(held)
    report = {key: {"metrics": metrics(y, scores, cuts), "thresholds": cuts, "seal": locks[key],
                    "calibration_genuine_documents": int((y_cal == 0).sum()),
                    "evaluation_genuine_documents": int((y == 0).sum())}
              for key, (scores, cuts) in outcomes.items()}
    write_record(folder / "aggregate.json", report)
    print(f"{fold}: complete", flush=True)
    return y, np.asarray([r["source_group"] for r in held]), outcomes, report


def compare_folds(folds):
    keys = list(folds[0][2])
    residual = [key for key in keys if key.startswith("residual-")]
    rng = np.random.default_rng(SEED)
    draws = defaultdict(list)
    for y, groups, scores, _ in folds:
        group_rows = [np.flatnonzero(groups == g) for g in np.unique(groups)]
        for i in range(BOOTSTRAPS):
            indices = np.concatenate([group_rows[j] for j in rng.integers(len(group_rows), size=len(group_rows))])
            for key in keys:
                draws[key, i].append(roc_auc_score(y[indices], scores[key][0][indices]))
    boot = {key: np.asarray([np.mean(draws[key, i]) for i in range(BOOTSTRAPS)]) for key in keys}
    reference = np.mean([boot[k] for k in residual], axis=0)
    mean = {
        key: {metric: float(np.mean([report[key]["metrics"][metric] for _, _, _, report in folds]))
              for metric in folds[0][3][key]["metrics"]}
        for key in keys
    }
    reference_mean = float(np.mean([mean[k]["auroc"] for k in residual]))
    return {"mean_fold_metrics": mean,
            "mean_residual_seed_metrics": {m: float(np.mean([mean[k][m] for k in residual]))
                                           for m in mean[residual[0]]},
            "residual_mean_auroc_95": np.quantile(reference, [.025, .975]).tolist(),
            "residual_seed_sd_of_mean_fold_auroc": float(np.std([mean[k]["auroc"] for k in residual], ddof=1)),
            "mean_fold_auroc_95": {k: np.quantile(b, [.025, .975]).tolist() for k, b in boot.items()},
            "paired_auroc_delta_vs_mean_residual": {
                k: {"delta": mean[k]["auroc"] - reference_mean,
                    "ci95": np.quantile(boot[k] - reference, [.025, .975]).tolist()}
                for k in ("dct", "ela")
            }}


def run(cfg):
    start = perf_counter()
    lock, folds, hashes = locked_folds(cfg.manifest, cfg.fold_lock.parent, cfg.fold_lock_sha256)
    if file_sha256(cfg.weights) != WEIGHTS_SHA or not re.fullmatch(r"[0-9a-f]{40}", cfg.revision):
        raise ValueError("The pinned initializer and the full implementation revision are required")
    cfg.root = cfg.root.resolve()
    cfg.output = cfg.output.resolve()
    if any(cfg.output.is_relative_to(root) for root in (cfg.root, Path("data").resolve(), Path("artifacts").resolve())):
        raise ValueError("Choose a fresh output directory outside the private input trees")
    cfg.seeds = lock["training_seeds"]
    torch.set_num_threads(cfg.threads)
    cfg.output.mkdir(parents=True, exist_ok=False)
    write_record(cfg.output / "run_lock.json", {
        "revision": cfg.revision, "fold_lock_sha256": cfg.fold_lock_sha256,
        "initial_weights_sha256": WEIGHTS_SHA, "seeds": cfg.seeds,
        "epochs": EPOCHS, "batch_size": BATCH_SIZE, "threads": cfg.threads, "bootstrap_draws": BOOTSTRAPS,
        "torch": torch.__version__, "sklearn": sklearn.__version__,
        "numpy": np.__version__, "scipy": scipy.__version__,
    })
    rows = [row for roles in folds.values() for row in roles["outer_test"]]

    def extract(row):
        key = row["sample_id"]
        image, signature = open_input(cfg.root, row["image_path"], hashes[key])
        return key, (*document_features(image), signature)

    features = {}
    with ThreadPoolExecutor(max_workers=cfg.threads) as pool:
        for start_at in range(0, len(rows), BLOCK):
            features.update(pool.map(extract, rows[start_at:start_at + BLOCK]))
            if (start_at // BLOCK + 1) % 8 == 0 or len(features) == len(rows):
                print(f"Verified image bytes and extracted features: {len(features)}/{len(rows)}", flush=True)
    with threadpool_limits(limits=1, user_api="blas"):
        results = [run_fold(fold, roles, cfg, hashes, features) for fold, roles in folds.items()]
    summary = {"scope": "historical development cross-validation", "documents": len(rows), "folds": len(results),
               "compression_audit": compression_summary(rows, features),
               "per_fold": {fold: lst[3] for fold, lst in zip(folds, results, strict=True)},
               **compare_folds(results), "wall_seconds": perf_counter() - start}
    write_record(cfg.output / "summary.json", summary)
    print(f"Completed {len(results)} folds in {summary['wall_seconds']:.1f} seconds", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("manifest", "root", "fold-lock", "weights", "output"):
        parser.add_argument("--" + field, type=Path, required=True)
    parser.add_argument("--fold-lock-sha256", required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be positive")
    run(args)
