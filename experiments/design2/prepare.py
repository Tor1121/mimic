"""Stage one independent hardware experiment in a fresh detached worktree."""
import argparse
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
TRIALS = json.loads((HERE / "trials.json").read_text())
EXTENSION = HERE / "extension"
CASES = {**TRIALS, **json.loads((EXTENSION / "trials.json").read_text())}
REVISION = HERE / "revision"
REVISIONS = json.loads((REVISION / "trials.json").read_text())
OPTIONS = {**CASES, **REVISIONS}
BASE = "e8f5b9d33c895dd88e15ae262dbe0a7f3bfc4f9c"
SOURCE = "63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def feature_patch(case):
    if case not in CASES:
        raise ValueError("Unknown experiment")
    return (HERE if case in TRIALS else EXTENSION) / (case + ".patch")


def check_changes(repo, case):
    """A variant may add tests. No existing test or program may change."""
    if case in REVISIONS:
        trial = REVISIONS[case]
        parent = CASES[trial["feature"]]
        base = parent["timing"][trial["repair"]]["staged_tree"]
        paths = git(repo, "diff", "--cached", "--no-renames", "--name-status", base)
        expected = {f"A\tsw/tests/test_{name}.py" for name in trial["regressions"]}
        if set(paths.splitlines()) != expected | {"M\tsrc/mimic_crc.v"}:
            raise ValueError(f"Unexpected RTL or test change in {case}")
        git(repo, "diff", "--cached", "--check", BASE)
        if git(repo, "write-tree") != trial["staged_tree"]:
            raise ValueError(f"Unexpected revision for {case}")
        tree = git(repo, "write-tree", "--prefix=src/")
        if tree != trial["source"]:
            raise ValueError(f"Unexpected source for {case}")
        return tree
    allowed = ("src/", "sw/mimic/", "info.yaml")
    if case == "queue":
        allowed += ("verif/layout/electrical.py",)
    changes = git(repo, "diff", "--cached", "--no-renames", "--name-status", BASE)
    module = CASES[case]["test"]
    pins = CASES[case]["pins"]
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
    if tree != CASES[case]["source"]:
        raise ValueError(f"Unexpected source for {case} ({tree})")
    if git(repo, "write-tree") != CASES[case]["staged_tree"]:
        raise ValueError(f"Unexpected model, program or test tree for {case}")
    return tree


def apply_timing(repo, case, choice, *, cached=True):
    """Use the same chip and change only its physical repair step."""
    check_changes(repo, case)
    info = CASES[case]
    # A follow-up fix can share a patch with trials that need it on its own.
    chain = []
    while choice:
        if choice in chain:
            raise ValueError("Cycle in timing options")
        chain.append(choice)
        choice = info["timing"][choice].get("after")
    for name in reversed(chain):
        target = info["timing"][name]
        patch = HERE / "timing" / (name + ".patch")
        git(repo, "apply", "--cached" if cached else "--index", "--whitespace=error", patch)
        if git(repo, "write-tree") != target["staged_tree"]:
            raise ValueError(f"Unexpected {name} repair for {case}")
    base = info["staged_tree"]
    git(repo, "diff", "--cached", "--check", base)
    changes = git(repo, "diff", "--cached", "--no-renames", "--name-status", base)
    for line in changes.splitlines():
        status, path = line.split("\t")
        if "edge" in chain and (status, path) in {
            ("M", "src/librelane_plugin_mimic_repair.py"), ("A", "verif/layout/obstacle.py"),
        }:
            continue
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


def stage(repo, case, timing=None, *, cached=True):
    """Apply the original trial first, then any repair and RTL revision."""
    mode = "--cached" if cached else "--index"
    revision = REVISIONS.get(case)
    original = revision["feature"] if revision else case
    if revision:
        if timing:
            raise ValueError("A revision specifies its own repair")
        timing = revision["repair"]
    git(repo, "apply", mode, "--whitespace=error", feature_patch(original))
    if timing:
        tree = apply_timing(repo, original, timing, cached=cached)
    else:
        tree = check_changes(repo, original)
    if revision:
        git(repo, "apply", mode, "--whitespace=error", REVISION / (case + ".patch"))
        tree = check_changes(repo, case)
    return tree


def prepare(case, dest, timing=None):
    if timing and timing not in OPTIONS[case].get("timing", {}):
        raise ValueError(f"No {timing} repair for {case}")
    dest = dest.resolve()
    if dest.exists() or dest.is_relative_to(REPO):
        raise ValueError("Use a new directory outside the checkout")
    if git(REPO, "rev-parse", BASE + ":src") != SOURCE:
        raise ValueError("Start on the frozen design")
    patch = feature_patch(OPTIONS[case].get("feature", case))
    if not patch.is_file():
        raise ValueError("Unknown experiment")
    git(REPO, "worktree", "add", "--quiet", "--detach", dest, BASE)
    return stage(dest, case, timing, cached=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature", choices=sorted(OPTIONS))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--timing", help="Also stage one physical repair from timing/")
    args = parser.parse_args()
    tree = prepare(args.feature, args.directory, args.timing)
    print(f"{args.feature} staged in {args.directory.resolve()}")
    print(f"Experimental src/ tree {tree}")
