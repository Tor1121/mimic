# SPDX-License-Identifier: Apache-2.0
"""Challenge the serial pin reader, source list and outcome checks with local edits."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_bridge import read
from audit_switch import decode
from record import HERE, sources, transcript


def reject(func, *args):
    try:
        func(*args)
    except AssertionError:
        return
    raise AssertionError(f"{func.__name__} accepted altered evidence")


def check(chip, build, serial, log):
    sim = build/"Vswitch_top"
    comparison = (serial/"switch.json").read_text()
    trace = log.read_text()
    summary = ("1545712 host, 1545189 device, 1542615 coupled clocks, "
               "193 writes, 4 reads, 128 MISO bits identical")
    transcript(sim, trace, comparison, summary)
    updates = [("MOSI word", "MISO word"), ("MISO bit got", "MOSI bit got"),
               ("filtered CSn spike", "unfiltered CSn spike"), ("clock 249", "clock 248"),
               ("1542615 coupled", "1542612 coupled"), ("128 MISO bits identical", "127 MISO bits identical"),
               ('"packet_count": 83', '"packet_count": 82')]
    for old, new in updates:
        assert old in trace
        reject(transcript, sim, trace.replace(old, new, 1), comparison, summary)
    reject(transcript, sim, trace+"passed\n", comparison, summary)

    sources(chip, build)
    lines = (build/"sources.sha256").read_text().splitlines(keepends=True)
    with TemporaryDirectory() as root:
        checked = Path(root)
        for wrong in (lines[1:], lines+[lines[0]], ["x"+lines[0][1:]]+lines[1:]):
            (checked/"sources.sha256").write_text("".join(wrong))
            reject(sources, chip, checked)

    receipt = json.loads((HERE/"c2.json").read_bytes())
    start = receipt["boot"]["device"]["setup"] + receipt["switch"]
    pins = bytearray((serial/"switch.bin").read_bytes())
    records = bytearray(read(serial/"device.bin.gz"))
    expected = json.loads(comparison)["serial"]
    assert decode(pins, records, start) == expected
    sample = next(i for i, x in enumerate(pins) if x & 8)
    event = next(i for i in range(len(pins)) if records[(start+i)*16+4] == 2)
    for field, index, bit in (
            (pins, sample, 16), (pins, sample, 8), (pins, sample, 1),
            (pins, sample, 2), (pins, sample-1, 4), (pins, -1, 1),
            (records, (start+event)*16+4, 2), (records, (start+event)*16+5, 1),
            (records, (start+event)*16+6, 1), (records, start*16+4, 2)):
        field[index] ^= bit
        reject(decode, pins, records, start)
        field[index] ^= bit
    assert decode(pins, records, start) == expected
    print("Rejected 8 transcript, 3 source and 10 serial edits")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    p = ArgumentParser(description=__doc__)
    for key in ("chip", "build", "serial", "log"):
        p.add_argument(key, type=Path)
    check(**vars(p.parse_args()))
