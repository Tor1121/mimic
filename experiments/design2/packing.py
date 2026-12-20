"""Add the packed receive queues to the two-feature layout in a new worktree."""
import argparse
import json
from pathlib import Path

from combine import DIRECTORY
from prepare import feature_patch, git
import routed

SPEC = json.loads((DIRECTORY / "packing.json").read_bytes())

# The layout already contains the pin lookup fix. The register definitions
# and host reset also have to preserve the other two opt-in controls.
RESOLVED = ("verif/layout/electrical.py", "src/mimic_regs.vh", "sw/mimic/host.py", "sw/mimic/regs.py")


def check(repo):
    git(repo, "diff", "--cached", "--check", SPEC["prior"])
    changes = git(repo, "diff", "--cached", "--no-renames", "--name-status", SPEC["prior"])
    for line in changes.splitlines():
        state, name = line.split("\t")
        if state == "A":
            continue
        if state != "M" or not name.startswith(("src/", "sw/mimic/")):
            raise ValueError(f"Unexpected change to {name}")
    if git(repo, "write-tree") != SPEC["staged_tree"]:
        raise ValueError("Wrong combined design")
    if git(repo, "write-tree", "--prefix=src/") != SPEC["source"]:
        raise ValueError("Wrong combined hardware")
    return SPEC["source"]


def add_queues(repo):
    routed.check(repo)
    if routed.SPEC["staged_tree"] != SPEC["prior"]:
        raise ValueError("Use the two-feature layout with both routing fixes")
    git(repo, "apply", "--cached", "--whitespace=error",
        *("--exclude=" + name for name in RESOLVED), feature_patch("queue"))
    if git(repo, "write-tree") != SPEC["before_integration"]:
        raise ValueError("Wrong queue patch")
    git(repo, "apply", "--cached", "--whitespace=error", DIRECTORY / "packing.patch")
    return check(repo)


def prepare(repo):
    routed.prepare(repo)
    source = add_queues(repo)
    git(repo, "checkout-index", "--force", "--all")
    git(repo, "diff", "--exit-code")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print("Experimental src/ tree", prepare(args.directory))
