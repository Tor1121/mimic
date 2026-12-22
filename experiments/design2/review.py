"""Display the combined candidate against the exact revision used for replay."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import combine
import guided
from prepare import HERE, REPO, git
import routed


def difference(old, new):
    return subprocess.check_output([
        "git", "diff", "--binary", "--full-index", "--no-color", "--no-ext-diff",
        "--no-textconv", "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", old, new, "--"
    ], cwd=REPO)


def build(record):
    """Assemble from the feature patches and verify the exact patch a reader gets."""
    with TemporaryDirectory() as d, patch.dict(os.environ, GIT_INDEX_FILE=str(Path(d) / "index")):
        git(REPO, "read-tree", combine.BASE)
        combine.stage(REPO)
        guided.route(REPO)
        routed.route(REPO)
        reference = routed.SPEC["staged_tree"]
        if git(REPO, "write-tree") != reference or record["source"] != routed.SPEC["source"]:
            raise ValueError("Unexpected routing source")
        diff = difference(combine.BASE, reference)
        git(REPO, "read-tree", record["base"])
        subprocess.run(["git", "apply", "--cached", "--whitespace=error", "-"],
                       input=diff, check=True, cwd=REPO)
        if git(REPO, "write-tree") != record["tested_tree"]:
            raise ValueError("The patch does not reproduce the replayed tree")
        if git(REPO, "write-tree", "--prefix=src/") != record["source"]:
            raise ValueError("The chip differs from the three routed layouts")
        if diff != difference(record["base"], record["tested_tree"]):
            raise ValueError("The candidate differs between layout and replay")
        if "patch_sha256" in record and hashlib.sha256(diff).hexdigest() != record["patch_sha256"]:
            raise ValueError("Candidate patch checksum changed")
        return diff


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", action="store_true", help="write one checked patch to standard output")
    parser.add_argument("--current", action="store_true", help="use the base of the two-chip replay")
    args = parser.parse_args()
    name = "current-replay.json" if args.current else "reader3.json"
    record = json.loads((HERE / "combined" / name).read_bytes())
    diff = build(record)
    if args.patch:
        sys.stdout.buffer.write(diff)
    else:
        print("Replay base", record["base"])
        print("Tested tree", record["tested_tree"])
        print("Routed src/", record["source"])
        print(git(REPO, "diff", "--numstat", "--no-renames", record["base"], record["tested_tree"]))


if __name__ == "__main__":
    main()
