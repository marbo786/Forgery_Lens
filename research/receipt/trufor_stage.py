"""Stage the pinned TruFor source tree and official weights for research.receipt.trufor_full.

Every file is checked against results/trufor-upstream/provenance.json before it is written,
so a staged tree is byte-identical to the one used for the recorded panel results.
"""
import argparse
from hashlib import md5, sha1
import io
import json
from pathlib import Path
import shutil
import urllib.request
from zipfile import ZipFile

from research.manifest import file_sha256
from research.receipt.trufor_full import UPSTREAM, WEIGHTS

PROVENANCE = Path("results/trufor-upstream/provenance.json")
SOURCE_DIR = "test_docker/src"
WEIGHTS_URL = "https://www.grip.unina.it/download/prog/TruFor/TruFor_weights.zip"
# The vendored timm modules are imported as a package, which needs these re-exports.
TIMM_SHIM = ("from .drop import DropPath\n"
             "from .helpers import to_2tuple\n"
             "from .weight_init import trunc_normal_\n")


def git_blob(data):
    return sha1(b"blob %d\0" % len(data) + data).hexdigest()


def download(url):
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def checked(data, expected, name):
    # Windows checkouts may have converted line endings; the recorded hashes accept either.
    if expected not in {git_blob(data), git_blob(data.replace(b"\r\n", b"\n"))}:
        raise ValueError(f"Pinned file hash mismatch: {name}")
    return data


def stage_source(output=UPSTREAM, provenance_path=PROVENANCE, fetch=download):
    provenance = json.loads(Path(provenance_path).read_text(encoding="utf-8"))
    files = {}
    for name, blob in provenance["source_git_blobs"].items():
        url = (f"https://raw.githubusercontent.com/{provenance['source_repository']}/"
               f"{provenance['source_commit']}/{SOURCE_DIR}/{name}")
        files[Path("src", name)] = checked(fetch(url), blob, name)
    for dependency in provenance["dependency_files"]:
        url = (f"https://raw.githubusercontent.com/{dependency['repository']}/"
               f"{dependency['ref']}/{dependency['path']}")
        files[Path("deps", dependency["path"])] = checked(fetch(url), dependency["git_blob"],
                                                          dependency["path"])
    files[Path("deps/timm/models/layers/__init__.py")] = TIMM_SHIM.encode()
    files[Path("provenance.json")] = Path(provenance_path).read_bytes()
    output = Path(output)
    for relative, data in files.items():
        target = output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    return output


def stage_weights(output=WEIGHTS, provenance_path=PROVENANCE, url=WEIGHTS_URL, fetch=download):
    provenance = json.loads(Path(provenance_path).read_text(encoding="utf-8"))
    archive = fetch(url)
    if md5(archive).hexdigest() != provenance["archive_md5"]:
        raise ValueError("Official TruFor archive MD5 mismatch")
    with ZipFile(io.BytesIO(archive)) as bundle:
        members = [name for name in bundle.namelist() if name.endswith("trufor.pth.tar")]
        if len(members) != 1:
            raise ValueError("Expected exactly one trufor.pth.tar in the official archive")
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        with bundle.open(members[0]) as source, output.open("wb") as target:
            shutil.copyfileobj(source, target)
    if file_sha256(output) != provenance["checkpoint_sha256"]:
        output.unlink()
        raise ValueError("Extracted TruFor checkpoint SHA-256 mismatch")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-weights", action="store_true", help="stage only the source tree")
    args = parser.parse_args()
    print(f"Staged pinned source in {stage_source()}")
    if not args.skip_weights:
        print(f"Staged verified checkpoint at {stage_weights()}")


if __name__ == "__main__":
    main()
