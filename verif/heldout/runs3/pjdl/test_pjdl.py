"""PJDL v5.0, mode 4. Run with sw and sw/tests on PYTHONPATH."""
from itertools import groupby
from pathlib import Path
import random
import pytest

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

import driver

SOURCE = Path(__file__).with_name("pjdl.pio").read_text()
SEED = 0x504a444c
MHZ = 40


def exchange(frame, response=False, reply=None, source=SOURCE, preamble=1, contend=False):
    busy_until = 0

    def wire():
        # Bidirectional pads 0 and 1 on one pulled-down net.
        enabled = sim.model.pads_oe & 3
        assert enabled != 3
        if len(sim.out) < busy_until:
            assert not enabled
            return 3
        return 3 if enabled & sim.model.pads_out else 0

    sim = Sim(pads=wire, spi=True)
    programs = assemble(source)
    driver.listen(sim.host, programs, 1, len(frame), reply)
    driver.send(sim.host, programs, 0, frame, response, random.Random(SEED), preamble)
    if contend:
        # Activity after the sender has started its quiet interval.
        busy_until = len(sim.out) + 40 * MHZ
    sim.run(MHZ * (360 + preamble + 273 + 299 * len(frame) + 950))
    if contend:
        assert sim.oe.index(1) >= busy_until + 304 * MHZ
    return sim


def judge(sim):
    return decode(sim.line(0), 40_000_000, "pjdl:data=0:mode=4",
                  "pjdl=frame_init:byte:frame_bytes:frame_wait:sync_loss", channels=1)


def expected(frame, reply=None):
    tokens = frame.hex(" ").split()
    lines = ["FRAME INIT", *tokens]
    if reply is not None:
        lines.extend(["WAIT for sync response", f"{reply:02x}"])
        tokens.extend(["WAIT", f"{reply:02x}"])
    return lines + ["INIT " + " ".join(tokens)]


def level(value, us):
    return bytes([value]) * int(us * MHZ)


PAD = level(1, 65) + level(0, 26)


def encoded(byte):
    return PAD + b"".join(level((byte >> bit) & 1, 26) for bit in range(8))


def check_wire(sim, frame, preamble=1, response=False, reply=None):
    # Check every driven clock, including bit 7 if it runs into the
    # next high pad. Group by output enable, independent of the data.
    driven = []
    clock = 0
    for owner, group in groupby(sim.oe):
        stop = clock + len(list(group))
        if owner:
            data = bytes(bool(out & owner) for out in sim.out[clock:stop])
            driven.append((clock, owner, data))
        clock = stop

    start, owner, body = driven.pop(0)
    assert owner == 1 and start >= 304 * MHZ
    assert body == level(1, preamble) + PAD * 3 + b"".join(map(encoded, frame))
    if not response:
        assert not driven
        return

    end = start + len(body)
    deadline = end + (20 * len(frame) + 5) * MHZ
    pulse = level(1, 6.5)
    first = deadline - (len(frame) * 20 // 16) * 16 * MHZ
    for when in range(first, deadline, 16 * MHZ):
        assert driven.pop(0) == (when, 1, pulse)
        if reply is not None:
            start, owner, body = driven.pop(0)
            assert 0 < start - (when + len(pulse)) <= 5 * MHZ
            assert owner == 2 and body == PAD + encoded(reply)
            break
    assert not driven


def test_frames():
    rng = random.Random(SEED)
    for n in (2, 3, 4):
        frame = rng.randbytes(n)
        sim = exchange(frame, True, 6)
        lines = judge(sim)
        print(frame.hex(), lines)
        assert lines == expected(frame, 6)
        check_wire(sim, frame, response=True, reply=6)
        assert driver.receive(sim.host, n) == frame
        assert driver.get_response(sim.host) == 6


def test_bad_program():
    # Same instruction count and delays. Invert every data bit in the OSR.
    frame = random.Random(SEED).randbytes(2)
    bad = SOURCE.replace("pull [31]\n    nop", "pull [31]\n    mov osr, ~osr")
    sim = exchange(frame, True, 6, bad)
    lines = judge(sim)
    print("fault", frame.hex(), lines)
    assert lines != expected(frame, 6)
    assert lines == expected(bytes(b ^ 255 for b in frame), 6)


def test_plain_frame():
    frame = bytes.fromhex("00 ff 80 55")
    sim = exchange(frame)
    lines = judge(sim)
    print(frame.hex(), lines)
    assert lines == expected(frame)
    check_wire(sim, frame)
    assert driver.receive(sim.host, len(frame)) == frame


def test_carrier_and_long_preamble():
    frame = bytes.fromhex("00 ff 80 55")
    sim = exchange(frame, preamble=130, contend=True)
    check_wire(sim, frame, preamble=130)
    assert driver.receive(sim.host, len(frame)) == frame


def test_timeout():
    frame = bytes.fromhex("80 00 ff")
    sim = exchange(frame, response=True)
    check_wire(sim, frame, response=True)
    assert driver.receive(sim.host, len(frame)) == frame
    assert driver.get_response(sim.host) is None


def test_receiver_rejects_short_pad():
    # Reduce the first byte's high from 65 to 37 us.
    bad = SOURCE.replace("pull [31]", "pull [3]")
    sim = exchange(b"\x00", True, 6, bad)
    with pytest.raises(ValueError, match="sync pad"):
        driver.receive(sim.host, 1, timeout=10)
    assert 2 not in sim.oe
    assert driver.get_response(sim.host) is None
