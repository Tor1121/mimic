# SPDX-License-Identifier: Apache-2.0
"""Compare two actual RTL runs, including the failures in the original fixtures."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from later import HELD, IR, PINS, REV, ROOT, WIRE, check_input, compare, digest, need


def review(work, directory, group, chip):
    check_input(work / chip, chip)
    data = json.loads((directory / (group + ".json")).read_bytes())
    sim = digest(work / chip / "verif/replay/obj_dir/Vreplay_top")
    need(data["source"] == REV and data["stimulus"] == PINS["e1"] and
         data["circuit"] == PINS[chip] and data["simulator_sha256"] == sim, "Wrong inputs")
    labels = WIRE if group == "wire" else (*IR[:-1], "humax_4phase-continuous", IR[-1])
    need(tuple(data["results"]) == labels, "Partial or unexpected run")
    source = directory / "source"
    evidence = {}
    for label in labels:
        name = label.removesuffix("-continuous")
        folder = directory / label
        path = HELD / ("runs4b" if group == "wire" else "runs4") / name / f"test_{name}.py"
        pinned = subprocess.check_output(["git", "show", f"{REV}:{path}"], cwd=ROOT)
        need(pinned == (source / path).read_bytes(), "Different test " + name)
        record = compare(folder, source, name, name != label)
        need(record == data["results"][label], "Different recording " + label)
        errors = [line for line in (folder / "test.log").read_bytes().splitlines() if line.startswith(b"E ")]
        need(sum(line.startswith(b"E   AssertionError:") for line in errors) == len(record["failed"]),
             "Different failure type " + label)
        evidence[label] = dict(**record, test_sha256=sha256(pinned).hexdigest(),
                               errors_sha256=sha256(b"\n".join(errors)).hexdigest())
    return sim, evidence


def pair(work, group, e1, e2):
    first, a = review(work, e1, group, "e1")
    second, b = review(work, e2, group, "base")
    need(first != second and a == b, "Need two distinct simulators with identical outcomes")
    return dict(source=REV, stimulus=PINS["e1"], circuits=PINS, simulator_sha256=dict(e1=first, base=second),
                results=a)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("group", choices=("wire", "infrared"))
    p.add_argument("e1", type=Path)
    p.add_argument("e2", type=Path)
    args = p.parse_args()
    print(json.dumps(pair(args.work, args.group, args.e1, args.e2), indent=2))
