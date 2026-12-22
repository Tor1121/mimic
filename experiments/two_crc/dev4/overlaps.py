# SPDX-License-Identifier: Apache-2.0
"""Check the extraction feedback belonging to this route and bind it to its DEF."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

FIELD = "magic__illegal_overlap__count"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def inspect(chip, run, *, archived=False):
    (step,) = run.glob("[0-9]*-magic-spiceextraction")
    (sta,) = run.glob("[0-9]*-openroad-stapostpnr")
    (layout,) = (run/"final/def").glob("*.def")
    (supply,) = (chip/"verif/layout").glob("*.supply.json")
    feedback = step/"feedback.txt"
    before = read(step/"state_in.json")
    after = read(step/"state_out.json")
    source = Path(before["def"])
    if not (before["def"] == after["def"] == read(sta/"state_out.json")["def"]
            and source.name == layout.name):
        raise ValueError("Extraction did not use the timed DEF")
    if not archived and (digest(source) != digest(layout) or not source.is_relative_to(run)):
        raise ValueError("Final DEF differs from the extraction input")
    # Do not accept an empty/truncated report or a substitute file. Magic's
    # own count survives even when the stock check is warning-only.
    if feedback.is_symlink() or not feedback.resolve().is_relative_to(step.resolve()):
        raise ValueError("Expected local extraction feedback")
    count = after["metrics"][FIELD]
    result = subprocess.run([sys.executable, "-B", chip/"verif/layout/macro_supply.py", "overlaps",
                             layout, feedback, supply], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stdout + result.stderr)
    match = re.fullmatch(r"(\d+) overlap entries, on (\d+) stretches of supply stripe over a macro's "
                         r"blockage where its layout is empty\n", result.stdout)
    if (not match or type(count) is not int or count != int(match[1])
            or count != read(run/"final/metrics.json")[FIELD]
            or len(feedback.read_text().splitlines()) != 2*count):
        raise ValueError("Feedback does not account for every extraction entry")
    return dict(entries=count, stretches=int(match[2]), def_sha256=digest(layout),
                feedback_sha256=digest(feedback), map_sha256=digest(supply),
                extraction_sha256=digest(step/"state_out.json"))


if __name__ == "__main__":
    work = Path(sys.argv[1]).resolve()
    chip = work/"chip"
    result = inspect(chip, chip/"runs/wokwi", archived=True)
    if result != read(work/"evidence/verified.json")["overlaps"]:
        raise ValueError("Feedback changed since the route was checked")
    print(json.dumps(result, indent=2))
