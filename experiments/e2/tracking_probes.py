# SPDX-License-Identifier: Apache-2.0
"""Check both CRC streams and predict USB strobes from sender edges alone."""
from fractions import Fraction
import json
from math import ceil
from pathlib import Path
from struct import iter_unpack
import subprocess
import sys

from bit_check import reflect, shift, wire_bits
from check_forward import DM, TOKEN, stimulus
from check_live import usb
from later import digest, need
from turnaround import gap

HERE = Path(__file__).resolve().parent
START = 541
ACTIVE = 8788
RATES = [(0, 1), (-2500, 23), (2500, 9)]


def predict(wave, phase, rate):
    """No chip model. First rising sample, two sync stages, then the D- clock."""
    wire = wave[::4]
    assert [v for v in wire for _ in range(4)] == wave
    head = len(TOKEN)+3
    data = wire[head:-3]
    t0 = START + 333 + Fraction(phase, 32)
    period = Fraction(4000000, 1000000+rate)
    # Each symbol enters at the first rising sample no earlier than its
    # boundary. SMs see that through two input flops, including at SE0.
    starts = [ceil(t0 + i*period - Fraction(1, 2))+2 for i in range(len(wire))]
    clocks = starts[head:-2]
    pulses, samples = [], []
    prior = run = 0
    for i, pair in enumerate(data):
        dm = pair >> DM & 1
        bit = int(dm == prior)
        prior = dm
        # SM1, divided by four. A transition replaces the next timer tick
        # by the center of this symbol. A run continues with the old phase.
        pulses.append(clocks[i] + 2 if not bit else pulses[-1]+4)
        if run == 6:
            assert bit == 0
            run = 0
            continue
        run = run+1 if bit else 0
        if i < 16:  # SYNC and PID
            continue
        if len(samples) <= 32:
            tick = clocks[0]+4*i+1+int(len(samples) == 32)
        else:
            # One cycle each for IRQ visibility, WAIT and JMP.
            tick = max(tick, pulses[i-1])+3
        assert clocks[i] <= tick < clocks[i+1], (rate, i, clocks[i:i+2], tick)
        samples.append((tick, bit))
    assert len(samples) == 528
    return samples


def trial(folder, rate, phase, key):
    frame, payload, wave = stimulus(333, key)
    usb_samples = predict(wave, phase, rate)
    packet = usb.data("DATA0", payload)
    usb_input = [bit for tick, bit in usb_samples]
    bad_eth, bad_usb = key in ("eth", "both"), key in ("usb", "both")
    assert usb_input[:512] == wire_bits(payload)
    assert sum(a != b for a, b in zip(packet[8:], usb_input, strict=True)) == bad_usb
    original = stimulus(333, "clean")[0].rx
    assert sum((a ^ b).bit_count() for a, b in zip(frame.rx, original, strict=True)) == bad_eth
    data = (folder / "job.bin").read_bytes()
    clocks = len(data)//16
    rows = list(iter_unpack("<HHBBIHBxxx", data))
    assert rows[START-25][2:5] == (3, 0, 15)
    assert all(r[2] == 1 for r in rows[START-24:START+ACTIVE])
    assert clocks == (9333 if bad_eth else 9405 if bad_usb else 9407)
    ack = [i for i, r in enumerate(rows[START:START+ACTIVE]) if r[-1]]
    assert len(ack) == (0 if bad_usb else 77)
    pause = gap(phase, rate, ack[0]) if ack else None
    if pause is not None:
        assert 8 <= pause <= 26
    expected = (wire_bits(frame.rx), usb_input)
    registers = [0xffffffff, 0xffff]
    observed = [[], []]
    shifts = folder / "shifts.txt"
    assert shifts.read_bytes() == (folder / "flop.txt").read_bytes()
    last = -1
    for line in shifts.read_text().splitlines():
        w = line.split()
        t = int(w[0])
        assert START <= t < START+ACTIVE and t > last and len(w) == 11
        last = t
        assert w[1:3] in (["1", "0"], ["0", "1"], ["1", "1"])
        for lane, (poly, residue) in enumerate(((0xedb88320, 0xc704dd7b), (0xa001, 0x800d0000))):
            if w[1+lane] == "0":
                continue
            bit = int(w[3+lane])
            assert bit == expected[lane][len(observed[lane])]
            assert int(w[5+lane], 16) == reflect(registers[lane])
            registers[lane] = shift(registers[lane], bit, poly)
            value = reflect(registers[lane])
            assert int(w[7+lane], 16) == value
            assert int(w[9+lane]) == (value == residue)
            observed[lane].append(t)
    assert [len(seq) for seq in observed] == [544, 528]
    assert observed[1] == [t for t, _ in usb_samples]
    assert (registers[0] == 0xdebb20e3, registers[1] == 0xb001) == (not bad_eth, not bad_usb)
    common = sorted(set(observed[0]) & set(observed[1]))
    assert len(common) > 20
    line = (f"clocks {clocks} ethernet 544 usb 528 both {len(common)} "
            f"first {common[0]} last {common[-1]} idle {ACTIVE+24}")
    for mode in ("latch", "flop"):
        assert (folder / (mode+".log")).read_text().splitlines()[0] == line
    return dict(clocks=clocks, both=len(common), first=common[0], last=common[-1],
                ack_clocks=float(pause) if pause is not None else None, usb_strobes_predicted=len(usb_samples),
                trace_sha256=digest(folder/"job.bin"), shifts_sha256=digest(shifts)), observed


def verify(fw, out):
    need(__debug__, "Assertions required")
    name, patch, tree = json.loads((HERE/"tracking.json").read_bytes())["layer"]
    need(digest(HERE/name) == patch, "Changed patch")
    subprocess.run(["git", "diff", "--quiet", tree], cwd=fw, check=True)
    rows = {}
    reference = {}
    for rate, phase in RATES:
        for key in ("clean", "eth", "usb", "both"):
            label = f"{rate}-{key}"
            row, traces = trial(out/label, rate, phase, key)
            rows[label] = row
            for lane, ident in enumerate((("eth", key in ("eth", "both")), ("usb", rate))):
                need(reference.setdefault(ident, traces[lane]) == traces[lane],
                     "Unexpected movement of the other link")
    return dict(tree=tree, setup_clocks=START, silent_clocks=ACTIVE, rates_and_phases=[list(x) for x in RATES],
                storage=["flop", "latch"], checks=rows)


if __name__ == "__main__":
    print(json.dumps(verify(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
