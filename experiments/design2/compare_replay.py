"""Check that a trial replay contains every original test with the same counts."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from prepare import REPO, TRIALS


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


def check_rounds(control):
    """Check the control as well. Two runs could both omit the same test."""
    published = REPO / "verif/replay"
    for key, record in (("heldout.tsv", "heldout-2026-12-13.tsv"),
                        ("heldout3.tsv", "heldout3-2026-12-14.tsv")):
        original = load(published / record)
        if key == "heldout.tsv":
            # The first experiment also ran five slow cases left out of
            # the December 13 log. These are its clock counts for those cases.
            prefix = "verif/heldout/runs/ir_irmp/test_ir_irmp.py::test_at_40_mhz"
            for case, clocks in (("NEC-False", 3576068), ("SIRCS-False", 1624057),
                                 ("RC5-False", 1769147), ("NEC-True", 3584292),
                                 ("SAMSUNG48-True", 4271076)):
                original[f"{prefix}[{case}]", 1, clocks] += 1
        compare(original, load(control / key))


def check(case, control, trial):
    # Run the software suite with REPLAY_LOG=<checkout>/replay.tsv.
    before, after = (load(root / "replay.tsv") for root in (control, trial))
    added = compare(before, after, TRIALS[case]["test"] if case else None)
    held = []
    check_rounds(control / "verif/replay")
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
