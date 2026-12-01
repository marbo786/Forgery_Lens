"""Install the constrained development environment into the active interpreter.

PyTorch comes from its CPU-only wheel index when that is reachable. If the index is blocked or down, the same
versions are installed from PyPI instead; on Linux those wheels are larger because they bundle CUDA libraries,
but the code and test results are the same.
"""

from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TORCH = ("torch==2.12.0", "torchvision==0.27.0")
CPU_INDEX = "https://download.pytorch.org/whl/cpu"


def pip(*args, check=True):
    return subprocess.run([sys.executable, "-m", "pip", *args], cwd=ROOT, check=check).returncode


def install_torch():
    if sys.platform == "darwin":
        return  # macOS wheels on PyPI are already CPU-only; the constrained install below pulls them in.
    torch, vision = TORCH
    if pip("install", "--index-url", CPU_INDEX, torch + "+cpu", vision + "+cpu", check=False) == 0:
        return
    print(f"The PyTorch CPU index ({CPU_INDEX}) was unreachable; installing {torch} and {vision} from PyPI.",
          file=sys.stderr)
    pip("install", torch, vision)


if __name__ == "__main__":
    install_torch()
    pip("install", "-c", "constraints.txt", "-e", ".[research,dev]")
    pip("check")
