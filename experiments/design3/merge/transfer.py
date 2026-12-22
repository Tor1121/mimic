# SPDX-License-Identifier: Apache-2.0
"""Extract the two E1 writer cones in a fresh directory for transfercheck.py."""
import argparse
from hashlib import sha1
import json
from pathlib import Path
import sys

from extract import HERE, cut, elaborate, require


def stage(chip):
    """Compare the staged file bytes to the experiment's recorded E1 src identity."""
    src = chip / "src"

    def digest(kind, payload):
        return sha1(f"{kind} {len(payload)}\0".encode() + payload).digest()

    files = sorted(src.iterdir())
    require(files and all(f.is_file() and not f.is_symlink() for f in files), "Expected flat src")
    tree = b"".join(b"100644 " + f.name.encode() + b"\0" + digest("blob", f.read_bytes()) for f in files)
    actual = digest("tree", tree).hex()
    expected = json.loads((HERE.parent / "identity.json").read_text())["variants"]["e1"]["src"]
    require(actual == expected, "Different E1 source")
    return actual


def prepare(chip, out):
    src = chip / "src"
    before = stage(chip)
    package, = src.glob("tt_um_*.v")
    out.mkdir()
    for kind in ("ff", "latch"):
        work = out / kind
        work.mkdir()
        elaborate(src, work, src / "mimic_core.v", package, kind == "latch")
        n = cut(work / "raw.json", work / "pad.json", package.stem, kind == "latch", False)
        require(n == 96, "Different auxiliary cut ports")
        print(kind, "E1 writer cone extracted", file=sys.stderr, flush=True)
    require(stage(chip) == before, "E1 source changed during extraction")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("e1", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    prepare(args.e1.resolve(), args.out.resolve())
