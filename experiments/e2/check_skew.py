# SPDX-License-Identifier: Apache-2.0
"""Measure the one-shot job's USB capture window against a fixed chip clock.

Every case requires a valid Ethernet frame, an idle host and clean rejects.
At the fringe, report lost valid commands separately from false releases.
"""
import pytest

from check_forward import ACK, DM, DP, HALF, PAIR, RD, TX, expected, stimulus
from check_image import IMAGE
from mimic.drivers import e2_command
from mimic.sim import Sim


RATES = (-2500, -1500, -1000, -750, -500, -250, -100, 0,
         100, 250, 500, 750, 1000, 1500, 2500)
PHASES = tuple(range(1, 32, 2))
OFFSET = 333
SILENT = 8788


@pytest.mark.parametrize("ppm", RATES)
@pytest.mark.parametrize("damage", [False, True])
@pytest.mark.parametrize("phase", PHASES)
def test_skew(phase, damage, ppm):
    traffic, payload, wave = stimulus(OFFSET, "usb" if damage else "clean")
    symbols = wave[::4]
    assert [v for v in symbols for _ in range(4)] == wave
    events = iter(traffic.events)
    event = next(events)
    active = False
    tick = level = 0

    def sample():
        # ModelBus takes the falling sample before the rising sample.
        # Units are 1/32 of a chip clock. No fractional error accumulates.
        nonlocal tick, level, event
        if not active:
            return 0
        while event and event[0] <= tick * HALF:
            _, level = event
            event = next(events, None)
        elapsed = (tick - 2 * OFFSET) * 16 - phase
        i, remainder = divmod(elapsed * (1_000_000 + ppm), 4 * 32 * 1_000_000)
        assert remainder != 0
        tick += 1
        return level << RD | (symbols[i] if 0 <= i < len(symbols) else 1 << DP)

    sim = Sim(pads=sample, mid=sample)
    e2_command.arm(sim.host, IMAGE)
    sim.run(24)
    start = len(sim.oe)
    step = sim.model_bus._step

    def silent(bus):
        assert bus is None
        return step(bus)

    sim.model_bus._step = silent
    active = True
    sim.run(SILENT)
    active = False
    sim.model_bus._step = step
    assert tick == 2 * SILENT and event is None
    assert all(e in (0, PAIR) for e in sim.oe[start:])
    drive = [(i, v >> DM & 3) for i, (v, e) in enumerate(zip(sim.out[start:], sim.oe[start:])) if e]
    serial = sim.wave(TX)[start:]
    assert e2_command.accepted_frame(sim.host) == traffic.rx
    assert len(serial) == SILENT
    if drive:
        assert not damage
        first = drive[0][0]
        assert drive == list(enumerate([2] + [v for v in ACK for _ in range(4)], first))
        assert ((first - OFFSET)*32 + 16 - phase) * (1_000_000 + ppm) >= len(wave)*32*1_000_000
        sent = serial.index(0)
        assert sent > max(drive[-1][0], traffic.events[-1][0] // (2*HALF))
        reference = [1] * SILENT
        for i, byte in enumerate(payload):
            k = sent + i*81 + 2*(i//4)
            reference[k:k+80] = expected([byte])
        assert serial == reference
        assert sim.host.tx_level(3) == sim.host.rx_level(2) == 0
    else:
        assert all(serial)
        first = sent = -1
    if ppm == 0:
        assert bool(drive) == (not damage)
    print(f"SKEW {phase} {int(damage)} {ppm} {first} {sent}", flush=True)
