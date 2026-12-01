import pytest

pytest.importorskip("torch")

from hashlib import md5, sha256
import io
import json
from zipfile import ZipFile

import numpy as np
from PIL import Image
import torch
from torch import nn

from research.receipt.trufor_full import Runner
from research.receipt.trufor_stage import TIMM_SHIM, git_blob, stage_source, stage_weights


def write_provenance(tmp_path, **extra):
    sources = {"config.py": b"A = 1\n", "models/net.py": b"B = 2\r\n"}
    dependency = b"def helper():\n    pass\n"
    provenance = {
        "source_repository": "owner/repo", "source_commit": "abc",
        "source_git_blobs": {name: git_blob(data.replace(b"\r\n", b"\n")) for name, data in sources.items()},
        "dependency_files": [{"path": "timm/models/layers/drop.py", "repository": "owner/timm",
                              "ref": "v1", "git_blob": git_blob(dependency)}],
        **extra,
    }
    path = tmp_path / "provenance.json"
    path.write_text(json.dumps(provenance), encoding="utf-8")
    responses = {f"https://raw.githubusercontent.com/owner/repo/abc/test_docker/src/{name}": data
                 for name, data in sources.items()}
    responses["https://raw.githubusercontent.com/owner/timm/v1/timm/models/layers/drop.py"] = dependency
    return path, responses


def test_stage_source_verifies_and_writes_the_pinned_tree(tmp_path):
    provenance, responses = write_provenance(tmp_path)
    output = stage_source(tmp_path / "upstream", provenance, responses.__getitem__)
    assert (output / "src/models/net.py").read_bytes() == b"B = 2\r\n"
    assert (output / "deps/timm/models/layers/__init__.py").read_text() == TIMM_SHIM
    assert (output / "provenance.json").read_bytes() == provenance.read_bytes()


def test_stage_source_rejects_a_changed_file(tmp_path):
    provenance, responses = write_provenance(tmp_path)
    responses[next(iter(responses))] = b"tampered\n"
    with pytest.raises(ValueError, match="hash mismatch"):
        stage_source(tmp_path / "upstream", provenance, responses.__getitem__)
    assert not (tmp_path / "upstream").exists()


def zipped(payload):
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as bundle:
        bundle.writestr("weights/trufor.pth.tar", payload)
    return buffer.getvalue()


def test_stage_weights_checks_archive_and_checkpoint(tmp_path):
    archive = zipped(b"checkpoint")
    provenance, _ = write_provenance(tmp_path, archive_md5=md5(archive).hexdigest(),
                                     checkpoint_sha256=sha256(b"checkpoint").hexdigest())
    target = stage_weights(tmp_path / "w/trufor.pth.tar", provenance, "url", lambda url: archive)
    assert target.read_bytes() == b"checkpoint"
    with pytest.raises(ValueError, match="MD5"):
        stage_weights(tmp_path / "x.tar", provenance, "url", lambda url: zipped(b"other"))


class FakeTruFor(nn.Module):
    def __init__(self, fail=False):
        super().__init__()
        self.weight = nn.Parameter(torch.zeros(1))
        self.fail = fail

    def forward(self, rgb):
        if self.fail:
            raise torch.cuda.OutOfMemoryError("simulated")
        height, width = rgb.shape[-2:]
        logits = torch.zeros(1, 2, height, width)
        logits[:, 1] = rgb.mean(dim=1)
        return logits, torch.zeros(1, 1, height, width), torch.tensor([[0.]]), None


def test_runner_rescores_on_cpu_after_gpu_out_of_memory():
    runner = Runner(FakeTruFor(), torch.device("cpu"))
    runner.model = FakeTruFor(fail=True)
    image = Image.fromarray(np.full((4, 6, 3), 128, dtype=np.uint8))
    score, heatmap = runner(image, "spec:1")
    assert score == .5 and heatmap.shape == (4, 6)
    assert runner.fallbacks == ["spec:1"]


def test_metrics_need_no_private_comparators_or_forms(tmp_path, monkeypatch):
    import csv

    from research.receipt import trufor_full

    artifacts = tmp_path / "artifacts"
    receipts = artifacts / "receipt-protocol-v1-contained/manifest.csv"
    receipts.parent.mkdir(parents=True)
    generator = np.random.default_rng(3)
    manifest, tables = [], {"calibration": [], "validation": []}
    for role in tables:
        for group in range(12):
            for label in ("authentic", "manipulated"):
                sample = f"{role}{group}:{label}"
                manifest.append({"sample_id": sample, "source_group": f"{role}{group}",
                                 "source_dataset": "cord", "label": label, "split": role})
                tables[role].append({"sample_id": sample, "source_group": f"{role}{group}", "corpus": "cord",
                                     "label": int(label == "manipulated"), "logit": generator.random(),
                                     "iou": .1, "hit": 1, "native_mask_iou_at_0_5": .2,
                                     "milliseconds": 5, "peak_working_set_bytes": 10})
    with receipts.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, manifest[0].keys())
        writer.writeheader()
        writer.writerows(manifest)
    output = tmp_path / "out"
    output.mkdir()
    for role, table in tables.items():
        with (output / f"trufor-{role}.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, table[0].keys())
            writer.writeheader()
            writer.writerows(table)
        (output / f"trufor-{role}.provenance.json").write_text("{}")
    monkeypatch.setattr(trufor_full, "ARTIFACTS", artifacts)
    monkeypatch.setattr(trufor_full, "RECEIPTS", receipts)
    monkeypatch.setattr(trufor_full, "FORMS", artifacts / "missing-forms.csv")
    trufor_full.evaluate_completed(output)
    result = json.loads((output / "trufor-validation.metrics.json").read_text())
    assert result["documents"] == 24 and result["comparator"] is None
    assert "paired_auroc_delta" not in result
