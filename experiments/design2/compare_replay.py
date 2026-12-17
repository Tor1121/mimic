"""Check that a trial replay contains every original test with the same counts."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from prepare import TRIALS


def load(path):
    rows = Counter()
    for line in path.read_text().splitlines():
        test, chips, clocks, result = line.split("\t")
        if result != "identical":
            raise ValueError(f"{path} reports a difference in {test}")
        rows[test, int(chips), int(clocks)] += 1
    if not rows:
        raise ValueError(f"Empty replay log {path}")
    return rows


def summary(rows):
    text = "".join(f"{name}\t{chips}\t{clocks}\n" for name, chips, clocks in sorted(rows.elements()))
    return {
        "cases": sum(rows.values()),
        "chips": sum(chips * count for (_, chips, _), count in rows.items()),
        "clocks": sum(clocks * count for (_, _, clocks), count in rows.items()),
        "tests_sha256": hashlib.sha256(text.encode()).hexdigest(),
    }


def compare(before, after, added=None):
    missing = before - after
    if missing:
        raise ValueError(f"Missing or changed test {next(iter(missing))}")
    extra = after - before
    for test, _, _ in extra:
        if not added or not test.startswith(f"tests/test_{added}.py::"):
            raise ValueError(f"Unexpected test {test}")
    if added and not extra:
        raise ValueError(f"No tests for {added}")
    return summary(extra)


def check(case, control, trial):
    # Run the software suite with REPLAY_LOG=<checkout>/replay.tsv.
    before, after = (load(root / "replay.tsv") for root in (control, trial))
    added = compare(before, after, TRIALS[case]["test"] if case else None)
    held = []
    for name in ("heldout.tsv", "heldout3.tsv"):
        old, new = (load(root / "verif/replay" / name) for root in (control, trial))
        compare(old, new)
        held.append(summary(old))
    return dict(original=summary(before), added=added, heldout=held)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("control", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--feature", choices=sorted(TRIALS),
                        help="Omit for a second run of the frozen tests on a new simulator")
    args = parser.parse_args()
    print(json.dumps(check(args.feature, args.control, args.trial), indent=2))
