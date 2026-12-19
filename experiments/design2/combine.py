"""Stage two independent features together without changing the frozen checkout."""
import argparse
from difflib import SequenceMatcher
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from prepare import HERE, REPO, SOURCE, feature_patch, git

DIRECTORY = HERE / "combined"
SPEC = json.loads((DIRECTORY / "trial.json").read_text())
BASE = SPEC["base"]


def together(original, versions):
    """Both features may add lines at the same place. Reject overlapping replacements."""
    lines = original.splitlines(keepends=True)
    edits = {}
    for version in versions:
        updated = version.splitlines(keepends=True)
        for tag, i, j, a, b in SequenceMatcher(None, lines, updated, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            if (i, j) in edits:
                if edits[i, j] == updated[a:b]:
                    continue
                if i != j:
                    raise ValueError("Different replacements at the same line")
                edits[i, j].extend(updated[a:b])
            else:
                edits[i, j] = updated[a:b]
    start = 0
    merged = []
    for (i, j), edit in sorted(edits.items()):
        if i < start:
            raise ValueError("Overlapping edits")
        merged.extend(lines[start:i])
        merged.extend(edit)
        start = j
    return b"".join(merged + lines[start:])


def stage(repo):
    """Use a private index for each trial. Only change the caller's index."""
    if git(repo, "rev-parse", BASE + ":src") != SOURCE:
        raise ValueError("Wrong starting hardware")
    if git(repo, "write-tree") != git(repo, "rev-parse", BASE + "^{tree}"):
        raise ValueError("Need a clean index at the combined trial's base")
    changes = {}
    for case in SPEC["features"]:
        with TemporaryDirectory() as folder:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(folder) / "index"))

            def temporary(*args):
                return subprocess.check_output(["git", *args], cwd=repo, env=env)

            temporary("read-tree", BASE)
            temporary("apply", "--cached", "--whitespace=error", feature_patch(case))
            touched = temporary("diff", "--cached", "--no-renames", "--name-status", BASE)
            for line in touched.decode().splitlines():
                status, name = line.split("\t")
                if status not in ("A", "M"):
                    raise ValueError(f"Unexpected edit to {name}")
                if status == "A" and name in changes:
                    raise ValueError(f"Both features add {name}")
                changes.setdefault(name, []).append(temporary("show", ":" + name))

    for name, versions in changes.items():
        if len(versions) == 1:
            data = versions[0]
        else:
            before = subprocess.check_output(["git", "show", BASE + ":" + name], cwd=repo)
            data = together(before, versions)
        blob = subprocess.check_output(["git", "hash-object", "-w", "--stdin"],
                                       input=data, cwd=repo).decode().strip()
        git(repo, "update-index", "--add", "--cacheinfo", "100644", blob, name)
    for name in SPEC["repair"]:
        git(repo, "apply", "--cached", "--whitespace=error", HERE / "timing" / (name + ".patch"))
    git(repo, "apply", "--cached", "--whitespace=error", DIRECTORY / "reserve.patch")
    git(repo, "apply", "--cached", "--whitespace=error", DIRECTORY / "simultaneous.patch")
    if git(repo, "write-tree") != SPEC["before_locations"]["staged_tree"]:
        raise ValueError("Unexpected layout before preserving the fault sites")
    git(repo, "apply", "--cached", "--whitespace=error", DIRECTORY / "locations.patch")
    return check(repo)


def check(repo):
    git(repo, "diff", "--cached", "--check", BASE)
    changed = git(repo, "diff", "--cached", "--no-renames", "--name-status", BASE)
    for line in changed.splitlines():
        status, name = line.split("\t")
        if status == "A":
            continue
        if (status != "M" or Path(name).name.startswith("test_") or
                not name.startswith(("sw/mimic/", "src/", "verif/layout/"))):
            raise ValueError(f"Unexpected change to {name}")
    if git(repo, "write-tree") != SPEC["staged_tree"]:
        raise ValueError("Unexpected combined model or layout")
    if git(repo, "write-tree", "--prefix=src/") != SPEC["source"]:
        raise ValueError("Unexpected combined hardware")
    return SPEC["source"]


def prepare(dest):
    dest = dest.resolve()
    if dest.exists() or dest.is_relative_to(REPO):
        raise ValueError("Use a new directory outside this checkout")
    git(REPO, "worktree", "add", "--quiet", "--detach", dest, BASE)
    source = stage(dest)
    # This is the new worktree just created above. Materialize only its changes.
    for name in git(dest, "diff", "--cached", "--name-only", BASE).splitlines():
        git(dest, "checkout-index", "--force", "--", name)
    git(dest, "diff", "--exit-code")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print("Experimental src/ tree", prepare(args.directory))
