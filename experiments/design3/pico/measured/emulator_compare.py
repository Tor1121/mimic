# SPDX-License-Identifier: Apache-2.0
"""Compare the 229 stopped-machine observations against the pinned emulator."""
import argparse
from collections import Counter
import json

import evidence as E
from matrix import encode
import on_pico as P

RECEIPT = E.HERE / "emulator.json"
EXPECTED = {"D3": 41, "D3S": 9, "D3E": 141, "D3X": 18, "D3P": 20}


def collect():
    def forced(bus, record):
        # Same four additional disabled-child observations as check_force.py.
        E.force.cases(bus, record, passive=True)
        for name, parent in (("mov", 0xa087), ("out", 0x60f0)):
            P.fresh(bus)
            P.program(bus, (0,))
            bus.write(P.TX0, P.SET | 9)
            bus.write(P.CMD0, P.PULL)
            bus.write(P.CMD0, parent)
            state = (bus.read(P.EXEC0) & 0x80000000) | (bus.read(P.PC0) << 24)
            state |= ((bus.read(P.IRQ) & 255) << 16) | ((bus.read(P.FLEVEL) & 255) << 8)
            record(name + "0-stopped", state | (bus.read(P.OUT) & 255))
            record(name + "0-child", bus.read(P.CMD0))

    def run(groups):
        def capture(bus):
            bus.pause = lambda: None
            data = {}

            def record(key, *words):
                if key in data:
                    raise ValueError(f"duplicate result {key}")
                data[key] = words[0] if len(words) == 1 else words

            for group in groups:
                group(bus, record)
            return data
        return E.pins.run_stopped(capture)

    return {
        "D3": run((P.stopped, P.corners)),
        "D3S": E.status.emulator(),
        "D3E": run((E.edges.stopped,)),
        "D3X": run((forced,)),
        "D3P": run((E.interactions.planes,)),
    }


def summarize(outputs, show=False):
    rows = {(r.group, r.key): r for r in E.recent(E.read(E.RAW), E.read(E.EXTRA))}
    if {k: len(v) for k, v in outputs.items()} != EXPECTED:
        raise ValueError("incomplete emulator observation set")
    board, previous = Counter(), Counter()
    if show:
        print("source\tprobe\tkey\tprior\tpico\temulator")
    for tag, data in outputs.items():
        for key, value in data.items():
            row = rows[tag, key]
            if tag == "D3S":
                value = tuple(value)
            board[tag] += int(value != row.observed)
            previous[tag] += int(value != row.prediction)
            if show:
                print(row.source, tag, key,
                      *(encode(tag, x) for x in (row.prediction, row.observed, value)), sep="\t")
    return board, previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="rerun with Node and the installed pinned package")
    parser.add_argument("--rows", action="store_true", help="print all measured, predicted and emulated values")
    args = parser.parse_args()
    reference = json.loads(RECEIPT.read_bytes())
    if args.run and json.loads(json.dumps(collect())) != reference:
        raise SystemExit("live stopped-machine replay differs from archived emulator results")
    board, old = summarize(reference, args.rows)
    for tag, total in EXPECTED.items():
        print(f"{tag} {total} rows, {board[tag]} differences from the Pico, {old[tag]} from prior predictions")
    print(f"Total {sum(EXPECTED.values())} rows, {sum(board.values())} differences from the Pico")


if __name__ == "__main__":
    main()
