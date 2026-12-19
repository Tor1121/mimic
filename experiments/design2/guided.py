"""Use the SRAM guide repair on the combined chip. Keep its existing timing margins."""
import argparse
import json
from pathlib import Path
import subprocess

import combine
from prepare import HERE, git

SPEC = json.loads((HERE / "combined/guides.json").read_text())
CHANGES = {"M\tsrc/librelane_plugin_mimic_repair.py",
           "A\tverif/layout/obstacle.py", "A\tverif/layout/test_obstacle.py"}


def check(repo):
    """All RTL, software, programs and earlier tests must stay byte identical."""
    if SPEC["prior"] != combine.SPEC["staged_tree"]:
        raise ValueError("Wrong combined trial")
    git(repo, "diff", "--cached", "--check", SPEC["prior"])
    changed = git(repo, "diff", "--cached", "--name-status", "--no-renames", SPEC["prior"])
    if set(changed.splitlines()) != CHANGES:
        raise ValueError("Unexpected change outside routing")
    if git(repo, "write-tree") != SPEC["staged_tree"]:
        raise ValueError("Wrong guide repair")
    if git(repo, "write-tree", "--prefix=src/") != SPEC["source"]:
        raise ValueError("Wrong design")
    return SPEC["source"]


def route(repo):
    combine.check(repo)
    # The context of one hunk still shows the original timing call.
    # The combined chip already runs the extra hold check on every route.
    patch = (HERE / "timing/edge.patch").read_bytes()
    old = b"hold=True, follow=True)"
    if patch.count(old) != 1:
        raise ValueError("Missing or ambiguous timing call")
    patch = patch.replace(old, b"hold=True, follow=True, reserve=True)")
    subprocess.run(["git", "apply", "--cached", "--whitespace=error", "-"],
                   input=patch, cwd=repo, check=True)
    return check(repo)


def prepare(repo):
    combine.prepare(repo)
    source = route(repo)
    for line in sorted(CHANGES):
        git(repo, "checkout-index", "--force", "--", line.split("\t")[1])
    git(repo, "diff", "--exit-code")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print("Experimental src/ tree", prepare(parser.parse_args().directory))
