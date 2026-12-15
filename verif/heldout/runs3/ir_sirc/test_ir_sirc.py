"""Set SIGROKDECODE_DIR to the pinned decoders directory.
Set SIRC_FULL_CLOCK=1 for the 40 MHz replay.
"""

import os
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

from driver import SircRx, SircTx


SOURCE = (HERE / "ir_sirc.pio").read_text()
TICK_HZ = 160_000
LED, ENVELOPE, INPUT = 12, 13, 9


def transmit(frames, source=SOURCE, hz=TICK_HZ):
    programs = assemble(source)

    def wire():
        # Feed the envelope output back to a separate receiver input.
        return ((sim.out[-1] >> ENVELOPE) & 1) << INPUT if sim.out else 0

    sim = Sim(pads=wire)
    rx = SircRx(sim.host, 1, programs["ir_sirc_rx"], INPUT, hz)
    tx = SircTx(sim.host, 0, programs["ir_sirc_tx"], LED, hz)
    for frame in frames:
        tx.send(*frame)
    sim.run(hz * (45 * len(frames) + 2) // 1000)
    return sim, rx.poll()


def judge(sim, hz):
    fields = decode(sim.wave(ENVELOPE), hz, "ir_sirc:ir=0:polarity=active-high",
                    "ir_sirc=fields:warnings", channels=1)
    print(fields)
    return fields


def expected_fields(frames):
    fields = []
    for _, command, address, extended in frames:
        fields.extend(["Start", f"Command: 0x{command:02X}", f"Address: 0x{address:02X}"])
        if extended is not None:
            fields.append(f"Extended: 0x{extended:02X}")
    return fields


def check_pads(sim, hz, frames):
    # Compare both outputs every clock, including all low time between
    # frames. Generate the expected train field by field in wire order.
    pads = bytes((value >> LED) & 3 for value in sim.out)
    pos = pads.index(3)
    assert not any(pads[:pos])
    quarter = hz // (4 * 40_000)
    carrier = b'\x03' * quarter + b'\x02' * (3 * quarter)
    space = bytes(hz * 600 // 1_000_000)
    period = hz * 45 // 1000
    for bits, command, address, extended in frames:
        train = bytearray(carrier * 96)
        fields = [(command, 7), (address, 8 if bits == 15 else 5)]
        if bits == 20:
            fields.append((extended, 8))
        for value, width in fields:
            for i in range(width):
                train.extend(space)
                train.extend(carrier * (48 if value & (1 << i) else 24))
        assert pads[pos:pos + period] == train.ljust(period, b'\x00')
        pos += period
    assert not any(pads[pos:])


def test_seeded_frames_and_hold():
    rng = random.Random(0x51AC3)
    frames = [(bits, rng.randrange(128), rng.randrange(256 if bits == 15 else 32),
               rng.randrange(256) if bits == 20 else None) for bits in (12, 15, 20)]
    frames.append(frames[-1])  # held key
    hz = 40_000_000 if os.getenv("SIRC_FULL_CLOCK") == "1" else TICK_HZ
    sim, received = transmit(frames, hz=hz)
    assert judge(sim, hz) == expected_fields(frames)
    check_pads(sim, hz, frames)
    assert received == frames


def test_wrong_start_burst():
    # Change the PIO itself, leaving both the driver and decoder alone.
    broken = SOURCE.replace("set x, 3 ", "set x, 1 ")
    assert broken != SOURCE
    frames = [(12, 19, 1, None)]  # example from the article
    sim, received = transmit(frames, broken)
    envelope = sim.wave(ENVELOPE)
    start = envelope.index(1)
    assert envelope.index(0, start) - start == 192  # 1.2 ms instead of 2.4
    fields = judge(sim, TICK_HZ)
    assert not any(field.startswith("Command:") for field in fields)
    assert received == []


def test_shortest_and_longest():
    frames = [(12, 0, 0, None), (20, 127, 31, 255), (15, 127, 255, None),
              (12, 19, 1, None)]
    sim, received = transmit(frames)
    check_pads(sim, TICK_HZ, frames)
    assert received == frames
    assert judge(sim, TICK_HZ) == expected_fields(frames)


def test_receiver_waits_for_more_bits():
    # Drive the receiver alone. A 12- or 15-bit prefix can still grow.
    for bits in (12, 15):
        sim = Sim()
        rx = SircRx(sim.host, 1, assemble(SOURCE)["ir_sirc_rx"], INPUT, TICK_HZ)
        sim.pads_in = 1 << INPUT
        sim.run(384)
        for _ in range(bits):
            sim.pads_in = 0
            sim.run(96)
            sim.pads_in = 1 << INPUT
            sim.run(96)
        sim.pads_in = 0
        sim.run(1600)  # 10 ms
        assert rx.poll() == []
        sim.run(640)   # 14 ms total, beyond the watchdog
        assert rx.poll() == [(bits, 0, 0, None)]
