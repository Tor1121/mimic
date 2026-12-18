"""Stage one independent hardware experiment in a fresh detached worktree."""
import argparse
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TRIALS = json.loads((HERE / "trials.json").read_text())
BASE = "e8f5b9d33c895dd88e15ae262dbe0a7f3bfc4f9c"
SOURCE = "63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def check_changes(repo, case):
    """A variant may add tests. No existing test or program may change."""
    allowed = ("src/", "sw/mimic/", "info.yaml")
    if case == "queue":
        allowed += ("verif/layout/electrical.py",)
    changes = git(repo, "diff", "--cached", "--no-renames", "--name-status", BASE)
    module = TRIALS[case]["test"]
    pins = TRIALS[case]["pins"]
    for expected in (f"sw/tests/test_{module}.py", f"verif/lockstep/{module}.py", f"test/{pins}.py"):
        if f"A\t{expected}" not in changes.splitlines():
            raise ValueError(f"Missing new test {expected}")
    for line in changes.splitlines():
        status, path = line.split("\t")
        if status == "A":
            continue
        if status != "M" or not path.startswith(allowed) or Path(path).name.startswith("test_"):
            raise ValueError(f"Unexpected change to {path}")
    git(repo, "diff", "--cached", "--check", BASE)
    tree = git(repo, "write-tree", "--prefix=src/")
    if tree != TRIALS[case]["source"]:
        raise ValueError(f"Unexpected source for {case} ({tree})")
    if git(repo, "write-tree") != TRIALS[case]["staged_tree"]:
        raise ValueError(f"Unexpected model, program or test tree for {case}")
    return tree


def apply_timing(repo, case, choice, *, cached=True):
    """Use the same chip and change only its physical repair step."""
    check_changes(repo, case)
    info = TRIALS[case]
    target = info["timing"][choice]
    patch = HERE / "timing" / (choice + ".patch")
    git(repo, "apply", "--cached" if cached else "--index", "--whitespace=error", patch)
    base = info["staged_tree"]
    git(repo, "diff", "--cached", "--check", base)
    changes = git(repo, "diff", "--cached", "--no-renames", "--name-status", base)
    for line in changes.splitlines():
        status, path = line.split("\t")
        if status == "A" and path.startswith("verif/layout/test_"):
            continue
        if status != "M" or path not in {
            "src/mimic_repair.tcl", "verif/layout/minimum.py", "verif/layout/repair.py",
            "verif/layout/electrical.py", "verif/layout/strength.py", "verif/layout/follow.tcl",
        }:
            raise ValueError(f"Unexpected change in timing patch to {path}")
    tree = git(repo, "write-tree", "--prefix=src/")
    if tree != target["source"] or git(repo, "write-tree") != target["staged_tree"]:
        raise ValueError(f"Unexpected timing patch for {case}")
    return tree


def prepare(case, dest, timing=None):
    if timing and timing not in TRIALS[case].get("timing", {}):
        raise ValueError(f"No {timing} repair for {case}")
    dest = dest.resolve()
    if dest.exists() or dest.is_relative_to(REPO):
        raise ValueError("Use a new directory outside the checkout")
    if git(REPO, "rev-parse", BASE + ":src") != SOURCE:
        raise ValueError("Start on the frozen design")
    patch = HERE / (case + ".patch")
    if not patch.is_file() or patch.parent != HERE:
        raise ValueError("Unknown experiment")
    git(REPO, "worktree", "add", "--quiet", "--detach", dest, BASE)
    git(dest, "apply", "--whitespace=error", "--index", patch)
    if timing:
        return apply_timing(dest, case, timing, cached=False)
    return check_changes(dest, case)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature", choices=sorted(TRIALS))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--timing", help="Also stage one physical repair from timing/")
    args = parser.parse_args()
    tree = prepare(args.feature, args.directory, args.timing)
    print(f"{args.feature} staged in {args.directory.resolve()}")
    print(f"Experimental src/ tree {tree}")
