"""The studio's published numbers must trace back to recorded evidence.

The first two tests need only the repository, so CI runs them. The others rerun the exporters and need the
private workspace; they skip when it is absent.
"""

import importlib.util
import json
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web/frontend/data"
if not DATA.is_dir():  # the container QA image leaves out the website
    pytest.skip("Website data is not present", allow_module_level=True)
SOURCES = json.loads((DATA / "results.json").read_text(encoding="utf-8"))["sources"]
EVIDENCE = {entry["path"]: entry["sha256"] for entry in SOURCES.values() if "sha256" in entry}
RUN = "artifacts/receipt-study-v1/residual-42"
LOCK = "artifacts/receipt-retrospective-v1/freeze.json"
# Scores come from floating-point kernels that differ slightly between CPUs; every other field must match exactly.
TOLERANCE = {"logit": 1e-5, "calibrated_probability": 1e-6, "confidence": 1e-6}


def test_evidence_digests_match_the_recorded_manifest():
    lines = (ROOT / "results/private-artifacts.sha256").read_text(encoding="utf-8").splitlines()
    recorded = {path: digest for digest, path in (line.split("  ", 1) for line in lines)}
    assert EVIDENCE and EVIDENCE.items() <= recorded.items()


def test_public_evidence_copies_match_the_published_digests():
    checked = 0
    for path, digest in EVIDENCE.items():
        copy = ROOT / path.replace("artifacts/", "results/", 1)
        if path.endswith(".json"):  # per-document CSVs stay private
            assert sha256(copy.read_bytes()).hexdigest() == digest, path
            checked += 1
    assert checked == 7


def exporter(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / f"web/frontend/scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.artifacts(*EVIDENCE)
def test_results_export_is_byte_identical(tmp_path, monkeypatch):
    module = exporter("export-results")
    monkeypatch.setattr(module, "OUTPUT", tmp_path)
    module.main()
    assert (tmp_path / "results.json").read_bytes() == (DATA / "results.json").read_bytes()


def assert_same(actual, expected, key=""):
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for name in expected.keys() - {"inference_ms"}:
            assert_same(actual[name], expected[name], name)
    elif isinstance(expected, list):
        assert len(actual) == len(expected), key
        for left, right in zip(actual, expected, strict=True):
            assert_same(left, right, key)
    elif key in TOLERANCE:
        assert actual == pytest.approx(expected, abs=TOLERANCE[key], rel=0), key
    else:
        assert actual == expected, key


@pytest.mark.artifacts(LOCK, f"{RUN}/fit.json", f"{RUN}/model.pt", f"{RUN}/calibration.csv")
def test_saved_specimens_replay():
    pytest.importorskip("torch")
    from research.receipt.demo import FrozenReceiptDemo, decode_upload

    demo = FrozenReceiptDemo()
    for name, saved in json.loads((DATA / "sample-results.json").read_text(encoding="utf-8")).items():
        content = (ROOT / f"web/specimens/{name}.png").read_bytes()
        assert sha256(content).hexdigest() == saved["sha256"]
        assert_same(demo.analyze(decode_upload(content)) | {"analysis_id": f"fixture-{name}"}, saved["result"])
