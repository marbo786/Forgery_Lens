import pytest

torch = pytest.importorskip("torch")

from research.receipt import dense  # noqa: E402
from research.receipt.dense_int8 import FastDense  # noqa: E402


def test_fast_dense_matches_dense_forward():
    torch.manual_seed(0)
    model = dense.DenseDetector().eval()
    tiles = torch.randint(0, 256, (4, 3, 112, 112), dtype=torch.uint8)
    with torch.inference_mode():
        assert torch.allclose(FastDense(model, model.features)(tiles), model(tiles), atol=1e-5)
