"""Rescore the locked receipt-dense-v1 checkpoints with a coarser inference stride, for latency.

Only the tile stride changes: 112 px (no overlap) instead of 56 px, which cuts the tiles per receipt by
about four. The checkpoints, the high-pass input, the top-3 tile mean and the score table format are the
dense module's own; that module is imported unchanged, so its lock still covers the networks. Reserved
splits need this module's own lock, written after the validation pilot, covering stride, code and
checkpoints.
"""

import argparse
import csv
import json
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
from PIL import Image, ImageOps

from research.manifest import file_sha256
from research.receipt import dense

STRIDE = 112


@torch.inference_mode()
def predict(model, image, stride=STRIDE, batch_size=256):
    side, pixels = dense.RECIPE["side"], np.asarray(image)
    origins = dense.tile_origins(image.width, image.height, side, stride)
    tiles = torch.from_numpy(np.stack([dense.crop(pixels, x, y, side) for x, y in origins])).permute(0, 3, 1, 2)
    scores = torch.cat([model(batch) for batch in tiles.split(batch_size)])
    x, y = origins[int(scores.argmax())]
    box = (x, y, min(x + side, image.width), min(y + side, image.height))
    return scores.topk(min(dense.RECIPE["top_k"], len(scores))).values.mean().item(), box, len(origins)


def check_lock(lock_path, fit, split):
    if split not in dense.RESERVED:
        return
    if lock_path is None:
        raise ValueError(f"Scoring {split} needs the stride lock")
    record = json.loads(lock_path.read_text(encoding="utf-8"))
    if (fit["checkpoint_sha256"] not in record["checkpoints"].values() or record["stride"] != STRIDE
            or record["code_sha256"] != file_sha256(Path(__file__))):
        raise ValueError("Checkpoint, stride or code is not covered by the lock")


def score(args):
    model, fit = dense.load_dense(args.checkpoint)
    check_lock(args.lock, fit, args.split)
    rows = dense.read_split(args.manifest, args.split)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    tiles = []
    with args.output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("sample_id", "source_group", "corpus", "label", "logit", "iou", "hit", "bbox",
                         "milliseconds", "condition"))
        for row in rows:
            start = perf_counter()
            with Image.open(args.root / row["image_path"]) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            logit, box, count = predict(model, image)
            milliseconds = (perf_counter() - start) * 1000
            tiles.append(count)
            label = row["label"] == "manipulated"
            iou = hit = ""
            if label:
                with Image.open(args.root / row["mask_path"]) as source:
                    mask = ImageOps.exif_transpose(source).convert("L")
                if mask.size != image.size:
                    raise ValueError("Image/mask raster mismatch")
                intersection = mask.crop(box).histogram()[255]
                area = (box[2] - box[0]) * (box[3] - box[1])
                iou = intersection / (area + mask.histogram()[255] - intersection)
                hit = int(intersection > 0)
            writer.writerow((row["sample_id"], row["source_group"], row["source_dataset"], int(label), logit,
                             iou, hit, " ".join(map(str, box)), milliseconds, "clean"))
    print(f"{len(rows)} receipts, median {float(np.median(tiles)):.0f} tiles")


def lock(args):
    fits = {folder.name: dense.load_dense(folder)[1] for folder in args.checkpoints}
    record = {"run": "receipt-dense-stride112-v1", "stride": STRIDE, "code_sha256": file_sha256(Path(__file__)),
              "dense_code_sha256": file_sha256(Path(dense.__file__)), "manifest_sha256": file_sha256(args.manifest),
              "checkpoints": {name: fit["checkpoint_sha256"] for name, fit in fits.items()},
              "note": "Stride fixed in advance; reserved splits are scored once after this lock."}
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    score_parser = commands.add_parser("score")
    score_parser.add_argument("--checkpoint", type=Path, required=True)
    score_parser.add_argument("--root", type=Path, required=True)
    score_parser.add_argument("--split", choices=("calibration", "validation", *dense.RESERVED), required=True)
    score_parser.add_argument("--lock", type=Path)
    lock_parser = commands.add_parser("lock")
    lock_parser.add_argument("checkpoints", type=Path, nargs="+")
    for command in (score_parser, lock_parser):
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--threads", type=int, default=8)
    arguments = parser.parse_args()
    torch.set_num_threads(arguments.threads)
    (score if arguments.command == "score" else lock)(arguments)
