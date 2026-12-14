"""Instruction boundaries and operands from docs/isa.md."""

import pytest

from mimic import isa, regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.model import Mimic
from mimic.store import MimicStore, StoreBus


def machine(source, config=None, index=0):
    """Start just before the first tick, without any host setup clocks.

    The program, the settings and the enable are put into the model past
    the host's bus, and several tests then set a register by hand as well.
    The replay on the Verilog (verif/replay) can only repeat what went
    over the bus, so the model says of itself that it was set by hand and
    is left out there. That the Verilog does the same inside is the
    random comparison's question (verif/lockstep), and for two of these
    cases verif/lockstep/test_isa_encodings.py asks it directly."""
    m = Mimic()
    m.set_by_hand = True
    words = assemble_one(".program t\n" + source).instructions
    m.imem[index][:len(words)] = words
    sm = m.sm[index]
    if config:
        sm.execctrl = config.execctrl
        sm.shiftctrl = config.shiftctrl
        sm.pinctrl = config.pinctrl
        sm.extctrl = config.extctrl
    m.sm_enable = 1 << index
    m.sync_bypass = 0xFFFF
    return m, sm


@pytest.mark.parametrize("offset", range(4))
def test_wait_jmppin_offset(offset):
    m, sm = machine(f"wait 1 jmppin + {offset}", SMConfig().set_jmp_pin(6))
    pin = 1 << (6 + offset)
    m.step(0xFFFF ^ pin)
    assert sm.pc == 0
    m.step(pin)
    assert sm.pc == 1


def test_in_status_and_isr():
    cfg = SMConfig().set_mov_status(False, 1).set_in_shift(False, False, 32)
    m, sm = machine("in status, 4\nin status, 4\nin isr, 8", cfg)
    m.step()
    assert sm.isr == 15  # TX level below 1
    m.fifo[0].tx.append(42)
    m.step()
    assert sm.isr == 0xF0
    m.step()
    assert (sm.isr, sm.isr_cnt) == (0xF0F0, 16)


def test_push_iffull_checks_the_threshold():
    cfg = SMConfig().set_in_shift(False, False, 8)
    m, sm = machine("in pins, 4\npush iffull\nin pins, 4\npush iffull", cfg)
    m.step(10)
    m.step()
    assert (sm.pc, sm.isr, sm.isr_cnt) == (2, 10, 4)
    assert m.fifo[0].rx_empty
    m.step(11)
    m.step()
    assert list(m.fifo[0].rx) == [0xAB]
    assert (sm.isr, sm.isr_cnt) == (0, 0)


def test_irq_wait_sets_once_and_waits_for_clear():
    m, sm = machine("irq wait 3")
    m.step()
    assert (sm.pc, m.irq) == (0, 8)
    m.step()
    assert (sm.pc, m.irq) == (0, 8)
    m.write(R.IRQ, 8)
    m.step()
    assert (sm.pc, m.irq) == (1, 0)


def test_relative_irq_wraps_within_its_group():
    m, _ = machine("irq 7 rel", index=2)
    m.step()
    assert m.irq == 1 << 5


def test_out_holds_a_bit_for_seven_ticks():
    cfg = SMConfig().set_out_pins(0, 1)
    m, sm = machine("out pins, 1 [6]\nout pins, 1", cfg)
    sm.osr, sm.osr_cnt = 1, 0
    for remaining in range(6, -1, -1):
        m.step()
        assert (m.pads_out, sm.delay, sm.pc) == (1, remaining, 1)
    m.step()
    assert m.pads_out == 0


def test_autopull_during_delay():
    m, sm = machine("nop [2]", SMConfig().set_out_shift(True, True, 32))
    m.step()
    m.fifo[0].tx.append(0xABC)
    m.step()
    assert (sm.pc, sm.delay, sm.osr, sm.osr_cnt) == (1, 1, 0xABC, 0)
    assert m.fifo[0].tx_empty


def test_out_waits_one_tick_even_with_data_ready():
    m, sm = machine("out x, 8", SMConfig().set_out_shift(True, True, 32))
    m.fifo[0].tx.append(0xABCD)
    m.step()
    assert (sm.pc, sm.x, sm.osr, sm.osr_cnt) == (0, 0, 0xABCD, 0)
    m.step()
    assert (sm.pc, sm.x, sm.osr, sm.osr_cnt) == (1, 0xCD, 0xAB, 8)


def test_refill_on_the_tick_that_crosses_a_short_threshold():
    m, sm = machine("nop\nout x, 12", SMConfig().set_out_shift(True, True, 10))
    m.fifo[0].tx.extend([0xABCD, 0x1234])
    m.step()
    m.step()
    assert (sm.x, sm.osr, sm.osr_cnt) == (0xBCD, 0x1234, 0)
    assert m.fifo[0].tx_empty


def test_side_set_selects_a_store_page():
    m = MimicStore()
    bus = StoreBus(m)
    bus.write(R.sm_reg(0, R.SM_EXTCTRL), 1 << R.EXTCTRL_PAGES_LSB)
    cfg = SMConfig().set_sideset(5).set_sideset_pins(27)
    bus.write(R.sm_reg(0, R.SM_PINCTRL), cfg.pinctrl)
    m.imem[0][0] = isa.NOP | (21 << 8)  # nop side 21
    bus.write(R.CTRL, 1)
    m.step()
    assert m.pg_busy and m.pg_page == 21


def test_debug_reads_of_shift_registers():
    m, _ = machine("mov isr, !null\nset y, 13\nmov osr, y")
    for _ in range(3):
        m.step()
    m.sm_enable = 0
    assert m.read(R.sm_reg(0, R.SM_DBG_ISR)) == 0xFFFFFFFF
    assert m.read(R.sm_reg(0, R.SM_DBG_OSR)) == 13


def test_unimplemented_execctrl_fields_read_zero():
    m = Mimic()
    addr = R.sm_reg(0, R.SM_EXECCTRL)
    unused = ((1 << R.EXECCTRL_OUT_STICKY_LSB) | (1 << R.EXECCTRL_INLINE_OUT_EN_LSB)
              | (31 << R.EXECCTRL_OUT_EN_SEL_LSB))
    m.write(addr, unused | R.EXECCTRL_RESET)
    assert m.read(addr) == R.EXECCTRL_RESET


@pytest.mark.parametrize("word", [
    0x8018, 0x8098,  # RP2350 MOV RXFIFO[0], ISR and MOV OSR, RXFIFO[0]
    0x8001, 0x8081,  # reserved PUSH and PULL
    0xC080, 0xE061,  # reserved IRQ and SET
])
def test_no_op_takes_one_tick(word):
    m, sm = machine(f".word {word}\nset y, 9")
    sm.x, sm.isr, sm.osr = 7, 11, 13
    m.fifo[0].tx.append(42)
    m.step()
    assert (sm.pc, sm.delay, sm.x, sm.y, sm.isr, sm.osr) == (1, 0, 7, 0, 11, 13)
    assert m.irq == 0 and m.fifo[0].rx_empty and list(m.fifo[0].tx) == [42]
    m.step()
    assert sm.y == 9


def test_autopush_preserves_the_partial_count_on_each_retry():
    m, sm = machine("in pins, 4\nin pins, 4", SMConfig().set_in_shift(False, True, 8))
    m.fifo[0].rx.extend(range(4))
    m.step(10)
    for level in (1, 2, 3):
        m.step(level)
        assert (sm.pc, sm.isr, sm.isr_cnt) == (1, 10, 4)
    m.fifo[0].rx.popleft()
    m.step(11)
    assert list(m.fifo[0].rx) == [1, 2, 3, 0xAB]


def test_nonblocking_overflow_clears_nonzero_data():
    m, sm = machine("in pins, 8\npush noblock")
    m.fifo[0].rx.extend(range(4))
    m.step(0xAB)
    assert sm.isr != 0
    m.step()
    assert (sm.pc, sm.isr, sm.isr_cnt) == (2, 0, 0)
    assert list(m.fifo[0].rx) == list(range(4))
    assert m.fdebug & (1 << R.FDEBUG_RXSTALL_LSB)


@pytest.mark.parametrize("outer", ["mov exec, x", "out exec, 16"])
def test_exec_uses_only_the_inner_delay(outer):
    m, sm = machine(f"{outer} [5]\nset y, 3")
    sm.x = sm.osr = isa.encode_set(isa.SET_Y, 7, ds=2)
    sm.osr_cnt = 0
    m.step()
    assert (sm.pc, sm.delay, sm.y) == (1, 0, 0)
    m.step()
    assert (sm.pc, sm.delay, sm.y) == (1, 2, 7)
    for remaining in (1, 0):
        m.step()
        assert (sm.delay, sm.y) == (remaining, 7)
    m.step()
    assert sm.y == 3


def test_host_instruction_keeps_delay_until_enabled_ticks():
    m = Mimic()
    sm = m.sm[0]
    sm.clkdiv = 3 << 16
    m.write(R.sm_reg(0, R.SM_INSTR), isa.encode_set(isa.SET_X, 7, ds=2))
    assert sm.x == 0 and sm.div_cnt == 2
    m.step()
    assert (sm.x, sm.delay) == (7, 2)
    m.write(R.CTRL, 1)
    for remaining in (1, 1, 1, 0):
        m.step()
        assert (sm.pc, sm.delay) == (0, remaining)


@pytest.mark.parametrize("count", [5, 6, 7])
def test_five_side_set_bits_and_no_delay(count):
    cfg = SMConfig().set_sideset(count).set_sideset_pins(2)
    m, sm = machine(".side_set 5\nset x, 7 side 21", cfg)
    m.step()
    assert (m.pads_out, sm.x, sm.delay) == (21 << 2, 7, 0)


@pytest.mark.parametrize("count", [33, 63])
def test_out_count_clamps_to_32(count):
    # With base 1, the last bit wraps to pad 0.
    m, sm = machine("out pins, 32", SMConfig().set_out_pins(1, count))
    sm.osr, sm.osr_cnt = 1 << 31, 0
    m.step()
    assert m.pads_out == 1


def test_double_join_has_no_room_in_either_fifo():
    m = Mimic()
    both = (1 << R.SHIFTCTRL_FJOIN_TX_LSB) | (1 << R.SHIFTCTRL_FJOIN_RX_LSB)
    m.write(R.sm_reg(0, R.SM_SHIFTCTRL), both)
    f = m.fifo[0]
    assert f.tx_empty and f.tx_full
    assert f.rx_empty and f.rx_full


@pytest.mark.parametrize("ready", [False, True])
def test_watchdog_decides_on_the_tick_after_four_stalls(ready):
    m, sm = machine("wait 1 gpio 0", SMConfig().set_watchdog(9, 2))
    for _ in range(4):
        m.step()
        assert sm.pc == 0
    m.step(int(ready))
    assert sm.pc == (1 if ready else 9)
    assert bool(m.fdebug & (1 << R.FDEBUG_WDT_LSB)) == (not ready)
