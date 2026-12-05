"""Rescore the locked receipt-dense-v1 checkpoints at a 112 px stride with int8 weights, for latency.

The high-pass input and the max-pooled head stay in fp32. The MobileNetV3 feature blocks are statically
quantized (FX graph mode, oneDNN engine) except the first two, which see the high-pass residual and lose most
of the ranking when quantized. Activation ranges come from tiles of the first calibration receipts only.
Mode "frozen" is the lossless control: the same fp32 features traced and frozen. Mode "fp32" is the plain
stride-112 scorer, re-timed under the same load.
"""

import argparse
import copy
import csv
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from PIL import Image, ImageOps
from torch import nn

from research.receipt import dense
from research.receipt.dense_stride import STRIDE, predict

FP32_BLOCKS = ("0", "1")
CALIBRATION_RECEIPTS, TILES_PER_RECEIPT = 32, 32
MODES = ("int8", "frozen", "fp32")


def open_rgb(path):
    with Image.open(path) as source:
        return ImageOps.exif_transpose(source).convert("RGB")


def calibration_tiles(manifest, root):
    side, tiles = dense.RECIPE["side"], []
    for row in dense.read_split(manifest, "calibration")[:CALIBRATION_RECEIPTS]:
        pixels = np.asarray(open_rgb(root / row["image_path"]))
        origins = dense.tile_origins(pixels.shape[1], pixels.shape[0], side, STRIDE)[:TILES_PER_RECEIPT]
        tiles += [dense.crop(pixels, x, y, side) for x, y in origins]
    return torch.from_numpy(np.stack(tiles)).permute(0, 3, 1, 2)


class FastDense(nn.Module):
    """The dense detector's forward with its feature extractor swapped out."""

    def __init__(self, model, features):
        super().__init__()
        self.model, self.features = model, features

    def normalized(self, images):
        pixels = images.float() / 255
        kernel = dense.RECIPE["highpass_kernel"]
        smooth = nn.functional.avg_pool2d(pixels, kernel, stride=1, padding=kernel // 2, count_include_pad=False)
        residual = ((pixels - smooth) * dense.RECIPE["highpass_gain"] + .5).clamp(0, 1)
        return (residual - self.model.mean) / self.model.std

    def forward(self, images):
        features = self.features(self.normalized(images))
        return self.model.head(features.amax(dim=(2, 3))).flatten()


@torch.inference_mode()
def build(model, mode, manifest, root):
    if mode == "fp32":
        return model
    inputs = FastDense(model, model.features).normalized(calibration_tiles(manifest, root))
    if mode == "frozen":
        features = torch.jit.optimize_for_inference(torch.jit.trace(copy.deepcopy(model.features), inputs[:8]))
        return FastDense(model, features)
    from torch.ao.quantization import get_default_qconfig_mapping
    from torch.ao.quantization.quantize_fx import convert_fx, prepare_fx
    torch.backends.quantized.engine = "onednn"
    mapping = get_default_qconfig_mapping("onednn")
    for name in FP32_BLOCKS:
        mapping = mapping.set_module_name(name, None)
    features = prepare_fx(copy.deepcopy(model.features), mapping, (inputs[:8],))
    for batch in inputs.split(64):
        features(batch)
    return FastDense(model, convert_fx(features))


def score(args):
    base, _ = dense.load_dense(args.checkpoint)
    model = build(base, args.mode, args.manifest, args.root)
    rows = dense.read_split(args.manifest, args.split)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("sample_id", "source_group", "corpus", "label", "logit", "bbox", "milliseconds"))
        for row in rows:
            start = perf_counter()
            logit, box, _ = predict(model, open_rgb(args.root / row["image_path"]))
            milliseconds = (perf_counter() - start) * 1000
            writer.writerow((row["sample_id"], row["source_group"], row["source_dataset"],
                             int(row["label"] == "manipulated"), logit, " ".join(map(str, box)), milliseconds))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--split", choices=("validation",), required=True)
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=8)
    arguments = parser.parse_args()
    torch.set_num_threads(arguments.threads)
    score(arguments)
