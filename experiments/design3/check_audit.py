# SPDX-License-Identifier: Apache-2.0
"""Check the exact survey revision, counts, source line keys and classifications."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import subprocess

from stage import REPO, PREVIOUS
import json


def original(name, digest):
    commit = json.loads((PREVIOUS / "identity.json").read_bytes())["base"]
    raw = subprocess.check_output(["git", "show", f"{commit}:docs/{name}.md"], cwd=REPO)
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Recheck the audit against {name}.md")
    return raw.decode().splitlines()


def check():
    original("isa", "d94b2b66228093bb159ea9be47e865389201a36ec6d3c1f00639606474b48205")
    survey = original("program-limits", "b9bcee2bf1f9cd997abe0ecc8c5afc730b61562c9b4f30b87162619c263d9e41")
    names = {"Lifted here": "Earlier", "Could be lifted by a program": "Program",
             "Needs hardware": "Hardware"}
    expected = []
    for number, line in enumerate(survey, start=1):
        if line.startswith("|"):
            for key, kind in names.items():
                if f"| {key} |" in line:
                    expected.append((number, kind))
    review = (REPO / "docs/design3-compatibility.md").read_text().split("## Program survey\n", 1)[1]
    got = [(int(k), v) for k, v in re.findall(r"^\| (\d+) \| (\w+) \| [^|]{35,} \|$", review, re.M)]
    if got != expected:
        raise ValueError(f"Mismatched survey rows {set(expected) ^ set(got)}, check duplicates and order too")
    stats = Counter(v for _, v in got)
    if stats != {"Earlier": 25, "Program": 47, "Hardware": 29}:
        raise ValueError(stats)
    print(len(got), "survey rows verified", dict(stats))


if __name__ == "__main__":
    check()
