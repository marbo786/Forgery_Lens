"""Dependency pins must agree across pyproject.toml, constraints.txt and the requirements files.

The project installs through several entry points (scripts/setup.py with constraints.txt, the API Docker image,
the research and demo requirement sets), so the same package is pinned in more than one place. This keeps the
copies from drifting apart.
"""

import re
from collections import defaultdict
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REQUIREMENT_FILES = ["constraints.txt", *(str(p.relative_to(ROOT)) for p in sorted(ROOT.glob("*/requirements*.txt")))]
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)\s*(?:;\s*(.+))?$")


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def pins():
    """{package: {(version, marker): [file, ...]}}; local tags such as +cpu are build variants of one version."""
    found = defaultdict(lambda: defaultdict(list))
    for name in REQUIREMENT_FILES:
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith("-"):
                continue
            match = PIN.match(line)
            assert match, f"{name}: unpinned or unparsable requirement {line!r}"
            package, version, marker = match.groups()
            found[normalize(package)][(version.split("+", 1)[0], (marker or "").replace(" ", ""))].append(name)
    return found


def test_every_pin_agrees_across_files():
    conflicts = {package: {f"{version} {marker}".strip(): files for (version, marker), files in variants.items()}
                 for package, variants in pins().items()
                 if len({marker for _, marker in variants}) != len(variants)}
    assert not conflicts, f"Conflicting pins: {conflicts}"


def test_pyproject_dependencies_are_pinned_in_constraints():
    tomllib = pytest.importorskip("tomllib")  # standard library from Python 3.11
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    declared = list(project["dependencies"])
    for extra in project.get("optional-dependencies", {}).values():
        declared.extend(extra)
    constrained = {package for package, variants in pins().items()
                   if any("constraints.txt" in files for files in variants.values())}
    missing = sorted({normalize(re.split(r"[<>=!~;\[ ]", item, maxsplit=1)[0]) for item in declared} - constrained)
    assert not missing, f"pyproject.toml dependencies without a pin in constraints.txt: {missing}"


def test_api_lock_matches_its_requirements():
    def versions(name):
        lines = (ROOT / "api" / name).read_text(encoding="utf-8").splitlines()
        return {line.split()[0] for line in lines if "==" in line and not line.startswith("#")}

    assert versions("requirements.txt") <= versions("requirements.lock")
