# SPDX-License-Identifier: Apache-2.0
"""Check SDK masked commands, register restoration and every resulting pad edge."""
from itertools import product

import pytest

from mimic import regs as R
from mimic.host import Host
from mimic.sim import Sim

import masked_reference
from sdk_masked import pio_sm_set_pins_with_mask, pio_sm_set_pindirs_with_mask


PINS = (2 << 29) | (1 << 26) | (8 << 20) | (5 << 15) | (2 << 10) | (3 << 5) | 2
BASE = (1 << 30) | (2 << 24) | (1 << 12)
SPECIAL = (7 << 19) | (3 << 17)
HELPERS = (pio_sm_set_pins_with_mask, pio_sm_set_pindirs_with_mask)
MEASURED = hasattr(R, "PIO_COMPAT_MEASURED_LSB")
ALT = 0xde if MEASURED else 32


def select(host, options):
    if MEASURED:
        special = bool(options & 64)
        host.pio_compat(outputs=bool(options & 1), mov=special, pad_inputs=special,
                        input_stage=special, ignore_delay=special, measured=special, v0=special)
    else:
        host.pio_compat(outputs=bool(options & 1), immediate=bool(options & 32))


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    return masked_reference.build(tmp_path_factory.mktemp("masked"))


class Bus:
    def __init__(self, sm, pins, mode, sim=None):
        self.sm = sm
        self.sim = sim
        self.pin, self.mode, self.cmd = (R.sm_reg(sm, x)
                                         for x in (R.SM_PINCTRL, R.SM_EXECCTRL, R.SM_INSTR))
        self.words = {self.pin: pins, self.mode: mode}
        self.reads, self.writes, self.trace, self.launches = [], [], [], []
        self.host = Host(self)

    def read(self, addr):
        self.reads.append(addr)
        return self.sim.bus.read(addr) if self.sim else self.words[addr]

    def write(self, addr, value):
        self.writes.append((addr, value))
        if addr == self.cmd:
            self.trace.append((self.words[self.pin], self.words[self.mode], value))
            if self.sim:
                self.launches.append(len(self.sim.out))
        else:
            self.words[addr] = value
        if self.sim:
            self.sim.bus.write(addr, value)


def check_commands(reference, b, dirs, values, mask):
    pins, mode = b.words[b.pin], b.words[b.mode]
    after, trace = reference(b.sm, dirs, values, mask, pins, mode)
    HELPERS[dirs](b.host, b.sm, values, mask)
    assert after == (pins, mode) == (b.words[b.pin], b.words[b.mode])
    assert b.reads == [b.pin, b.mode]
    assert b.trace == trace and len(trace) == mask.bit_count()
    cleared = mode & ~(1 << 17)
    writes = [(b.mode, cleared)]
    for temporary, execctrl, instruction in trace:
        assert execctrl == cleared
        writes.extend(((b.pin, temporary), (b.cmd, instruction)))
    writes.extend(((b.pin, pins), (b.mode, mode)))
    assert b.writes == writes


def test_sdk_commands(reference):
    # Every action pattern on each eight-bit bank. Ignored value bits
    # include both zeros and ones, and are absent from the SDK commands.
    n = 0
    for states in product((None, 0, 1), repeat=8):
        selected = sum((state is not None) << i for i, state in enumerate(states))
        level = sum((state == 1) << i for i, state in enumerate(states))
        for dirs, shift in ((0, 0), (1, 0), (0, 8)):
            mask = selected << shift
            values = (level << shift) | (0x5aa5a55a & ~mask)
            for flags in (0, SPECIAL):
                b = Bus((selected + level) % 4, PINS, BASE | flags)
                check_commands(reference, b, dirs, values, mask)
                n += 1
    for mask in (0xffff, 0xaaaa, 0x5555, 0x8001, 0x01ff, 0xe81c):
        for values in (0, 0xa55a, -1):
            for flags in (0, SPECIAL):
                check_commands(reference, Bus(3, PINS, BASE | flags), 0, values, mask)
                n += 1
    print(n, "native SDK post-write traces including final register state")
    assert n == 39402


def test_guard_and_restore():
    b = Bus(1, PINS, BASE | SPECIAL)
    for helper, mask in zip(HELPERS, (0x10000, 0x100)):
        for bad in (-1, mask):
            with pytest.raises(ValueError):
                helper(b.host, 1, 0, bad)
    with pytest.raises(ValueError):
        HELPERS[0](b.host, 4, 0, 1)
    b.host._enable = 2
    with pytest.raises(RuntimeError, match="stop"):
        HELPERS[0](b.host, 1, 0, 1)
    assert not b.reads and not b.writes
    b.host._enable = 0
    b.words[b.mode] |= 1 << 31
    with pytest.raises(RuntimeError, match="stalled"):
        HELPERS[0](b.host, 1, 0, 1)
    assert not b.writes

    def interrupted(_, instruction):
        raise OSError("interrupted SET")

    b.words[b.mode] &= 0x7fffffff
    b.host.sm_exec = interrupted
    with pytest.raises(OSError, match="interrupted SET"):
        HELPERS[0](b.host, 1, 7, 7)
    assert b.words == {b.pin: PINS, b.mode: BASE | SPECIAL}
    assert b.writes[-2:] == [(b.pin, PINS), (b.mode, BASE | SPECIAL)]


@pytest.mark.parametrize("options", (0, 1, ALT, ALT | 1))
def test_pad_edges(reference, options):
    sim = Sim()
    w, r = sim.bus.write, sim.bus.read
    mode = BASE | (SPECIAL if options & 1 else 0)
    if options:
        select(sim.host, options)
        assert r(R.PIO_COMPAT) == options
    w(R.sm_reg(2, R.SM_PINCTRL), PINS)
    w(R.sm_reg(2, R.SM_EXECCTRL), mode)
    for dirs in (0, 1):
        masks = [(0xab, 0xff), (0x52, 0x5a), (0x42, 0)]
        if not dirs:
            masks.append((0x8063, 0xf303))
        for values, mask in masks:
            expected = [sim.out[-1], sim.oe[-1]]
            before = len(sim.out)
            b = Bus(2, PINS, mode, sim)
            check_commands(reference, b, dirs, values, mask)
            assert len(sim.out) - before == 4 * mask.bit_count() + 11
            selected = [1 << i for i in range(16) if mask >> i & 1]
            effects = {cycle + (0 if options & 32 else 1): bit
                       for cycle, bit in zip(b.launches, selected, strict=True)}
            for t in range(before, len(sim.out)):
                if bit := effects.get(t):
                    expected[dirs] = (expected[dirs] & ~bit) | (values & bit)
                assert (sim.out[t], sim.oe[t]) == tuple(expected), (options, mask, t)
            assert r(b.pin) == PINS and r(b.mode) == mode
            if mask == 0xff:
                waveform = (sim.out, sim.oe)[dirs]
                assert [waveform[t] for t in effects] == [1, 3, 3, 11, 11, 43, 43, 171]


@pytest.mark.parametrize("extra", (False, True))
def test_sticky_lifetime(extra):
    sim = Sim()
    host, w, r = sim.host, sim.bus.write, sim.bus.read
    select(host, ALT | 1 if extra else 1)
    for sm in (0, 1):
        w(R.sm_reg(sm, R.SM_PINCTRL), PINS)
        w(R.sm_reg(sm, R.SM_EXECCTRL), BASE | (SPECIAL if sm else 0))

    for dirs in (0, 1):
        dbg = R.DBG_PADOE if dirs else R.DBG_PADOUT

        def drive(sm, value):
            host.sm_exec(sm, 0xe000 | dirs << 7 | value)
            sim.run(1)

        drive(1, 1)
        drive(0, 0)
        assert r(dbg) & 8
        HELPERS[dirs](host, 1, 1, 1)
        assert r(dbg) & 9 == 9
        drive(0, 0)
        assert r(dbg) & 9 == 1       # old pin 3 claim is gone
        drive(1, 1)
        drive(0, 0)
        assert r(dbg) & 9 == 9       # restored SET map and sticky both work


def test_original_grouping():
    # Keep this a separate negative control. Both helpers reach AB,
    # but the legacy path jumps straight from zero to 0B.
    sim = Sim()
    select(sim.host, ALT | 1)
    sim.bus.write(R.sm_reg(2, R.SM_PINCTRL), PINS)
    sim.bus.write(R.sm_reg(2, R.SM_EXECCTRL), BASE | SPECIAL)
    for dirs in (0, 1):
        b = Bus(2, PINS, BASE | SPECIAL, sim)
        select(b.host, ALT | 1)
        first = len(sim.out)
        b.host.sm_set_pins(2, 0xab, 0xff, dirs=dirs)
        assert len(sim.out) - first == 19
        assert [ins for _, _, ins in b.trace] == [0xe00b | (dirs << 7), 0xe005 | (dirs << 7)]
        assert [(sim.out, sim.oe)[dirs][t + int(MEASURED)] for t in b.launches] == [11, 171]
