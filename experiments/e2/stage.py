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


def guide_inputs(spec):
    """The frozen patches are inputs only. Convert the auxiliary reader in memory."""
    old, current = b"block.getDb().getTech()", b"block.getTech()"
    for name, expected in spec["guide_inputs"].items():
        payload = (HERE.parent / name).read_bytes()
        require(hashlib.sha256(payload).hexdigest(), expected)
        require(payload.count(old), 1)
        if name.endswith("runtime.py"):
            runtime = payload.replace(old, current)
            require(hashlib.sha256(runtime).hexdigest(), spec["runtime_sha256"])
            require(b"block.getDb(" in runtime, False)
            compile(runtime, name, "exec")
    return runtime


def verify_dev4(chip, spec):
    guide_inputs(spec)
    layout = chip / "verif/layout"
    for file, key in ((layout / "obstacle.py", "guide"), (layout / "strength.py", "reader"),
                      (chip / "src/librelane_plugin_mimic_repair.py", "plugin")):
        require(hashlib.sha256(file.read_bytes()).hexdigest(), spec[key + "_sha256"])
    for name in ("corner.tcl", "test_corner.py"):
        require((layout / name).exists(), False)
    for directory in (chip / "src", chip / "verif"):
        for file in directory.rglob("*.py"):
            require(any(call in file.read_bytes() for call in (b"block.getDb(", b"block.getDataBase(")), False)


def stage(path, layout=False, command=False, reply=False, board=False, tracking=False, guides=False, timing=False,
          drive=False, legacy=False):
    spec = json.loads((HERE / "identity.json").read_bytes())
    create(path, "e1")
    require(git(path, "write-tree", "--prefix=src/"), spec["parent"])
    depth = 5 if drive else 4 if layout else 3 if legacy else 2 if timing else 1 if guides else 0
    layers = spec["layers"][:2 if depth else 1]
    expected_src = {}
    for adapter in ("guide_api", "sta_api", "leaf", "dev4", "drive")[:depth]:
        api = json.loads((HERE / (adapter + ".json")).read_bytes())
        require(layers[-1][2], api["parent"])
        layers.append(api["layer"])
        if adapter in ("leaf", "drive", "dev4"):
            expected_src[api["layer"][0]] = api["src"]
        if adapter == "dev4":
            direct = api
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
        if name == "dev4.patch":
            require(git(path, "diff", "--name-only", direct["parent"], tree), "verif/layout/obstacle.py")
            verify_dev4(path, direct)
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
    group.add_argument("--legacy-layout", action="store_true", help="Reproduce already started routes only")
    group.add_argument("--drive", action="store_true", help="Stage the separate post-route data repair script")
    group.add_argument("--guides", action="store_true", help="Recreate the earlier dev4 guide checkpoint")
    group.add_argument("--timing", action="store_true", help="Recreate sizing before clock repair")
    group.add_argument("--command", action="store_true")
    group.add_argument("--reply", action="store_true")
    group.add_argument("--board", action="store_true")
    group.add_argument("--tracking", action="store_true")
    args = parser.parse_args()
    stage(args.path.resolve(), args.layout, args.command, args.reply, args.board, args.tracking, args.guides,
          args.timing, args.drive, args.legacy_layout)
