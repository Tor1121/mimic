# SPDX-License-Identifier: Apache-2.0
"""Time the first driven K from the incoming SE0 to J transition at the pads."""
from fractions import Fraction
import json
from pathlib import Path
import re
import sys

from later import need
from sweep import read
import skew


def rows(path):
    return [tuple(map(int, row)) for row in re.findall(
        r"^\.*SKEW (\d+) ([01]) (-?\d+) (-?\d+) (-?\d+)$", path.read_text(), re.M)]


def gap(phase, ppm, first):
    # Peer starts after a fractional offset from the falling edge. The first
    # symbol driven is J. The next, K, appears a half clock after a fall.
    # 2356 clocks include the final four clocks of the returning J.
    end = 333 + Fraction(phase, 32) + Fraction(2352*1000000, 1000000+ppm)
    return first + 1 + Fraction(1, 2) - end


def control(work, name):
    _, total = read(work, name+"-guard", 18)
    log = (work / (name+"-guard.log")).read_text()
    cases = re.findall(r"^\.*GATE (\d+) (\d+) (\w+) (\d+) ([01]) (0|77) ([01])$", log, re.M)
    need("18 passed in " in log and len(cases) == 18, "Missing length or CRC controls")
    clean = {}
    for start, size, fault, silent, eth, ack, serial in cases:
        if size != "68" or fault != "clean":
            need(serial == "0", "False release")
            continue
        need(silent == "8788", "Different duration")
        clean[start] = [int(eth), int(ack), int(serial)]
    expected = {"25": [0, 77, 0], "333": [1, 0, 0], "506": [1, 0, 0]} if name == "e1" else {
        k: [1, 77, 1] for k in ("25", "333", "506")}
    need(clean == expected, "Wrong single or dual response")
    return dict(**total, ether_ok_ack_clocks_released=clean)


def compare(work):
    before = skew.verify(work)
    after = skew.verify(work, "guarded")
    need(before["ack_cycles"] == [2692, 2693] and after["ack_cycles"] == [2694, 2695], "ACK cycles")
    need(dict(after, ack_cycles=before["ack_cycles"]) == before, "Different accept/reject pattern or UART")
    samples = []
    early = []
    for original, updated in zip(rows(work/"skew.log"), rows(work/"guarded.log"), strict=True):
        phase, damaged, ppm, ack, sent = original
        if ack < 0:
            need(original == updated, "Changed rejection")
            continue
        need(not damaged and updated == (phase, damaged, ppm, ack+2, sent), "Changed control flow")
        old = gap(phase, ppm, ack)
        new = gap(phase, ppm, ack+2)
        need(8 <= new <= 26 and new == old+2, "Guard failed")
        if old < 8:
            early.append([phase, ppm])
        samples.append((old, new, phase, ppm))
    need(len(samples) == 120 and len(early) == 32, "Lost the original timing failure")
    low, high = min(samples), max(samples)
    return dict(verified=after, unit="48 MHz clocks", range_required=[8, 26],
                length_and_crc_controls={k: control(work, k) for k in ("e1", "reply")},
                early_before=early, early_after=0, late_after=0,
                minimum=dict(phase=low[2], ppm=low[3], before=float(low[0]), after=float(low[1])),
                maximum=dict(phase=high[2], ppm=high[3], before=float(high[0]), after=float(high[1])),
                accepted_by_ppm={r: len(y) for r, y in after["accepted_phases_by_ppm"].items()})


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2))
