# SPDX-License-Identifier: Apache-2.0
"""Re-read saved package samples using CSn and SCK as the only frame markers."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import re


def frames(stim, trace, right):
    """Select a bus, check framing and recover bytes directly from edge times."""
    levels = [row >> (3*right) & 7 for row in stim]
    previous = 0
    for idle, rows in groupby(range(len(levels)), key=lambda t: levels[t] & 1):
        times = list(rows)
        lo, hi = times[0], times[-1] + 1
        if idle:
            assert hi-lo >= 8 and all(levels[t] == 1 for t in times)
            continue
        assert lo > previous and hi < len(stim)
        previous = hi
        rises = [t for t in times if (levels[t] & 2) and not (levels[t-1] & 2)]
        assert rises and len(rises) % 8 == 0

        def octets(bits):
            return int("".join(str(b) for b in bits), 2).to_bytes(len(rises)//8, "big")

        tx = octets(levels[t] >> 2 for t in rises)
        rx = octets(trace[t-1] >> (12+right) & 1 for t in rises)
        half = (3 if lo == 128 else 2) if tx[0] >= 128 else 4
        assert rises == list(range(lo+2*half, hi, 2*half))
        assert hi == rises[-1]+2*half
        assert all(bool(levels[t] & 2) == ((t-lo)//half in range(2, 2*len(rises)+1, 2))
                   for t in times)
        for t in rises:
            assert len({levels[i] >> 2 for i in range(t-half, t+half)}) == 1
        yield lo, hi, tx, rx


def wires(row, stim, trace):
    """Build the six pin levels from the timing diagram alone."""
    case, start = row["case"], row["first"]
    word = 0xa6 if case in ("legacy", "off") else 0xa7
    reply = 0x58 if case in ("sticky", "return") else 0x59
    drive, fault = bytearray(len(trace)), bytearray(len(trace))
    for bit in range(8):
        for t in range(3 if word & (1 << bit) == 0 else 9):
            drive[start + 3 + 14*bit + t] |= 1
        for t in range(6):
            drive[start + 120 + 6*bit + t] |= ((reply >> bit & 1) << 3) | (int(2 <= t < 4) << 4)
    if case != "off":
        for t in range(5, 12):
            drive[start+t] |= 4
    if case == "short":
        fault[start+6:start+12] = bytes([1]*6)
        word = 0xa6
    if case == "return":
        fault[start+123] = 8
        reply = 0x59
    receive = bytes(x ^ y for x, y in zip(drive, fault))
    assert drive == bytes(x & 63 for x in trace) and receive == bytes(x >> 6 & 63 for x in trace)
    assert fault == bytes(x >> 7 for x in stim)
    for name, pins in [("drive", drive), ("receive", receive)]:
        assert sha256(pins[start:start+256]).hexdigest() == row[name + "_sha256"]
    assert (word, reply) == (row["listener"], row["reply"])
    return reply, word


def inspect(directory, receipt):
    observed = {}
    for row in receipt["results"]:
        case = row["case"]
        assert case in ("legacy", "sticky", "off", "short", "return") and case not in observed

        def load(kind, field):
            data = (directory / f"{case}-{kind}.hex").read_bytes()
            assert sha256(data).hexdigest() == row[field]
            assert re.fullmatch(rb"(?:[0-9a-f]{4}\n)+", data)
            return [int(line, 16) for line in data.splitlines()]

        stim = load("stim", "spi_sha256")
        trace = load("trace", "trace_sha256")
        assert len(stim) == len(trace) == row["clocks"]
        assert all(x >> 6 & 1 == (t >= 96) for t, x in enumerate(stim))
        assert all(x < 16384 for x in trace)
        recovered = wires(row, stim, trace)
        observed[case] = stim
        for right in (0, 1):
            bus = list(frames(stim, trace, right))
            writes = [tx for _, _, tx, _ in bus[:-3]]
            addr = [0x8c, 0xea, 0x8f, 0x90, 0xa5, 0xa1, 0x8f, 0x90, 0xb5, 0xb1]
            assert [w[0] for w in writes] == addr + ([] if right else [0xa6]) + [0xb6, 0x80]
            for idx, name in [(3, "answer" if right else "send"), (7, "force")]:
                assert writes[idx][1:].hex() == receipt["programs"][name]["imem_le"]
            compat = int(not right and case in ("sticky", "short", "return"))
            enable = 1 if right or case == "off" else 3
            assert writes[1] == bytes([0xea, compat, 0, 0, 0])
            assert writes[-2] == bytes.fromhex("b603000000")
            if not right:
                assert writes[-3] == bytes.fromhex("a6a6000000")
            assert writes[-1] == bytes([0x80, enable, enable, 0, 0])
            assert bus[-4][1] == row["first"]
            assert bus[-3][0] - bus[-4][1] == row["exchange"] == 256
            reads = []
            for (_, _, tx, rx), addr in zip(bus[-3:], (3, 0x27, 3)):
                assert tx == bytes([addr, 0, 0, 0, 0])
                reads.append([rx[0], int.from_bytes(rx[1:], "little")])
            extra = 256 if right or case == "off" else 0
            assert reads == row["spi"][right] == [[241, extra+16], [241, recovered[right] << 24], [240, extra]]
        print(f"{case:6}  SPI readback {row['spi'][1][1][1]:08x} / {row['spi'][0][1][1]:08x}")
    first, second = (observed[name] for name in ("legacy", "sticky"))
    assert len(first) == len(second) and all(x < 128 for x in first + second)
    changed = [i for i, (x, y) in enumerate(zip(first, second)) if x != y]
    assert changed == receipt["changed_mosi"] == list(range(changed[0], changed[0]+4))
    assert all(first[i] ^ second[i] == 4 for i in changed)
    print("Only left MOSI changed on clocks", *changed)


def by_case(receipt):
    cases = [r["case"] for r in receipt["results"]]
    assert cases in (["legacy", "sticky"], ["legacy", "sticky", "off", "short", "return"])
    return {r["case"]: r for r in receipt["results"]}


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("samples", type=Path)
    p.add_argument("receipt", type=Path)
    p.add_argument("compare", type=Path, nargs="*", help="other receipts from the same programs")
    args = p.parse_args()
    if not __debug__:
        p.error("validation requires Python assertions")
    receipt = json.loads(args.receipt.read_text())
    rows = by_case(receipt)
    inspect(args.samples, receipt)
    for path in args.compare:
        other = json.loads(path.read_text())
        for key in ("programs", "bench_sha256", "changed_mosi"):
            assert other[key] == receipt[key], key
        if other["model_sha256"] != receipt["model_sha256"]:
            print("Different model source bundle for", path)
        compared = by_case(other)
        common = rows.keys() & compared.keys()
        assert all(rows[case] == compared[case] for case in common)
        print("Matched", len(common), "common runs from", path)
