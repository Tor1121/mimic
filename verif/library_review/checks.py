"""Run explicitly with pytest and the recorder from the repository root."""
from pathlib import Path

import pytest

from mimic import asm, isa, regs as R
from mimic.host import SMConfig
from mimic.sim import Sim

SW = Path(__file__).resolve().parents[2] / "sw"
FILES = sorted((SW / "examples").glob("*.pio")) + [SW / "no_host/answer.pio"]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_load_and_start(path):
    s = Sim()
    h = s.host
    for i, prog in enumerate(asm.assemble(path.read_text()).values()):
        sm = i % 4
        h.load_program(prog, sm)
        assert h.read_program(sm, len(prog.instructions)) == prog.instructions
        h.sm_init(sm, SMConfig.for_program(prog))
        h.enable_in_sync(1 << sm)
        s.run(64)  # smoke only, no protocol partner
        h.clear()


def test_in_status():
    s = Sim()
    h = s.host
    h.sm_init(2, SMConfig().set_mov_status(False, 1).set_in_shift(False, False, 32))
    word, = asm.assemble_one(".program check\nin status, 1").instructions
    assert word == 0x40a1
    h.sm_exec(2, word)
    s.run(2)
    assert h.bus.read(R.sm_reg(2, R.SM_DBG_ISR)) == 1


@pytest.mark.parametrize("sm", range(4))
@pytest.mark.parametrize("other", [False, True])
def test_interrupted(sm, other):
    s = Sim()
    h = s.host
    h.load_program(asm.assemble_one("""
.program first
set x, 19
set y, 23
pull
in osr, 5
set pins, 1
irq 6
wait 1 gpio 0
set x, 0
"""), sm)
    h.coder_config(pair=2)
    h.sm_init(sm, SMConfig().set_set_pins(3, 1).set_coder().set_watchdog_ticks(7, 100))
    h.sm_set_pindirs(sm, 8, 8)
    h.put(sm, 0x13579bdf)
    h.put(sm, 7)
    h.enable_in_sync(1 << sm)
    s.run(12)
    assert h.bus.read(R.IRQ) == 64
    assert h.bus.read(R.DBG_PADOUT) == 8
    assert h.tx_level(sm) == 1
    h.clear()
    for reg in (R.CTRL, R.CODER_CTRL, R.FLEVEL, R.FDEBUG, R.IRQ, R.DBG_PADOUT, R.DBG_PADOE):
        assert h.bus.read(reg) == 0
    for reg, expected in ((R.SM_DBG_X, 19), (R.SM_DBG_Y, 23), (R.SM_DBG_OSR, 0x13579bdf),
                          (R.SM_DBG_ISR, 0), (R.SM_DBG_STATE, 32 << 8)):
        assert h.bus.read(R.sm_reg(sm, reg)) == expected
    target = (sm + other) % 4
    h.load_program(asm.assemble_one(".program new\npull\nout isr, 32\npush"), target)
    h.sm_init(target, SMConfig().set_wrap(0, 2))
    h.set_enabled(1 << target)
    with pytest.raises(TimeoutError):
        h.get_blocking(target, timeout=2)
    h.put_blocking(target, 0x80000001)
    assert h.get_blocking(target, timeout=10) == 0x80000001


@pytest.mark.parametrize("div,raw", [(1, 65536), (1+1/256, 65792), (65535+255/256, 0xffffff00), (65536, 0)])
def test_divider(div, raw):
    h = Sim().host
    h.sm_init(3, SMConfig().set_clkdiv(div))
    assert h.bus.read(R.sm_reg(3, R.SM_CLKDIV)) == raw


@pytest.mark.parametrize("right", [False, True])
@pytest.mark.parametrize("bits", [8, 16, 32])
def test_width(bits, right):
    h = Sim(spi=True).host
    h.sm_init(1, SMConfig().set_host_width(bits).set_out_shift(right, False, 32))
    value = 0x8142a503 & ((1 << bits) - 1)
    h.put(1, value)
    h.sm_exec(1, isa.encode_pull())
    h.sm_exec(1, isa.encode_out(isa.OUT_X, 8))
    expected = value & 255 if right else value >> (bits-8)
    assert h.bus.read(R.sm_reg(1, R.SM_DBG_X)) == expected
