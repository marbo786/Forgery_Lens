"""Run the follow-up experiments end to end on the synthetic receipts from test_research_pipeline.

These scripts produced the published stress, INT8, distillation and ranking-pilot numbers. The fixture data
is random, so only the hand-offs, recorded digests and report structure are checked.
"""

import pytest

pytest.importorskip("torch")
pytest.importorskip("sklearn")
pytest.importorskip("matplotlib")

import csv
import json
from types import SimpleNamespace

from research.manifest import file_sha256
from research.receipt import distill, efficiency, matched_pilot, report, study
from research.receipt.model import CONDITIONS
from test_research_pipeline import dataset  # noqa: F401  (shared fixture)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def residual(dataset):  # noqa: F811
    output = dataset.work / "followup-study"
    study.run(SimpleNamespace(manifest=dataset.manifest, root=dataset.root, weights=dataset.weights, output=output,
                              epochs=1, threads=2, batch_size=8, seeds=[42], modes=["residual"], curve=False,
                              stress_sources=2))
    return output / "residual-42"


def test_stress_sweep_covers_every_condition(residual):
    assert {path.stem for path in (residual / "stress").glob("*.json")} == set(CONDITIONS)
    assert all(read(residual / "stress" / f"{name}.json")["documents"] == 4 for name in CONDITIONS)


def test_int8_comparison(dataset, residual, tmp_path):  # noqa: F811
    output = tmp_path / "efficiency.json"
    efficiency.run(SimpleNamespace(manifest=dataset.manifest, root=dataset.root, checkpoint=residual, output=output,
                                   engine="onednn", batch_size=8, threads=2, warmup=1, repetitions=1,
                                   timing_documents=2, observer_documents=2))
    result = read(output)
    assert result["checkpoint_sha256"] == file_sha256(residual / "model.pt")
    assert result["results"]["int8"]["state_dict_bytes"] < result["results"]["fp32"]["state_dict_bytes"]


def test_distillation_records_its_teacher(dataset, residual, tmp_path):  # noqa: F811
    output = tmp_path / "distill"
    distill.run(SimpleNamespace(manifest=dataset.manifest, root=dataset.root, teacher=residual, output=output,
                                threads=2, seed=42, epochs=1, batch_size=8))
    assert read(output / "student/fit.json")["teacher_sha256"] is None
    assert read(output / "distilled/fit.json")["teacher_sha256"] == file_sha256(residual / "model.pt")
    assert "paired" in read(output / "distilled/metrics.json")


def test_ranking_pilot_accepts_only_development_data(dataset, residual, tmp_path):  # noqa: F811
    args = SimpleNamespace(manifest=dataset.manifest, root=dataset.root, reference=residual, output=tmp_path / "pilot")
    with pytest.raises(ValueError, match="development-only"):
        matched_pilot.run(args)
    with dataset.manifest.open(newline="", encoding="utf-8") as stream:
        rows = [row for row in csv.DictReader(stream) if row["split"] in ("train", "calibration", "validation")]
    args.manifest = tmp_path / "development.csv"
    with args.manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    matched_pilot.run(args)
    for name in ("baseline", "control", "ranking"):
        assert 0 <= read(args.output / name / "metrics.json")["auroc"] <= 1


def test_figures_and_case_review(dataset, residual, tmp_path):  # noqa: F811
    metrics = read(residual / "metrics.json")
    report.diagnostic_plots(metrics, tmp_path)
    report.inspect_examples(metrics, residual / "validation.csv", dataset.manifest, dataset.root, tmp_path)
    assert (tmp_path / "reliability.png").stat().st_size and (tmp_path / "risk-coverage.png").stat().st_size
    assert read(tmp_path / "case-review.json")
