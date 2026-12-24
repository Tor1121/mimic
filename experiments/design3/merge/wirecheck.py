# SPDX-License-Identifier: Apache-2.0
"""Predict every output change caused by one altered MOSI bit."""
import argparse
from pathlib import Path
import json
import sys

from extract import identify, require
from pins import Session, decode, digest
from release import tape
from storage import legal, locations, selection

HANDOFF = 23344
MISO = 8 << 16  # dedicated outputs, levels and enables in descending byte order


def prediction(length, windows):
    # Handoff writes 33 instead of the incorrect c9. The next write
    # changes the good enables to 3c. Later both are identically inverted.
    payload = 0x3c ^ 0xc9
    expected = [0]*HANDOFF + [0x33 ^ 0xc9] + [payload]*(length-HANDOFF-1)
    require(len(windows) == 2, "Missing OE read")
    for window in windows:
        start = window.start
        stop = window.stop - 8  # end of selection
        require(stop == start + 8*40 + 4, "Unexpected SPI read interval")
        # One eight-bit status byte before the differing low byte.
        # Each SCK falling edge reaches speculative MISO two clocks later.
        for i in range(8):
            if payload & (128 >> i):
                first = start + 8*(8+i) + 2
                for t in range(first, first+8):
                    expected[t] |= MISO
        # The stream prefetches bit 7 of another low byte on the last
        # falling edge. Filtered CSn takes three clocks to hide this bit.
        for t in range(stop-4+2, stop+3):
            expected[t] |= MISO
    return expected


def first(good, changed, expected):
    for t, (a, b, mask) in enumerate(zip(good, changed, expected, strict=True)):
        if a ^ b != mask:
            return t
    return None


def controls(good, changed, expected, windows, samples):
    """Move each entire difference waveform late by one clock. Also edit single bits."""
    caught = {}

    def must_fail(name, trial, when):
        require(first(good, trial, expected) == when, f"Missed {name}")
        caught[name] = when

    def flip(name, when, bit):
        trial = changed.copy()
        trial[when] ^= bit
        must_fail(name, trial, when)

    flip("early", HANDOFF-1, 1)
    flip("unrelated_level", HANDOFF+1, 1 << 8)
    for n, window in enumerate(windows):
        trial = changed.copy()
        for t in window:
            trial[t] ^= (changed[t] ^ good[t] ^ changed[t-1] ^ good[t-1]) & MISO
        require(all(changed[t] == trial[t] for t in samples), "Shift touched a sampled bit")
        must_fail(f"late{n}", trial, window.start + 66)
        flip(f"tail{n}", window.stop - 6, MISO)
        flip(f"status{n}", window.start + 3, MISO)
    return caught


def check(chip, folder):
    src = chip / "src"
    variant, source = identify(src)
    switch = folder / "select.v"
    if switch.exists():
        require(switch.read_text() == selection(src), "Different latch selection")
    locations(src, folder, switch.exists())
    outputs, drives = [], []
    for name, sm in (("clean", None), ("wrong", 3)):
        packet = tape("together", sm)[0]
        session = Session(packet)
        path = folder / name
        data = [int(x, 16) for x in (path / "pins.hex").read_text().splitlines()]
        require(data == session.drive, "Different SPI tape")
        observed = decode((path / "observed.txt").read_text())
        hit = session.first(observed)
        require(hit == (None if sm is None else (HANDOFF, "enable")), "Unexpected first error")
        count, windows = legal(data, packet, observed, sm is not None)
        require(count == 99, "Missing SPI command")
        drives.append(data)
        outputs.append(observed)

    mosichange = [(i,a ^ b) for i,(a,b) in enumerate(zip(*drives, strict=True)) if a != b]
    require(mosichange == [(i,4) for i in range(22928,22936)], "Expected one MOSI bit")
    expected = prediction(len(outputs[0]), windows)
    miss = first(*outputs, expected)
    require(miss is None, f"Wrong 24-bit difference on clock {miss}")
    return dict(variant=variant, source=source, clocks=len(expected),
                clean_sha256=digest(outputs[0]), changed_sha256=digest(outputs[1]),
                oe_changed=sum(bool(x & 255) for x in expected),
                miso_changed=sum(bool(x & MISO) for x in expected),
                controls=controls(*outputs, expected, windows, session.check))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("pins", type=Path)
    args = p.parse_args()
    sys.path.insert(0, str(args.chip.resolve() / "sw"))
    print(json.dumps(check(args.chip.resolve(), args.pins.resolve()), indent=2))
