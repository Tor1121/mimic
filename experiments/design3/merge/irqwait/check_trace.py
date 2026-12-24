# SPDX-License-Identifier: Apache-2.0
"""Exercise a redundant write, an omitted final clock and stale hardware samples."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path

from display import verify
from scope import decode


def rejected(func, *args):
    try:
        func(*args)
    except (ValueError, AssertionError):
        return
    raise ValueError("Damage went undetected")


def check_record(records):
    verify(records)
    case = "levels-irqwait-auto"
    # None of these two changes alone need alter the final level.
    for chip, replacement in (("enabled", 1), ("main", None)):
        bad = deepcopy(records)
        bad["cases"][case][chip]["sm1"][2] = replacement
        rejected(verify, bad)
    for field in ("pc0", "pc1", "irq", "level", "enable", "sm0"):
        bad = deepcopy(records)
        bad["cases"][case]["c2"][field][5] = 7
        rejected(verify, bad)
    for field, replacement in (("sample", 24), ("pico", "35000001"), ("words", [])):
        bad = deepcopy(records)
        bad["cases"][case][field] = replacement
        rejected(verify, bad)
    bad = deepcopy(records)
    for series in bad["cases"][case]["e1"].values():
        series.pop()
    rejected(verify, bad)
    rejected(decode, "4 0 0 0 1 4 10 0 0", "levels")
    rejected(decode, "0 0 1 0 1 4 10 0 0", "levels")
    rejected(decode, "1 x 0 0 1 4 10 0 0", "levels")
    print("All six records accepted and 15 damaged controls rejected")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("traces", type=Path)
    check_record(json.loads(p.parse_args().traces.read_bytes()))
