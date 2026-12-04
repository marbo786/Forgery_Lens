"""Regenerate the studio's saved specimen results. Needs the private frozen receipt artifacts."""

import json
from hashlib import sha256
from pathlib import Path

import torch

from research.receipt.demo import FrozenReceiptDemo, decode_upload


def main():
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    frozen = FrozenReceiptDemo()
    samples = {}
    root = Path(__file__).resolve().parents[3]
    for name in ("original", "edited", "blurred"):
        content = (root / "web/specimens" / f"{name}.png").read_bytes()
        image = decode_upload(content)
        frozen.analyze(image)  # warm-up, so the recorded time excludes first-call overhead
        result = frozen.analyze(image)
        result["analysis_id"] = "fixture-" + name
        samples[name] = {"sha256": sha256(content).hexdigest(), "result": result}
    output = root / "web/frontend/data/sample-results.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(samples, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\r\n")


if __name__ == "__main__":
    main()
