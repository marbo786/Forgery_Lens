import pytest

pytest.importorskip("torch")
pytest.importorskip("sklearn")

import numpy as np
from PIL import Image

from research.receipt.baseline_features import document_features
from research.receipt.next_baselines import compare_folds, metrics


def test_features_are_bounded_and_identical_on_rgb_and_grayscale_flat_inputs():
    gray = Image.new("L", (19, 9), 128)
    dct, ela = document_features(gray)
    rgb_dct, rgb_ela = document_features(gray.convert("RGB"))
    assert dct.shape == (45,) and ela.shape == (12,)
    np.testing.assert_array_equal(dct, rgb_dct)
    np.testing.assert_array_equal(ela, rgb_ela)
    np.testing.assert_allclose(dct, 0, atol=1e-6)
    np.testing.assert_allclose(ela, 0, atol=1e-6)


def test_cross_validation_uses_fold_ranks_and_paired_lineage_draws(monkeypatch):
    monkeypatch.setattr("research.receipt.next_baselines.BOOTSTRAPS", 8)
    labels = np.array([0, 1, 0, 1])
    groups = np.array(["a", "a", "b", "b"])
    cutoffs = {"0.01": .8, "0.05": .6}
    good = np.array([.1, .9, .2, .7])
    bad = np.array([.9, .1, .7, .2])
    predictions = {"dct": (good, cutoffs), "ela": (bad, cutoffs),
                   "residual-42": (good, cutoffs), "residual-17": (good, cutoffs)}
    report = {key: {"metrics": metrics(labels, *value)} for key, value in predictions.items()}
    result = compare_folds([(labels, groups, predictions, report)] * 2)
    assert result["paired_auroc_delta_vs_mean_residual"]["dct"] == {"delta": 0., "ci95": [0., 0.]}
    assert result["paired_auroc_delta_vs_mean_residual"]["ela"] == {"delta": -1., "ci95": [-1., -1.]}
    assert result["mean_fold_metrics"]["dct"]["recall_01"] == .5
