"""From the repo root, with sigrok-cli and the pinned SIGROKDECODE_DIR:
python3 -m pytest -s verif/heldout/runs3/cec/test_cec.py
Set CEC_HZ=40000000 for the three cases and negative control at full clock.
"""
import os
from pathlib import Path
import random
import sys

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]

from driver import Follower, Initiator
from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

SOURCE = (HERE / "cec.pio").read_text()
FAST_SIM = 100_000


def contents(seed):
    rng = random.Random(seed)
    # Independently initialised playback device and TV. Tables 5, 6, 15, 18, 22.
    src = rng.choice((4, 8)) << 4
    name = bytes(rng.randrange(65, 91) for _ in range(2))
    return [bytes([src, 0x47]) + name,                        # Set OSD Name
            bytes([src | 15, 0x82, rng.randrange(1, 5) << 4, 0]),  # Active Source
            bytes([src, 0x90, rng.randrange(4)])]             # Report Power Status


def bench(hz=FAST_SIM, source=SOURCE, external_low=lambda: False):
    # Two pads tied to the same pulled-up wire, sampled every chip clock.
    def wire():
        return 0 if sim.model.pads_oe & 3 or external_low() else 3

    sim = Sim(pads=wire)
    programs = assemble(source)
    tx = Initiator(sim.host, programs, 0, hz)
    rx = Follower(sim.host, programs, 1, 0, hz)
    return sim, tx, rx


def judge(sim, hz):
    assert not any(sim.out)      # neither pad ever sources current
    wave = [v & 1 for v in sim.inp]
    lines = decode(wave, hz, "cec:cec=0", "cec=st:byte:eom-0:eom-1:ack:nack:frame:section:warning")
    print(lines)
    return lines


def accepted(lines, frame):
    expected = ["ST"]
    for i, byte in enumerate(frame):
        expected += [f"0x{byte:02x}", "EOM=Y" if i == len(frame) - 1 else "EOM=N", "ACK"]
    expected.append(frame.hex(":"))
    return [s for s in lines if not s.startswith("HDR:")] == expected


def pulses(samples, mask):
    """Half-open intervals when the masked output enable is asserted."""
    edges = []
    previous = False
    for i, sample in enumerate(samples):
        current = bool(sample & mask)
        if current != previous:
            edges.append(i)
            previous = current
    assert not previous
    return list(zip(edges[::2], edges[1::2]))


def check_timing(sim, hz, frame):
    unit = hz // 10_000             # 100 us
    tx = pulses(sim.oe, 1)
    start = tx[0][0]
    assert start >= 120 * unit
    expected = [(start, start + 37 * unit)]
    ack_edges = []
    edge = start + 45 * unit
    for i, byte in enumerate(frame):
        bits = [int(c) for c in f"{byte:08b}"] + [i == len(frame) - 1, 1]
        for bit in bits:
            expected.append((edge, edge + (6 if bit else 15) * unit))
            edge += 24 * unit
        ack_edges.append(edge - 24 * unit)
    assert tx == expected
    rx = pulses(sim.oe, 2)
    if frame[0] & 15 == 15:
        assert rx == []
    else:
        assert len(rx) == len(frame)
        for (low, release), fall in zip(rx, ack_edges):
            assert 0 < low - fall <= 3.5 * unit
            assert 13 * unit <= release - fall <= 17 * unit


@pytest.mark.parametrize("frame", contents(0xCEC), ids=["name", "active", "power"])
def test_link(frame):
    hz = int(os.environ.get("CEC_HZ", FAST_SIM))
    sim, tx, rx = bench(hz)
    tx.start(frame)
    sim.run((25 + 24 * len(frame)) * hz // 1000)
    assert tx.result() is True
    assert rx.frames() == [frame]
    check_timing(sim, hz, frame)
    assert accepted(judge(sim, hz), frame)


def test_wrong_program():
    # Only the initiator program changes. 4.8 ms low exceeds the 3.9 ms
    # maximum. Neither the follower nor the decoder should accept the frame.
    broken = SOURCE.replace("nop [4]", "nop [15]", 1)
    assert broken != SOURCE
    hz = int(os.environ.get("CEC_HZ", FAST_SIM))
    sim, tx, rx = bench(hz, broken)
    frame = contents(0xCEC)[0]
    tx.start(frame)
    sim.run((25 + 24 * len(frame)) * hz // 1000)
    lines = judge(sim, hz)
    assert "Invalid pulse: Wrong timing" in lines
    assert not accepted(lines, frame)
    assert rx.frames() == []
    assert tx.result() is False


def test_poll():
    sim, tx, rx = bench()
    frame = b"\x40"
    assert tx.send(frame, wait=lambda: sim.run(50))
    sim.run(1000)
    assert rx.frames() == [frame]
    check_timing(sim, FAST_SIM, frame)
    assert accepted(judge(sim, FAST_SIM), frame)


def test_retry_and_recovery():
    sim, tx, rx = bench()
    # Nobody at address 5. A long message leaves unsent blocks in both
    # FIFO and store. Retry once, dropping everything after each header.
    assert not tx.send(b"\x45\x89" + bytes(range(14)), wait=lambda: sim.run(50))
    intervals = pulses(sim.oe, 1)
    assert len(intervals) == 22
    assert 720 <= intervals[11][0] - intervals[10][0] < 1200
    assert not pulses(sim.oe, 2)
    assert rx.frames() == []
    # A good maximum-size Vendor Command (CEC Table 13) after both aborts.
    frame = b"\x40\x89" + bytes(range(14))
    assert tx.send(frame, wait=lambda: sim.run(50))
    sim.run(1000)
    assert rx.frames() == [frame]
    lines = judge(sim, FAST_SIM)
    aborted = ["ST", "0x45", "EOM=N", "NACK", "45"]
    fields = [s for s in lines if not s.startswith("HDR:")]
    assert fields[:10] == aborted * 2
    assert accepted(fields[10:], frame)


@pytest.mark.parametrize("bit_number", [1, 9], ids=["arbitration", "broadcast-rejected"])
def test_another_device_holds_low(bit_number):
    # Extend a one to a zero in the source nibble or broadcast ACK slot.
    # Wait for the actual start edge, then time from there.
    low = False
    sim, tx, rx = bench(external_low=lambda: low)
    tx.start(b"\x4f\x82\x10\x00")
    sim.run(1500)
    start = sim.oe.index(1)
    edge = start + 450 + 240 * bit_number
    sim.run(edge + 20 - len(sim.oe))
    low = True
    sim.run(130)
    low = False
    sim.run(1000)
    assert tx.result() is False
    assert len(pulses(sim.oe, 1)) == bit_number + 2
    assert rx.frames() == []


def test_busy_then_back_to_back():
    low = True
    sim, tx, rx = bench(external_low=lambda: low)
    poll = b"\x40"
    tx.start(poll)
    sim.run(2000)
    assert not any(sim.oe)
    low = False
    released = len(sim.oe)
    sim.run(4100)
    assert tx.result() is True
    assert tx.send(poll, gap="same", wait=lambda: sim.run(50))
    sim.run(1000)
    starts = [a for a, b in pulses(sim.oe, 1)]
    assert len(starts) == 22
    assert 1200 <= starts[0] - released < 1680
    assert 1680 <= starts[11] - starts[10] < 2400
    assert rx.frames() == [poll, poll]


@pytest.mark.parametrize("total", [430, 470, 490])
def test_follower_with_independent_timing(total):
    # A TV asks playback device 4 for its OSD name. Alternate opposite
    # limits of the data-bit timing windows and vary both start widths.
    # Keep low widths in samples at 100 kHz. 490 is an invalid total.
    low = False
    # Both pads see the bus. The external initiator replaces SM0.
    sim = Sim(pads=lambda: 0 if low or sim.model.pads_oe & 2 else 3)
    rx = Follower(sim.host, assemble(SOURCE), 1, 4, FAST_SIM)

    def pulse(width, period):
        nonlocal low
        low = True
        sim.run(width)
        low = False
        sim.run(period - width)

    sim.run(1300)
    pulse(350 if total == 430 else 390, total)
    for i, byte in enumerate(b"\x04\x46"):
        for j, bit in enumerate(f"{byte:08b}{i}"):
            width = (40 if bit == "1" else 130) + 40 * (j % 2)
            pulse(width, 205 if j % 2 else 275)
        pulse(40, 205)  # initiator releases early, follower must still hold ACK
    sim.run(1000)
    if total == 490:
        assert rx.frames() == []
        assert not any(sim.oe)
    else:
        assert rx.frames() == [b"\x04\x46"]
        assert len(pulses(sim.oe, 2)) == 2
        assert accepted(judge(sim, FAST_SIM), b"\x04\x46")


def test_receive_buffer_boundary(monkeypatch):
    # Force the last two bytes to wait in the FIFO while the host takes
    # the first half of a frame from a deliberately small capture.
    monkeypatch.setattr(Follower, "CAPACITY", 2)
    sim, tx, rx = bench()
    frame = contents(0xCEC)[0]
    assert tx.send(frame, wait=lambda: sim.run(50))
    assert rx.frames() == []
    sim.run(20)
    assert rx.frames() == [frame]
    assert rx.frames() == []
