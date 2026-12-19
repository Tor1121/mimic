"""Apply only the specified routing fixes to the same combined circuit."""
import argparse
import json
from pathlib import Path

import guided
from prepare import HERE, git

STEPS = {
    "memory-pin": {"M\tsrc/mimic_repair.tcl", "M\tverif/layout/electrical.py",
                   "A\tverif/layout/test_memory_bus.py"},
    "near-pins": {"M\tverif/layout/obstacle.py", "A\tverif/layout/test_near_pins.py"},
}
RECORDS = {key: json.loads((HERE / f"combined/{key}.json").read_text()) for key in STEPS}
LAST = next(reversed(STEPS))
SPEC = RECORDS[LAST]


def check(repo, stop=LAST):
    """Check the whole staged tree, including routing code outside src/."""
    expected, prior = set(), guided.SPEC
    for name, paths in STEPS.items():
        record = RECORDS[name]
        if record["prior"] != prior["staged_tree"]:
            raise ValueError("Wrong order of routing steps")
        expected.update(paths)
        if name == stop:
            break
        prior = record
    else:
        raise ValueError("Unknown routing step")
    start = guided.SPEC["staged_tree"]
    git(repo, "diff", "--cached", "--check", start)
    files = git(repo, "diff", "--cached", "--name-status", "--no-renames", start)
    if set(files.splitlines()) != expected:
        raise ValueError("Unexpected change outside routing")
    if git(repo, "write-tree") != record["staged_tree"]:
        raise ValueError("Wrong layout files")
    if git(repo, "write-tree", "--prefix=src/") != record["source"]:
        raise ValueError("Wrong source")
    return record["source"]


def route(repo, stop=LAST):
    guided.check(repo)
    if stop not in STEPS:
        raise ValueError("Unknown routing step")
    for name in STEPS:
        git(repo, "apply", "--cached", "--whitespace=error", HERE / f"combined/{name}.patch")
        source = check(repo, name)
        if name == stop:
            return source


def prepare(repo, stop=LAST):
    guided.prepare(repo)
    source = route(repo, stop)
    git(repo, "checkout-index", "--force", "--all")
    git(repo, "diff", "--exit-code")
    return source


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--through", choices=STEPS, default=LAST)
    args = parser.parse_args()
    print("Experimental src/ tree", prepare(args.directory, args.through))
