# SPDX-License-Identifier: Apache-2.0
"""Relate every extraction marker to one route, SRAM map and original checker."""
from hashlib import sha256
from pathlib import Path
import re
import runpy
import subprocess
import sys

from dev4 import GDS_HASH as GDS, RAM, digest, identify, load, require


METRIC = "magic__illegal_overlap__count"
MAP = RAM + ".supply.json"
CHECKER = "6263d2e7339184acb7c69e887998dc829fde099df40fefed62f636009056e26f"
MAP_HASH = "8d644d1cfb7d741ed275dfdbe2d829e9b8fda87b09f1daef857ea626c1bb37b9"
ORIGINAL = Path(__file__).resolve().parents[3] / "verif/layout"
SUMMARY = (r"(\d+) overlap entries, on (\d+) stretches of supply stripe over a macro's "
           r"blockage where its layout is empty\n")


def read_log(raw, expected):
    """Reject a partial entry count, a truncated log or a summary followed by FAIL."""
    m = re.fullmatch(SUMMARY, raw.decode("utf-8"))
    require(m is not None, "Incomplete or failed overlap check")
    count, stretches = map(int, m.groups())
    require(type(expected) is int and count == expected, "Overlap entry count differs from Magic")
    require(stretches <= min(count, 22) and bool(count) == bool(stretches),
            "Inconsistent number of crossed stripes")
    return dict(entries=count, stretches=stretches, log_sha256=sha256(raw).hexdigest())


def check_contacts(script, mapping, design, raw, expected):
    """Recheck closed rectangles on an integer grid. Exact contact is a failure."""
    geometry = runpy.run_path(str(script))
    macros, unknown = geometry["placed_macros"](design.read_text(), [mapping])
    require(len(macros) == 1 and not unknown, "Expected one mapped SRAM")
    _, _, origin, orient = macros[0]
    # DEF uses 1 nm database units and Magic uses 5 nm. Converting the placed
    # shapes back to integers avoids treating an exact edge contact as a gap.
    metal = []
    for shape in mapping["shapes"]:
        placed = geometry["_place"](shape, mapping["size"], origin, orient)
        nm = tuple(round(1000 * v) for v in placed)
        require(all(abs(1000 * x - y) < 1e-6 for x, y in zip(placed, nm)), "Off-grid SRAM metal")
        metal.append(nm)
    boxes = re.findall(r"(?m)^[ \t]*box (-?\d+) (-?\d+) (-?\d+) (-?\d+)\s*$", raw)
    require(len(boxes) == expected, "Unread Magic box")
    for coordinates in boxes:
        x0, y0, x1, y1 = (5 * int(v) for v in coordinates)
        require(x0 < x1 and y0 < y1, "Empty or reversed Magic box")
        for left, bottom, right, top in metal:
            require(x1 < left or x0 > right or y1 < bottom or y0 > top,
                    f"Overlap touches real metal at box {coordinates}")


def inspect(layout, design, feedback, expected):
    """Always invoke the repository's checker, including on an empty file."""
    script = layout / "macro_supply.py"
    spec = layout / MAP
    require(digest(script) == CHECKER and digest(spec) == MAP_HASH, "Changed SRAM geometry or checker")
    mapping = load(spec)
    require(mapping["lef_sha256"] == identify()["lef_sha256"] and mapping["gds_sha256"] == GDS,
            "Different SRAM LEF or GDS")
    result = subprocess.run([sys.executable, "-B", script, "overlaps", design, feedback, spec],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    require(result.returncode == 0, "macro_supply.py overlaps failed\n" +
            result.stdout.decode(errors="replace"))
    receipt = read_log(result.stdout, expected)
    raw = feedback.read_text()
    # A damaged command must not turn into the valid empty case. Magic writes
    # one box and one feedback command per entry. The original checker is
    # authoritative about the kind, placement, stripe and real metal.
    require(len(re.findall(r"(?m)^[ \t]*box\b", raw)) ==
            len(re.findall(r"(?m)^[ \t]*feedback\b", raw)) ==
            raw.count("Illegal overlap") == expected and (expected or not raw.strip()),
            "Incomplete extraction feedback")
    check_contacts(script, mapping, design, raw, expected)
    receipt.update(def_sha256=digest(design), feedback_sha256=digest(feedback),
                   checker_sha256=CHECKER, map_sha256=MAP_HASH)
    return receipt


def bind(review, expected, design_hash, feedback_hash):
    """Check the detached record without losing the original metric."""
    require(type(expected) is int and expected >= 0 and
            type(review.get("entries")) is int and review["entries"] == expected,
            "Wrong reviewed overlap count")
    n = review.get("stretches")
    require(type(n) is int and 0 <= n <= min(expected, 22) and bool(n) == bool(expected),
            "Wrong reviewed stripe count")
    require(review.get("checker_sha256") == CHECKER and review.get("map_sha256") == MAP_HASH and
            review.get("def_sha256") == design_hash and review.get("feedback_sha256") == feedback_hash,
            "Unrelated overlap evidence")
    require(all(re.fullmatch("[0-9a-f]{64}", h or "") for h in
                (design_hash, feedback_hash, review.get("log_sha256"))), "Missing overlap digest")
