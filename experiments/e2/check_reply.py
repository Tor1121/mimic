# SPDX-License-Identifier: Apache-2.0
"""Can a guarded reply and a checked command both finish with a quiet host?"""
import pytest

from check_forward import ACK, DM, DP, DUAL, HALF, PAIR, PROGRAM, RD, TX, arm, expected, stimulus
from mimic import regs
from mimic.sim import Sim

if DUAL:
    from check_image import IMAGE
    from mimic.drivers import e2_command


@pytest.mark.parametrize("offset", [25, 333, 506])
@pytest.mark.parametrize("length", [64, 67, 68, 69, 1518])
def test_gate(offset, length):
    command(offset, length)


@pytest.mark.parametrize("fault", ["eth", "usb", "both"])
def test_reject(fault):
    command(333, 68, fault)


def command(offset, length, fault="clean"):
    frame, payload, wave = stimulus(offset, fault, length)
    events = iter(frame.events)
    event = next(events)
    start = None
    tick = level = 0

    def line():
        nonlocal event, tick, level
        if start is None:
            return 0
        while event and event[0] <= tick*HALF:
            _, level = event
            event = next(events, None)
        tick += 1
        return level << RD

    def pads():
        i = len(sim.oe)-start-offset if start is not None else -1
        return line() | (wave[i] if 0 <= i < len(wave) else 1 << DP)

    sim = Sim(pads=pads, mid=line)
    h = sim.host
    code = [0x3ac1, *PROGRAM.instructions[1:]]
    assert PROGRAM.instructions[0] == 0x38c1
    if DUAL:
        assert IMAGE["forward"].instructions == code
        assert h.bus.read(regs.CRC_ROUTE) == 0
        e2_command.arm(h, IMAGE)
        assert h.bus.read(regs.CRC_ROUTE) == 4
    else:
        # Keep E1's receiver attached to its only available CRC. Install the
        # same guarded forward program while it is parked ahead of any data.
        eth = arm(h, exact=True)
        h.set_enabled(8, False)
        h.load_program(code, 3, offset=0)
        h.set_enabled(8)
    sim.run(24)
    start = len(sim.oe)
    step = sim.model_bus._step

    def silent(bus):
        assert bus is None
        return step(bus)

    sim.model_bus._step = silent
    length_clocks = frame.rx_end + 6000
    sim.run(length_clocks)
    sim.model_bus._step = step
    assert tick == 2*length_clocks and not event
    drive = [(i, v >> DM & 3) for i, (v, e) in enumerate(zip(sim.out[start:], sim.oe[start:])) if e]
    assert all(e in (0, PAIR) for e in sim.oe[start:])
    serial = sim.wave(TX)[start:]
    start = None
    reference = list(enumerate([2] + [v for v in ACK for _ in range(4)], offset+len(wave)+5))
    if drive:
        assert drive == reference and drive[1][1] == 1
        assert drive[1][0] - (offset+len(wave)-4) == 10
    valid = length == 68 and fault in ("clean", "usb")
    if DUAL:
        assert bool(drive) == (fault in ("clean", "eth"))
        got = e2_command.accepted_frame(h)
        assert got == (frame.rx if valid else None)
        accepted = got is not None
    else:
        raw, good = eth.poll_raw()
        assert raw == frame.rx[:68]
        accepted = good and length == 68
        if length == 68 and fault == "clean":
            assert bool(drive) == (offset < 114) and accepted == (offset >= 114)
    if DUAL and valid and fault == "clean":
        assert serial.index(0) == 2966
        full = [1]*length_clocks
        for i, byte in enumerate(payload):
            at = 2966 + i*81 + 2*(i//4)
            full[at:at+80] = expected([byte])
        assert serial == full and h.tx_level(3) == h.rx_level(2) == 0
    else:
        assert all(serial)
    print("GATE", offset, length, fault, length_clocks, int(accepted), len(drive), int(not all(serial)))
