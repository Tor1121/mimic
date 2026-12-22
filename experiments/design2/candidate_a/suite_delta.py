"""Require the original programs and the new witness cases on both circuits."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

if __package__:
    from . import stage
else:
    import stage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from compare_replay import compare, load, summary


def witness(rows, prior, names):
    extra = Counter({k: v for k, v in rows.items() if k[0] in names})
    if Counter(k[0] for k in extra.elements()) != Counter(names):
        raise ValueError("Missing or repeated witness test")
    if summary(rows - extra) != prior:
        raise ValueError("Some other tests changed or are missing")
    return extra


def collect(before, after):
    base = stage.spec()["base"]
    text = stage.git("show", base + ":sw/tests/test_witness.py").decode()
    names = {"tests/test_witness.py::" + name
             for name in re.findall(r"^def (test_december_21_\w+)\(", text, re.M)}
    if len(names) != 6:
        raise ValueError("Unexpected set of board tests")
    prior = json.loads((HERE.parent / "combined/current-replay.json").read_bytes())
    a, b = load(before), load(after)
    new = witness(a, prior["control"]["replay"], names)
    if new != witness(b, prior["combined"]["replay"], names):
        raise ValueError("The new test recordings differ")
    options = compare(a, b, prior["feature_cases"]["modules"])
    if options != prior["feature_cases"]["replay"]:
        raise ValueError("The option tests changed")
    return dict(control=summary(a), candidate=summary(b), added=summary(new), new_options=options)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("control", type=Path)
    p.add_argument("candidate", type=Path)
    paths = p.parse_args()
    result = collect(paths.control, paths.candidate)
    expected = json.loads((HERE / "software.json").read_bytes())
    for key in ("control", "candidate"):
        if expected[key]["replay"] != result[key] or expected[key]["added"] != result["added"]:
            raise ValueError(f"Different recording on {key}")
    if result["new_options"] != expected["new_options"]:
        raise ValueError("Different options")
    print(json.dumps(result, sort_keys=True, indent=2))
