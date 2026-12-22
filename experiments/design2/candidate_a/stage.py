"""Make a detached worktree with the exact tested candidate in its index."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def spec():
    return json.loads((HERE / "identity.json").read_bytes())


def git(*args, cwd=ROOT, data=None):
    return subprocess.check_output(["git", *args], cwd=cwd, input=data)


def check(output, want):
    if output.decode().strip() != want:
        raise ValueError(f"Expected {want}, got {output!r}")


def patch():
    changes = subprocess.check_output(
        [sys.executable, "-B", HERE.parent / "review.py", "--current", "--patch"], cwd=ROOT)
    if sha256(changes).hexdigest() != spec()["patch_sha256"]:
        raise ValueError("Wrong patch")
    return changes


def validate(folder, control):
    s = spec()
    check(git("rev-parse", "HEAD", cwd=folder), s["base"])
    check(git("write-tree", cwd=folder), s["control" if control else "tree"])
    check(git("write-tree", "--prefix=src/", cwd=folder), s["control_src" if control else "src"])
    check(git("diff", "--name-only", cwd=folder), "")
    check(git("diff", "--name-only", "--cached", "--diff-filter=MD", "--",
              "sw/tests", "test", "verif/formal", "verif/lockstep", cwd=folder), "")


def create(folder, control=False):
    if folder.exists():
        raise ValueError("Choose a new directory")
    s = spec()
    check(git("rev-parse", s["base"] + "^{tree}"), s["control"])
    edits = b"" if control else patch()
    git("worktree", "add", "--detach", str(folder.resolve()), s["base"])
    if edits:
        git("apply", "--index", "--whitespace=error", "-", cwd=folder, data=edits)
    validate(folder, control)
    print("Staged tree", s["control" if control else "tree"])
    print("Staged src/", s["control_src" if control else "src"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--control", action="store_true", help="stage the unmodified reference instead")
    a = parser.parse_args()
    create(a.folder, a.control)
