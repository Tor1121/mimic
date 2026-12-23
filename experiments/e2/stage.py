# SPDX-License-Identifier: Apache-2.0
"""Build the dual-CRC tree. Only the layout copy receives the guide patches."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from experiments.design3.stage import create, git, require


def stage(path, layout=False, command=False, reply=False, board=False, tracking=False, guides=False, timing=False,
          drive=False):
    spec = json.loads((HERE / "identity.json").read_bytes())
    create(path, "e1")
    require(git(path, "write-tree", "--prefix=src/"), spec["parent"])
    depth = 4 if drive else 3 if layout else 2 if timing else 1 if guides else 0
    layers = spec["layers"][:2 if depth else 1]
    expected_src = {}
    for adapter in ("guide_api", "sta_api", "leaf", "drive")[:depth]:
        api = json.loads((HERE / (adapter + ".json")).read_bytes())
        require(layers[-1][2], api["parent"])
        layers.append(api["layer"])
        if adapter in ("leaf", "drive"):
            expected_src[api["layer"][0]] = api["src"]
    depth = 4 if tracking else 3 if board else 2 if reply else 1 if command else 0
    for name in ("command", "reply", "board", "tracking")[:depth]:
        firmware = json.loads((HERE / (name + ".json")).read_bytes())
        require(layers[-1][2], firmware["parent"])
        layers.append(firmware["layer"])
    for name, digest, tree in layers:
        data = (HERE / name).read_bytes()
        require(hashlib.sha256(data).hexdigest(), digest)
        git(path, "apply", "--index", "--whitespace=error", "-", data=data)
        require(git(path, "write-tree"), tree)
        src = expected_src.get(name, spec["src"])
        if src != spec["src"]:
            require(git(path, "diff", "--name-only", spec["src"], src), "mimic_repair.tcl")
        require(git(path, "write-tree", "--prefix=src/"), src)
        require(git(path, "diff", "--name-only"), "")
        print(name, tree, src)
    if drive:
        require(git(path, "diff", "--name-only", api["parent"], tree), "src/mimic_repair.tcl")
        require(hashlib.sha256((path / "src/mimic_repair.tcl").read_bytes()).hexdigest(), api["script_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--layout", action="store_true")
    group.add_argument("--drive", action="store_true", help="Stage the separate post-route data repair script")
    group.add_argument("--guides", action="store_true", help="Recreate the earlier dev4 guide checkpoint")
    group.add_argument("--timing", action="store_true", help="Recreate sizing before clock repair")
    group.add_argument("--command", action="store_true")
    group.add_argument("--reply", action="store_true")
    group.add_argument("--board", action="store_true")
    group.add_argument("--tracking", action="store_true")
    args = parser.parse_args()
    stage(args.path.resolve(), args.layout, args.command, args.reply, args.board, args.tracking, args.guides,
          args.timing, args.drive)
