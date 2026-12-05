import json

import pytest

pytest.importorskip("torch")

import torch
from PIL import Image
from torch import nn

from research.receipt.trufor_full import bounded_attention


def test_large_attention_matches_direct_softmax():
    generator = torch.Generator().manual_seed(19)
    layer = nn.Module()
    layer.num_heads = 1
    layer.sr_ratio = 1
    layer.scale = .5
    layer.q = nn.Linear(4, 4)
    layer.kv = nn.Linear(4, 8)
    layer.proj = nn.Linear(4, 4)
    layer.proj_drop = nn.Identity()
    layer.eval()
    tokens = torch.randn(1, 3500, 4, generator=generator)

    def direct(module, values, height, width):
        query = module.q(values)
        key, value = module.kv(values).chunk(2, dim=-1)
        matrix = (query @ key.transpose(-1, -2)) * module.scale
        return module.proj(matrix.softmax(dim=-1) @ value)

    with torch.inference_mode():
        expected = direct(layer, tokens, 50, 70)
        actual = bounded_attention(layer, tokens, 50, 70, direct)
    torch.testing.assert_close(actual, expected, atol=2e-6, rtol=1e-5)


def test_oversized_images_leave_the_role_incomplete(tmp_path, monkeypatch):
    from research.receipt import trufor_full

    assets = tmp_path / "data/aiforge/assets"
    assets.mkdir(parents=True)
    for name, side in (("small", 10), ("large", 100)):
        Image.new("RGB", (side, side)).save(assets / f"{name}.png")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("sample_id,split,image_path\nlarge,test,large.png\nsmall,test,small.png\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(trufor_full, "RECEIPTS", manifest)
    monkeypatch.setattr(trufor_full, "model_from_official_files",
                        lambda: (torch.nn.Identity(), {"source_commit": "", "checkpoint_sha256": ""}))
    monkeypatch.setattr(trufor_full, "score_row", lambda model, row, *_: (row["sample_id"], *[0] * 11))
    command = ["trufor_full", "out", "--roles", "test", "--device", "cpu"]

    monkeypatch.setattr("sys.argv", [*command, "--max-pixels", "1000"])
    trufor_full.main()
    assert [row["sample_id"] for row in trufor_full.read_rows(tmp_path / "out/trufor-test.csv")] == ["small"]
    assert not (tmp_path / "out/trufor-test.provenance.json").exists()

    monkeypatch.setattr("sys.argv", command)
    trufor_full.main()
    assert len(trufor_full.read_rows(tmp_path / "out/trufor-test.csv")) == 2
    provenance = json.loads((tmp_path / "out/trufor-test.provenance.json").read_text(encoding="utf-8"))
    assert (provenance["documents_scored_this_run"], provenance["documents_from_earlier_runs"]) == (1, 1)
