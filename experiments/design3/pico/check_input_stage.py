# SPDX-License-Identifier: Apache-2.0
"""Additional tests for the revision with PIO_COMPAT.INPUT_STAGE."""
from random import Random

import pytest
from mimic import regs as R
from mimic.host import SMConfig
from mimic.sim import Sim

import check_feedback as feedback
from check_pico import Model
from on_pico import fresh

pytestmark = pytest.mark.skipif(not hasattr(R, "PIO_COMPAT_INPUT_STAGE_LSB"),
                                reason="requires the B2 input stage")


@pytest.mark.parametrize("enabled", [False, True])
def test_feedback(enabled):
    """Repeat all 72 board stimuli with only the input-stage bit varied."""
    port = Model(compatibility=False)
    port.addr[0x38] = R.INPUT_SYNC_BYPASS
    assert port.sim.bus.read(R.PIO_COMPAT) == 0
    port.sim.host.pio_compat(outputs=False, input_stage=enabled)
    assert port.sim.bus.read(R.PIO_COMPAT) == 16 * enabled
    port.sim.bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    fresh(port)
    got = []
    feedback.samples(port, lambda k, v: got.append((k, v)), gpio=2)
    want = feedback.predictions(1 + enabled, 3 + enabled)
    assert got == list(want.items())
    port.sim.host.clear()
    assert port.sim.bus.read(R.PIO_COMPAT) == 0


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("bypass", [False, True])
def test_one_clock_pulse(enabled, bypass):
    """WAIT GPIO, WAIT PIN, JMP PIN and MOV all see the same single tick."""
    sim = Sim()
    host = sim.host
    host.pio_compat(outputs=False, input_stage=enabled)
    sim.bus.write(R.INPUT_SYNC_BYPASS, 8 * bypass)
    # The first two machines wait. SM2 retries JMP PIN at its wrap.
    for sm, op in enumerate((0x2083, 0x20a1, 0x00c1)):
        host.load_program([op, 0xe001, 2], sm=sm)
        cfg = SMConfig().set_set_pins(sm, 1).set_jmp_pin(3).set_in_pins(2)
        if sm == 2:
            cfg.set_wrap(0, 0)
        host.sm_init(sm, cfg)
    host.load_program([0xa000], sm=3)
    host.sm_init(3, SMConfig().set_in_pins(3).set_out_pins(3, 1).set_wrap(0, 0))
    host.enable_in_sync(15)
    sim.run(8)
    assert sim.out[-8:] == [0] * 8
    start = len(sim.out)
    sim.pads_in = 8
    sim.run(1)
    sim.pads_in = 0
    sim.run(7)
    first = (0 if bypass else 2) + enabled
    assert sim.out[start:] == [0] * first + [8] + [7] * (7 - first)


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("bypass", [False, True])
@pytest.mark.parametrize("restart", [False, True])
def test_edge_sync(enabled, bypass, restart):
    """A delayed edge affects the divider. A simultaneous restart still wins."""
    sim = Sim()
    host = sim.host
    host.pio_compat(outputs=False, input_stage=enabled)
    sim.bus.write(R.INPUT_SYNC_BYPASS, 32 * bypass)
    cfg = SMConfig().set_set_pins(0, 1).set_in_pins(5).set_clkdiv(12).set_edgesync()
    host.load_program([0xe000, 0xe001, 2], sm=0)
    host.sm_init(0, cfg)
    host.enable_in_sync(1)
    start = len(sim.out)
    sim.run(2)
    sim.pads_in = 32
    latency = (0 if bypass else 2) + enabled
    sim.run(latency)
    if restart:
        host.clkdiv_restart(1)
    sim.run(14 - latency - restart)
    first = 2 + latency + (1 if restart else 6)
    assert sim.out[start:] == [0] * first + [1] * (16 - first)


def test_changing_inputs():
    """Four machines return each observed nibble on every clock.

    Build an expected timeline from the original external stimulus and
    architectural write latency, with no access to internal SM state.
    """
    bits = Random(0xd30004)
    source = [bits.getrandbits(16) for _ in range(4096)]
    incoming = iter(source)
    sim = Sim(pads=lambda: next(incoming))
    bus, host = sim.bus, sim.host
    host.load_program([0xa000])  # MOV PINS, PINS
    for sm in range(4):
        cfg = SMConfig().set_in_pins(sm * 4).set_out_pins(sm * 4, 4).set_wrap(0, 0)
        host.sm_init(sm, cfg)
    host.enable_in_sync(15)
    start = len(sim.out)
    writes, reads = {}, {}

    def write(reg, value):
        tick = len(sim.out)
        bus.write(reg, value)
        delay = 1 if reg in (R.PIO_COMPAT, R.IRQ, R.IRQ_FORCE) else 2
        assert len(sim.out) == tick + (1 if delay == 1 else 3)
        writes[tick + delay] = (reg, value)

    def read():
        tick = len(sim.out)
        reads[tick] = bus.read(R.PINS)

    write(R.PIN_MATCH, 0x00030001)
    write(R.PIN_MATCH_B, 0xc0004000)
    write(R.CODER_CTRL, (1 << R.CODER_PAIR_EN_LSB) | (6 << R.CODER_PAIR_LSB))
    # Exercise each bit alone, its complement and several mixed masks.
    masks = [0, 0xffff, 0xaaaa, 0x5555]
    for bit in range(16):
        masks.extend((1 << bit, 0xffff ^ (1 << bit)))
    for n, mask in enumerate(masks):
        write(R.PIO_COMPAT, (16 if n & 1 else 0) | 7)
        write(R.INPUT_SYNC_BYPASS, mask)
        read()
        write(R.PAD_IN_INV, ((mask << 3) | (mask >> 13)) & 0xffff)
        read()
        write(R.IRQ_FORCE, 1 << (n % 8))
        for mode in (0, 16, 24, 8, 16, 0):
            write(R.PIO_COMPAT, mode)
            read()
        write(R.IRQ, 255)
        read()
    # Force every pair of comparison results under each visibility mode.
    write(R.PAD_IN_INV, 0)
    for level in (0, 1, 0x4000, 0x4001):
        begin = len(sim.out)
        source[begin:begin + 16] = [level] * 16
        sim.run(8)
        for mode in (0, 8, 16, 24):
            write(R.PIO_COMPAT, mode)
            read()
    assert sim.inp == source[:len(sim.out)]

    bypass = invert = mode = irq = pair = match = match_b = virtual = 0
    raw = [0, 0]
    history = [0]
    states = set()
    for tick, pad in enumerate(sim.inp):
        if tick in writes:
            reg, value = writes[tick]
            if reg == R.INPUT_SYNC_BYPASS:
                bypass = value
            elif reg == R.PAD_IN_INV:
                invert = value
            elif reg == R.PIO_COMPAT:
                mode = value
            elif reg == R.IRQ:
                irq &= ~value
            elif reg == R.IRQ_FORCE:
                irq |= value
            elif reg == R.CODER_CTRL:
                pair = 0xc0
            elif reg == R.PIN_MATCH:
                match = value
            elif reg == R.PIN_MATCH_B:
                match_b = value
            else:
                raise AssertionError(reg)
        raw.append(pad ^ invert)
        history.append((raw[-1] & bypass) | (raw[-3] & ~bypass))
        physical = history[-2] if mode & 16 else history[-1]
        if tick >= start:
            assert sim.out[tick] == physical, (tick, mode, bypass, pad)
        if tick in reads:
            high = virtual | (irq << 16) | (int(bool(physical & pair)) << 27)
            want = physical | (0 if mode & 8 else high)
            # CRC output bits are outside this probe. They too must read
            # zero when the pad-only option is on.
            mask = 0xffffffff if mode & 8 else 0xfcffffff
            assert reads[tick] & mask == want, (tick, mode, bypass)
            states.add((mode & 24, bool(virtual & 1 << 26), bool(virtual & 1 << 30)))
        virtual = 0
        for cfg, bit in ((match, 26), (match_b, 30)):
            if cfg and not (physical ^ cfg) & (cfg >> 16):
                virtual |= 1 << bit
    assert len(reads) == 340
    assert len(states) == 16
