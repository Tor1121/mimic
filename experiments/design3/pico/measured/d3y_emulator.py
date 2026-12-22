# SPDX-License-Identifier: Apache-2.0
"""The D3Y stopped-machine subset on the original emulator, separate from board data."""
import argparse
from collections import Counter
import json
from pathlib import Path

import combined as C
import evidence as E
import followup as F

RECEIPT = E.HERE / "d3y-emulator.json"


def collect():
    def capture(bus):
        pairs = []
        for group in (F.movements, F.widths):
            group(bus, lambda key, value: pairs.append((key, value)))
        assert len(pairs) == len(dict(pairs)) == 68
        return dict(pairs)
    return E.pins.run_stopped(capture)


def differences(data):
    rows = C.observations()[24:]
    if len(rows) != 68 or list(data) != [row.key for row in rows]:
        raise ValueError("incomplete or reordered stopped-machine set")
    diff = Counter()
    for row in rows:
        section = row.key[:6] if row.key.startswith("side-") else "mov"
        if type(data[row.key]) is not int or not 0 <= data[row.key] <= 65535:
            raise ValueError(f"bad latch value for {row.key}")
        if row.observed != data[row.key]:
            diff[section] += 1
    return diff


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="invoke the locked package again")
    parser.add_argument("--save", type=Path, help="capture a new emulator receipt under this name")
    args = parser.parse_args()
    if args.save and not args.run:
        parser.error("--save requires --run")
    values = collect() if args.run else json.loads(RECEIPT.read_bytes())
    diff = differences(values)
    raw = json.dumps(values, indent=2) + "\n"
    if args.save:
        with args.save.open("x") as f:
            f.write(raw)
    elif raw != RECEIPT.read_text():
        raise SystemExit("emulator results changed")
    print("D3Y emulator differs on", sum(diff.values()), "of 68 stopped readings", dict(diff))
