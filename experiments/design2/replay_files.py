"""Check both complete software recordings and give the cost of each test file."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

from compare_replay import load, summary, compare


def records(original, candidate, new):
    compare(original, candidate, new)
    lines = ["scope\tfile\tcases\twith_clocks\tchips\tclocks\ttests_sha256"]
    for label, rows in (("both", original), ("new", candidate - original)):
        groups = defaultdict(Counter)
        for key, count in rows.items():
            suite, sep, _ = key[0].partition("::")
            if not sep or Path(suite).parent != Path("tests"):
                raise ValueError("Unexpected suite path")
            groups[Path(suite).name][key] += count
        for name, cases in sorted(groups.items()):
            measured = sum(count for (_, _, clocks), count in cases.items() if clocks)
            s = summary(cases)
            lines.append(f"{label}\t{name}\t{s['cases']}\t{measured}\t{s['chips']}\t{s['clocks']}"
                         f"\t{s['tests_sha256']}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent / "combined"
    receipt = json.loads((root / "current-replay.json").read_bytes())
    old, trial = load(args.original), load(args.candidate)
    text = records(old, trial, receipt["feature_cases"]["modules"])
    for cases, name in ((old, "control"), (trial, "combined"), (trial - old, "feature_cases")):
        if summary(cases) != receipt[name]["replay"]:
            raise SystemExit("Missing or changed cases in " + name)
    print(text, end="")
