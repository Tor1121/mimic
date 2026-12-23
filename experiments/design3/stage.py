# SPDX-License-Identifier: Apache-2.0
"""Apply the named chip on top of the exact reviewed two-feature tree."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PREVIOUS = HERE.parent / "design2" / "candidate_a"
ALLOWED = {"src/mimic_core.v", "src/mimic_sm.v", "src/mimic_regs.vh",
           "sw/mimic/host.py", "sw/mimic/model.py", "sw/mimic/regs.py"}


def git(path, *args, data=None):
    return subprocess.check_output(["git", *args], cwd=path, input=data).decode().strip()


def require(actual, expected):
    if actual != expected:
        raise ValueError(f"Expected {expected}, got {actual}")


def spec(variant="b1"):
    root = json.loads((HERE / "identity.json").read_bytes())
    root["patches"] = ["pio/compat.patch"]
    root["layers"]["pio/compat.patch"] = root["patch_sha256"]
    if variant != "b1":
        root.update(root["variants"][variant])
    return root


def create(path, variant="b1"):
    s = spec(variant)
    old = json.loads((PREVIOUS / "identity.json").read_bytes())
    require((old["tree"], old["src"]), (s["parent"], s["parent_src"]))
    layers = []
    for name in s["patches"]:
        data = (HERE / name).read_bytes()
        require(hashlib.sha256(data).hexdigest(), s["layers"][name])
        layers.append(data)
    if path.exists():
        raise ValueError("Choose a fresh destination")
    subprocess.run([sys.executable, "-B", PREVIOUS / "stage.py", path], check=True, cwd=REPO)
    require(git(path, "write-tree"), s["parent"])
    for patch in layers:
        git(path, "apply", "--index", "--whitespace=error", "-", data=patch)
    names = git(path, "diff", "--cached", "--name-only", s["parent"])
    allowed = set(ALLOWED) if "pio/compat.patch" in s["patches"] else set()
    if "fair/order.patch" in s["patches"]:
        allowed.update({"src/mimic_store.v", "sw/mimic/store.py", "src/mimic_regs.vh", "sw/mimic/regs.py"})
    if "variants/immediate.patch" in s["patches"]:
        allowed.add("sw/mimic/debugger.py")
    if variant == "two-dev4":
        allowed.update({"src/config.json", "librelane_plugin_mimic.py", "flow/check_power_grid.tcl",
                        "flow/clock_gates.tcl", "verif/layout/clock_gates.py", "verif/layout/strength.py",
                        "verif/layout/corner.tcl", "verif/layout/test_corner.py",
                        "src/librelane_plugin_mimic_repair.py"})
    if variant in ("two-rim", "two-dev4"):
        allowed.add("verif/layout/obstacle.py")
    if variant in ("two", "two-rim", "two-dev4"):
        allowed.update({"src/mimic_crc.v", "sw/tests/test_dual_crc.py", "sw/tests/test_crc_seed_paths.py",
                        "test/dual_crc_pins.py", "verif/lockstep/dual_crc.py"})
    require(set(names.splitlines()), allowed)
    require(git(path, "diff", "--name-only"), "")
    require(git(path, "write-tree"), s["tree"])
    require(git(path, "write-tree", "--prefix=src/"), s["src"])
    print("Design 3 tree", s["tree"])
    print("Design 3 src/", s["src"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new worktree to create")
    parser.add_argument("--variant", choices=["b1", *spec()["variants"]], default="b1")
    a = parser.parse_args()
    create(a.path.resolve(), a.variant)
