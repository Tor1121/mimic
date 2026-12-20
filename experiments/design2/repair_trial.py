"""Try the combined chip's routing repair on a single feature's own placement."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import combine
import guided
import prepare
from prepare import BASE, HERE, OPTIONS, REPO, git
import routed

RECORD = HERE / "timing" / "individual.json"
TRIALS = json.loads(RECORD.read_bytes())
REPAIR = ("src/librelane_plugin_mimic_repair.py", "src/mimic_repair.tcl", "verif/layout")


def scripts(repo):
    """Build the donor in a separate index. No trial reads an earlier layout."""
    with TemporaryDirectory() as tmp, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index")):
        git(repo, "read-tree", combine.BASE)
        combine.stage(repo)
        guided.route(repo)
        routed.route(repo)
        tree = git(repo, "write-tree")
        if git(repo, "diff", "--name-only", BASE, combine.BASE, "--", *REPAIR):
            raise ValueError("The two starting points need the same layout scripts")
        changes = git(repo, "diff", "--name-status", "--no-renames", BASE, tree, "--", *REPAIR)
        files = []
        for change in changes.splitlines():
            mode, name = change.split("\t")
            if mode not in ("A", "M") or (mode != "A" and Path(name).name.startswith("test_")):
                raise ValueError(f"Unexpected change to {name}")
            files.append(name)
        return tree, files


def check(repo, trial):
    spec = TRIALS[trial]
    original = OPTIONS[spec["feature"]]["staged_tree"]
    git(repo, "diff", "--cached", "--check", original)
    changes = git(repo, "diff", "--cached", "--name-status", "--no-renames", original)
    for line in changes.splitlines():
        mode, name = line.split("\t")
        if name not in REPAIR[:2] and not name.startswith("verif/layout/"):
            raise ValueError(f"Outside the repair step: {name}")
        if mode not in ("A", "M") or (mode != "A" and Path(name).name.startswith("test_")):
            raise ValueError(f"Unexpected change to {name}")
    if (git(repo, "write-tree") != spec["staged_tree"] or
            git(repo, "write-tree", "--prefix=src/") != spec["source"]):
        raise ValueError(f"Wrong contents for {trial}")
    return spec["source"]


def apply(repo, feature):
    prepare.check_changes(repo, feature)
    tree, files = scripts(repo)
    git(repo, "restore", "--source=" + tree, "--staged", "--", *files)


def stage(repo, trial):
    feature = TRIALS[trial]["feature"]
    prepare.stage(repo, feature)
    apply(repo, feature)
    return check(repo, trial)


def build(trial, dest):
    if dest.exists() or dest.resolve().is_relative_to(REPO):
        raise ValueError("Use a new directory outside the checkout")
    git(REPO, "worktree", "add", "--quiet", "--detach", dest.resolve(), BASE)
    source = stage(dest, trial)
    git(dest, "checkout-index", "--all", "--force")
    git(dest, "diff", "--exit-code")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=sorted(TRIALS))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print("Experimental src/ tree", build(args.trial, args.directory))
