# SPDX-License-Identifier: Apache-2.0
"""Recover actual shift events, check every bit and compare reflected remainders."""
from binascii import crc32
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack
import sys

from check_forward import DM, TOKEN, stimulus
from check_live import usb
from mimic.store import MimicStore


def wire_bits(data):
    return [(byte >> i) & 1 for byte in data for i in range(8)]


def reflect(state):
    # A right-shifting reflected value maps into the top of the 32-bit register.
    return int(f"{state:032b}"[::-1], 2)


def shift(state, bit, polynomial):
    return (state >> 1) ^ (polynomial if (bit ^ state) & 1 else 0)


def schedule(stream):
    """Predict every strobe independently of whether the register changes."""
    model = MimicStore()
    expected = [[], []]

    def watch(unit, lane):
        tick = unit._clock_crc

        def inspect(effects, host, members):
            if unit.crc_en:
                bit = effects[unit.crc_owner].crc_bit
                if bit >= 0:
                    assert unit.crc_owner == 2 * lane and not unit.crc_send
                    expected[lane].append((clock, bit))
            return tick(effects, host, members)
        unit._clock_crc = inspect

    watch(model.core, 0)
    watch(model.core.aux, 1)
    for clock, row in enumerate(iter_unpack("<HHBBIHBxxx", stream)):
        pins, mid, flags, addr, data, value, oe = row
        bus = ("w", addr, data) if flags & 2 else ("r", addr) if flags & 4 else None
        answer = model.step(pins, bus, mid if flags & 1 else None)
        assert (model.pads_out, model.pads_oe) == (value, oe), clock
        if flags & 8:
            assert data == answer, clock
    return expected


def check(folder, fault):
    frame, payload, wave = stimulus(333, fault)
    ethernet = frame.rx
    symbols = [sample >> DM for sample in wave[4*(len(TOKEN)+3)::4]]
    packet = usb.packet_bits([(x & 1, x >> 1) for x in symbols])
    assert packet[:8] == usb.pid_bits("DATA0")
    bits = (wire_bits(ethernet), packet[8:])
    assert (len(bits[0]), len(bits[1])) == (544, 528)
    assert bits[1][:512] == wire_bits(payload)
    flipped = (fault in ("eth", "both"), fault in ("usb", "both"))
    clean = stimulus(333, "clean")[0].rx
    assert sum((a ^ b).bit_count() for a, b in zip(ethernet, clean, strict=True)) == flipped[0]
    assert (crc32(ethernet[:-4]) != int.from_bytes(ethernet[-4:], "little")) == flipped[0]
    crc = 0xffff
    for bit in bits[1][:512]:
        crc = shift(crc, bit, 0xa001)
    trailer = wire_bits((crc ^ 0xffff).to_bytes(2, "little"))
    assert sum(a != b for a, b in zip(trailer, bits[1][512:], strict=True)) == flipped[1]
    trace = (folder / "job.bin").read_bytes()
    expected = schedule(trace)
    rows = (folder / "shifts.txt").read_bytes()
    events = [[], []]
    states = [0xffffffff, 0xffff]
    last = -1
    for line in rows.splitlines():
        fields = line.split()
        assert len(fields) == 11
        cycle = int(fields[0])
        assert last < cycle < len(trace)//16
        last = cycle
        for lane, (poly, residue) in enumerate(((0xedb88320, 0xc704dd7b), (0xa001, 0x800d0000))):
            assert fields[lane + 1] in (b"0", b"1")
            if fields[lane + 1] == b"0":
                continue
            incoming = int(fields[3 + lane])
            index = len(events[lane])
            assert expected[lane][index] == (cycle, incoming)
            assert incoming == bits[lane][index], (lane, cycle, index)
            assert int(fields[5 + lane], 16) == reflect(states[lane]), (lane, cycle, "before")
            states[lane] = shift(states[lane], incoming, poly)
            after = reflect(states[lane])
            assert int(fields[7 + lane], 16) == after, (lane, cycle, "after")
            assert int(fields[9 + lane]) == (after == residue), (lane, cycle, "verdict")
            events[lane].append(cycle)
    assert list(map(len, events)) == list(map(len, expected)) == [544, 528]
    assert (states[0] == 0xdebb20e3, states[1] == 0xb001) == tuple(not bad for bad in flipped)
    common = sorted(set(events[0]) & set(events[1]))
    # The Ethernet error flips data bit 336. The changed number of
    # transitions advances the jitter sequence differently. Require
    # the counts measured in the prior software runs for each input.
    assert len(common) == (99 if flipped[0] else 102)
    assert not any(b & 6 for b in trace[4+16*min(e[0] for e in events):16*(last+1):16])
    return dict(fault=fault, clocks=len(trace)//16, shifted=[len(e) for e in events],
                both=len(common), first=common[0], last=common[-1],
                registers=[f"{reflect(s):08x}" for s in states],
                trace_sha256=sha256(trace).hexdigest(), shifts_sha256=sha256(rows).hexdigest())


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    print(json.dumps(check(Path(sys.argv[1]), sys.argv[2]), indent=2))
