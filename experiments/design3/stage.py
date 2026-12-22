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


def spec():
    return json.loads((HERE / "identity.json").read_bytes())


def create(path):
    s = spec()
    old = json.loads((PREVIOUS / "identity.json").read_bytes())
    require((old["tree"], old["src"]), (s["parent"], s["parent_src"]))
    patch = (HERE / "pio" / "compat.patch").read_bytes()
    require(hashlib.sha256(patch).hexdigest(), s["patch_sha256"])
    if path.exists():
        raise ValueError("Choose a fresh destination")
    subprocess.run([sys.executable, "-B", PREVIOUS / "stage.py", path], check=True, cwd=REPO)
    require(git(path, "write-tree"), s["parent"])
    git(path, "apply", "--index", "--whitespace=error", "-", data=patch)
    names = git(path, "diff", "--cached", "--name-only", s["parent"])
    require(set(names.splitlines()), ALLOWED)
    require(git(path, "diff", "--name-only"), "")
    require(git(path, "write-tree"), s["tree"])
    require(git(path, "write-tree", "--prefix=src/"), s["src"])
    print("Design 3 tree", s["tree"])
    print("Design 3 src/", s["src"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new worktree to create")
    create(parser.parse_args().path.resolve())
