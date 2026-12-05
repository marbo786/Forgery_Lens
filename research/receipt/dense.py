"""Train and score a dense, mask-supervised receipt edit detector with image-only inference.

Edited receipts in this cohort match their originals outside the edit mask, so each mask gives exact tile
labels. Training cuts many jittered tiles around every edit and pairs each with the same tile from the
untouched original, so the only difference the model can learn is the edit itself. The network sees a
high-pass residual and keeps the strongest location in each tile. Inference scores overlapping tiles and
pools the top three. Masks are used for training supervision and for localization metrics only.
"""

import argparse
import csv
from hashlib import sha256
import json
import platform
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageOps
import torch
from torch import nn
from torch.nn import functional as F
from torchvision.models import mobilenet_v3_small

from research.manifest import file_sha256
from research.receipt.protocol import verify_groups
from research.seeding import seed_everything

RECIPE = {
    "side": 112, "inference_stride": 56, "crops_per_pair": 12, "jitter": 36, "min_mask_pixels": 600,
    "min_mask_fraction": .3, "highpass_kernel": 5, "highpass_gain": 4., "epochs": 6, "batch_size": 128,
    "head_lr": 1e-3, "feature_lr": 3e-4, "weight_decay": .01, "top_k": 3,
}
RESERVED = ("test", "shifted_test")


class DenseDetector(nn.Module):
    def __init__(self, weights=None):
        super().__init__()
        backbone = mobilenet_v3_small()
        if weights is not None:
            backbone.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
        self.features, self.head = backbone.features, nn.Linear(576, 1)
        self.register_buffer("mean", torch.tensor([.485, .456, .406])[None, :, None, None])
        self.register_buffer("std", torch.tensor([.229, .224, .225])[None, :, None, None])

    def forward(self, images):
        pixels = images.float() / 255
        kernel = RECIPE["highpass_kernel"]
        smooth = F.avg_pool2d(pixels, kernel, stride=1, padding=kernel // 2, count_include_pad=False)
        residual = ((pixels - smooth) * RECIPE["highpass_gain"] + .5).clamp(0, 1)
        features = self.features((residual - self.mean) / self.std)
        return self.head(features.amax(dim=(2, 3))).flatten()


def read_split(manifest, split):
    with manifest.open(newline="", encoding="utf-8-sig") as stream:
        rows = [row for row in csv.DictReader(stream) if row["split"] == split]
    if not rows:
        raise ValueError(f"Manifest contains no {split} rows")
    return rows


def open_array(root, path, mode="RGB"):
    with Image.open(root / path) as source:
        return np.asarray(ImageOps.exif_transpose(source).convert(mode))


def crop(array, x, y, side):
    tile = array[y:y + side, x:x + side]
    if tile.shape[:2] != (side, side):
        pad = ((0, side - tile.shape[0]), (0, side - tile.shape[1])) + ((0, 0),) * (array.ndim - 2)
        tile = np.pad(tile, pad, mode="edge")
    return tile


def enough_mask(tile_pixels, mask_pixels):
    return tile_pixels >= min(RECIPE["min_mask_pixels"], RECIPE["min_mask_fraction"] * mask_pixels)


def matched_pairs(rows):
    pairs = {}
    for row in rows:
        slots = pairs.setdefault(row["sample_id"].split(":")[0], {})
        if row["label"] in slots:
            raise ValueError("Duplicate class within matched spec")
        slots[row["label"]] = row
    for spec, slots in sorted(pairs.items()):
        if set(slots) != {"genuine", "manipulated"}:
            raise ValueError(f"Spec {spec} lacks a genuine/edited pair")
        if slots["genuine"]["source_group"] != slots["manipulated"]["source_group"]:
            raise ValueError("Matched samples disagree on source grouping")
        yield slots["genuine"], slots["manipulated"]


def training_crops(rows, root, seed):
    """Three tiles per sampled edit location: the edit, the same box in the original, a random original box."""
    rng, side, jitter = np.random.default_rng(seed), RECIPE["side"], RECIPE["jitter"]
    tiles, targets, pairs = [], [], 0
    for genuine, edited in matched_pairs(rows):
        original, edit = open_array(root, genuine["image_path"]), open_array(root, edited["image_path"])
        mask = open_array(root, edited["mask_path"], "L") > 127
        if original.shape != edit.shape or mask.shape != edit.shape[:2] or not mask.any():
            raise ValueError("Invalid oriented receipt pair")
        height, width = mask.shape
        ys, xs = np.nonzero(mask)
        pairs += 1
        for _ in range(RECIPE["crops_per_pair"]):
            i = rng.integers(len(ys))
            x = int(np.clip(xs[i] - side // 2 + rng.integers(-jitter, jitter + 1), 0, max(0, width - side)))
            y = int(np.clip(ys[i] - side // 2 + rng.integers(-jitter, jitter + 1), 0, max(0, height - side)))
            if not enough_mask(crop(mask, x, y, side).sum(), mask.sum()):
                continue
            x2, y2 = int(rng.integers(0, max(1, width - side))), int(rng.integers(0, max(1, height - side)))
            tiles += [crop(edit, x, y, side), crop(original, x, y, side), crop(original, x2, y2, side)]
            targets += [1., 0., 0.]
    if not targets:
        raise ValueError("No training tiles")
    return torch.from_numpy(np.stack(tiles)).permute(0, 3, 1, 2).contiguous(), torch.tensor(targets), pairs


def train(args):
    seed_everything(args.seed, args.threads)
    verify_groups(args.manifest)
    start = perf_counter()
    x, y, pairs = training_crops(read_split(args.manifest, "train"), args.root, args.seed)
    build_seconds = perf_counter() - start
    model = DenseDetector(args.weights)
    step = torch.optim.AdamW([{"params": model.head.parameters(), "lr": RECIPE["head_lr"]},
                              {"params": model.features.parameters(), "lr": RECIPE["feature_lr"]}],
                             weight_decay=RECIPE["weight_decay"])
    epochs, batch = args.epochs, RECIPE["batch_size"]
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        step, max_lr=[RECIPE["head_lr"], RECIPE["feature_lr"]], total_steps=epochs * -(-len(y) // batch))
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=(y == 0).sum() / (y == 1).sum())
    generator = torch.Generator().manual_seed(args.seed)
    losses, epoch_seconds = [], []
    model.train()
    for epoch in range(epochs):
        began, total = perf_counter(), 0.
        for indices in torch.randperm(len(y), generator=generator).split(batch):
            inputs = x[indices]
            if torch.rand(1, generator=generator) < .5:
                inputs = inputs.flip(3)
            inputs = torch.rot90(inputs, int(torch.randint(4, (1,), generator=generator)), (2, 3))
            loss = loss_fn(model(inputs), y[indices])
            if not torch.isfinite(loss):
                raise ValueError("Non-finite training loss")
            step.zero_grad(set_to_none=True)
            loss.backward()
            step.step()
            schedule.step()
            total += loss.item() * len(indices)
        losses.append(total / len(y))
        epoch_seconds.append(perf_counter() - began)
        print(f"dense seed={args.seed} epoch={epoch + 1} loss={losses[-1]:.5f}", flush=True)
    args.output.mkdir(parents=True)
    torch.save(model.state_dict(), args.output / "model.pt")
    fit = {
        "mode": "dense", "seed": args.seed, "recipe": {**RECIPE, "epochs": epochs}, "training_pairs": pairs,
        "training_tiles": len(y), "positive_tiles": int(y.sum()), "losses": losses, "checkpoint_rule": "final epoch",
        "parameters": sum(value.numel() for value in model.parameters()), "threads": args.threads,
        "tile_build_seconds": build_seconds, "epoch_seconds": epoch_seconds,
        "deterministic_algorithms": torch.are_deterministic_algorithms_enabled(),
        "code_sha256": file_sha256(Path(__file__)), "training_manifest_sha256": file_sha256(args.manifest),
        "initial_weights_sha256": file_sha256(args.weights), "checkpoint_sha256": file_sha256(args.output / "model.pt"),
        "torch": torch.__version__, "python": platform.python_version(), "platform": platform.platform(),
    }
    (args.output / "fit.json").write_text(json.dumps(fit, indent=2) + "\n", encoding="utf-8")


def load_dense(folder):
    fit = json.loads((folder / "fit.json").read_text(encoding="utf-8"))
    if fit.get("mode") != "dense" or file_sha256(folder / "model.pt") != fit["checkpoint_sha256"]:
        raise ValueError("Checkpoint digest does not match dense fit metadata")
    model = DenseDetector()
    model.load_state_dict(torch.load(folder / "model.pt", map_location="cpu", weights_only=True))
    return model.eval(), fit


def tile_origins(width, height, side=RECIPE["side"], stride=RECIPE["inference_stride"]):
    def starts(length):
        last = max(0, length - side)
        return sorted(set(range(0, last + 1, stride)) | {last})
    return [(x, y) for y in starts(height) for x in starts(width)]


@torch.inference_mode()
def predict(model, image, batch_size=256):
    """Top-k mean of tile logits and the highest-scoring tile box."""
    side, pixels = RECIPE["side"], np.asarray(image)
    origins = tile_origins(image.width, image.height)
    tiles = torch.from_numpy(np.stack([crop(pixels, x, y, side) for x, y in origins])).permute(0, 3, 1, 2)
    scores = torch.cat([model(batch) for batch in tiles.split(batch_size)])
    x, y = origins[int(scores.argmax())]
    box = (x, y, min(x + side, image.width), min(y + side, image.height))
    return scores.topk(min(RECIPE["top_k"], len(scores))).values.mean().item(), box


def check_lock(lock_path, fit, split):
    if split not in RESERVED:
        return
    if lock_path is None:
        raise ValueError(f"Scoring {split} needs the recipe lock written before reserved scoring")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if fit["checkpoint_sha256"] not in lock["checkpoints"].values() or lock["code_sha256"] != fit["code_sha256"]:
        raise ValueError("Checkpoint or code is not covered by the lock")


def score(args):
    model, fit = load_dense(args.checkpoint)
    check_lock(args.lock, fit, args.split)
    rows = read_split(args.manifest, args.split)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("sample_id", "source_group", "corpus", "label", "logit", "iou", "hit", "bbox",
                         "milliseconds", "condition"))
        for row in rows:
            start = perf_counter()
            with Image.open(args.root / row["image_path"]) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            logit, box = predict(model, image)
            milliseconds = (perf_counter() - start) * 1000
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


def lock(args):
    """Freeze the recipe, code and checkpoints before any reserved split is scored."""
    fits = {folder.name: load_dense(folder)[1] for folder in args.checkpoints}
    codes = {fit["code_sha256"] for fit in fits.values()}
    if codes != {file_sha256(Path(__file__))}:
        raise ValueError("Checkpoints were trained with different code than the current module")
    record = {
        "run": "receipt-dense-v1", "recipe": RECIPE, "code_sha256": codes.pop(),
        "manifest_sha256": file_sha256(args.manifest),
        "checkpoints": {name: fit["checkpoint_sha256"] for name, fit in fits.items()},
        "calibration_role": "calibration", "selection_role": "validation", "reserved_roles": list(RESERVED),
        "operating_rule": "Platt scaling and genuine-quantile cutoffs fit on calibration; strict logit > cutoff",
        "note": "Recipe fixed from a single-seed validation pilot; reserved splits are scored once after this lock.",
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(record, stream, indent=2)
        stream.write("\n")
    print(sha256(args.output.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="action", required=True)
    fit_parser = commands.add_parser("train")
    fit_parser.add_argument("--weights", type=Path, required=True)
    fit_parser.add_argument("--root", type=Path, required=True)
    fit_parser.add_argument("--seed", type=int, default=42)
    fit_parser.add_argument("--epochs", type=int, default=RECIPE["epochs"])
    fit_parser.add_argument("--threads", type=int, default=8)
    score_parser = commands.add_parser("score")
    score_parser.add_argument("--checkpoint", type=Path, required=True)
    score_parser.add_argument("--root", type=Path, required=True)
    score_parser.add_argument("--split", choices=("calibration", "validation", *RESERVED), required=True)
    score_parser.add_argument("--lock", type=Path)
    score_parser.add_argument("--threads", type=int, default=8)
    lock_parser = commands.add_parser("lock")
    lock_parser.add_argument("checkpoints", type=Path, nargs="+")
    lock_parser.add_argument("--threads", type=int, default=1)
    for command in (fit_parser, score_parser, lock_parser):
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    if arguments.action == "train" and arguments.epochs < 1:
        parser.error("epochs must be positive")
    torch.set_num_threads(arguments.threads)
    {"train": train, "score": score, "lock": lock}[arguments.action](arguments)
