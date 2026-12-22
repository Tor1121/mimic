# SPDX-License-Identifier: Apache-2.0
"""Clock-edge tests of §3.5.7 and Table 385, using ordinary bus transfers.

Immediate is the only new switch enabled except where stated. Do not
change registers or imem behind the bus. With -p recorder, the public
observations on every cycle must also agree with the compiled chip.
"""
import random

import pytest

from mimic import isa as I, regs as R
from mimic.debugger import Debugger
from mimic.host import SMConfig
from mimic.store import MimicStore, StoreBus, StoreHost

WAIT = I.encode_wait(1, I.WAIT_IRQ, 4)
FLAG = I.encode_irq(0, 0, 4)
PHASE = I.encode_irq(0, 1, 4)
PULL = I.encode_pull()
SET = I.encode_set(I.SET_X, 11)
TARGET = I.encode_set(I.SET_X, 19)
MOV_EXEC = I.encode_mov(I.MOVD_EXEC, I.MOV_OP_NONE, I.SRC_OSR)
OUT_EXEC = I.encode_out(I.OUT_EXEC, 16)
CHILD = 1 << 25
IN_PHASE = 1 << 26
FORCED = 1 << 27


def rig(sm=0, program=(SET, 1), cfg=None, enable=True):
    host = StoreHost(StoreBus(MimicStore()))
    if enable:
        host.pio_compat(outputs=False, immediate=True)
    host.load_program(program, sm)
    host.sm_init(sm, cfg or SMConfig())
    host.bus.idle()
    return host, lambda reg: host.bus.read(R.sm_reg(sm, reg)), lambda word: host.sm_exec(sm, word)


@pytest.mark.parametrize("sm", range(4))
@pytest.mark.parametrize("on", [False, True])
def test_displace_one_fetch(sm, on):
    h, r, issue = rig(sm, enable=on)
    h.enable_in_sync(1 << sm)
    issue(TARGET)
    # First read samples immediately after the write edge. Reading also
    # clocks the machine. The target leaves PC alone.
    assert r(R.SM_DBG_X) == (19 if on else 11)
    assert r(R.SM_DBG_X) == (11 if on else 19)
    assert r(R.SM_ADDR) == 1
    h.set_enabled(1 << sm, False)
    assert bool(r(R.SM_DBG_STATE) >> 31) == on
    assert h.bus.read(R.PIO_COMPAT) == int(on) << 5


@pytest.mark.parametrize("sm", range(4))
def test_all_instruction_classes_divider_stopped(sm):
    h, r, issue = rig(sm, cfg=SMConfig().set_clkdiv_int_frac(65535, 127))
    # Fill all five delay bits on every word. No enable or divider tick.
    def put(word):
        issue(word | 0x1f00)
    put(TARGET)
    assert r(R.SM_DBG_X) == 19
    put(I.encode_mov(I.MOVD_Y, 0, I.SRC_X))
    assert r(R.SM_DBG_Y) == 19
    put(I.encode_in(I.SRC_Y, 32))
    assert r(R.SM_DBG_ISR) == 19
    put(I.encode_push())
    assert h.get(sm) == 19
    h.put(sm, 0x123456d9)
    put(PULL)
    put(I.encode_out(I.OUT_X, 8))
    assert r(R.SM_DBG_X) == 0xd9
    put(FLAG)
    assert h.bus.read(R.IRQ) == 16
    put(WAIT)
    assert h.bus.read(R.IRQ) == 0
    assert r(R.SM_ADDR) == 0
    put(1)
    assert r(R.SM_ADDR) == 1
    assert r(R.SM_INSTR) == 1
    assert r(R.SM_DBG_STATE) & 0x0fff0000 == 0


@pytest.mark.parametrize("stop", ["nop", "restart", "irq", "replace", "release"])
def test_forced_stalls_and_replacement(stop):
    h, r, issue = rig(cfg=SMConfig().set_clkdiv(250))
    issue(WAIT | 0x1f00)
    assert h.sm_exec_stalled(0)
    assert r(R.SM_INSTR) == SET
    assert r(R.SM_ADDR) == 0
    if stop == "restart":
        h.sm_restart(1)
    elif stop == "irq":
        issue(FLAG)  # immediate command wins over retrying WAIT
    elif stop == "replace":
        issue(PULL)
        assert h.sm_exec_stalled(0)
        h.put(0, 0xdeadbeef)
        h.bus.idle()
        assert r(R.SM_DBG_OSR) == 0xdeadbeef
    elif stop == "release":
        h.bus.write(R.IRQ_FORCE, 16)
        h.bus.idle()
    else:
        issue(I.NOP)
    assert not h.sm_exec_stalled(0)
    assert r(R.SM_DBG_STATE) & 0x0fff0000 == 0
    assert h.bus.read(R.IRQ) == (16 if stop == "irq" else 0)
    assert r(R.SM_ADDR) == 0


@pytest.mark.parametrize("parent", [OUT_EXEC, MOV_EXEC])
@pytest.mark.parametrize("kind", ["nop", "branch", "stall", "debug", "resume"])
def test_parent_keeps_its_child_unless_displaced(parent, kind):
    h, r, issue = rig(program=(parent, SET, 2))
    h.put(0, TARGET)
    issue(PULL)
    # Execute parent then the host word. Unlike a disabled machine, this
    # case tests a write on exactly the cycle the child should have run.
    h.enable_in_sync(1)
    h.bus.idle()
    if kind == "stall":
        issue(WAIT)
        assert h.sm_exec_stalled(0)
        assert r(R.SM_INSTR) == SET
        issue(I.NOP)
    elif kind == "branch":
        issue(2)
    elif kind == "debug":
        issue(I.NOP)
        # Park the pending child using a disabled machine in a new run.
        h, r, issue = rig(program=(SET, 1))
        h.put(0, TARGET)
        issue(PULL)
        issue(parent)
        assert r(R.SM_DBG_STATE) & CHILD
        assert r(R.SM_INSTR) == SET
        with pytest.raises(RuntimeError, match="pending EXEC"):
            Debugger(h).step()
        h.pio_compat(outputs=False)
        assert r(R.SM_INSTR) == TARGET
        Debugger(h).step()
        assert r(R.SM_DBG_X) == 19
        return
    elif kind == "resume":
        issue(I.NOP)
        assert r(R.SM_DBG_STATE) & CHILD
        assert r(R.SM_DBG_X) == 19
        assert r(R.SM_DBG_X) == 11
        return
    else:
        issue(I.NOP)
        assert r(R.SM_INSTR) == SET
        assert r(R.SM_ADDR) == 1
        assert r(R.SM_DBG_X) == 11
        return
    assert r(R.SM_DBG_X) == 0
    assert r(R.SM_DBG_X) == (11 if kind == "stall" else 0)
    assert r(R.SM_ADDR) == 2


def test_old_irq_phase_is_local():
    h, r, issue = rig(program=(PHASE, SET, 2))
    h.enable_in_sync(1)
    h.bus.idle()
    issue(I.encode_irq(0, 0, 5))
    assert h.bus.read(R.IRQ) == 48
    assert r(R.SM_DBG_STATE) & IN_PHASE
    h.bus.write(R.IRQ, 16)
    h.bus.idle(2)
    assert r(R.SM_DBG_X) == 11
    assert h.bus.read(R.IRQ) == 32
    issue(PHASE)
    assert h.sm_exec_stalled(0)
    issue(I.encode_irq(0, 0, 6))
    assert not h.sm_exec_stalled(0)
    assert h.bus.read(R.IRQ) == 112


def test_paused_countdown_and_jump():
    h, r, issue = rig(program=(SET | 0x0500, TARGET, 2))
    h.enable_in_sync(1)
    h.bus.idle()
    issue(I.NOP | 0x1f00)
    assert r(R.SM_DBG_STATE) >> 16 & 31 == 5
    h.bus.idle(4)
    assert r(R.SM_DBG_X) == 11
    assert r(R.SM_DBG_X) == 19
    issue(0)
    h.bus.idle()
    issue(1)
    assert r(R.SM_DBG_STATE) >> 16 & 31 == 0
    assert r(R.SM_DBG_X) == 19


@pytest.mark.parametrize("limit", [1, 2, 3, 4, 200])
def test_stalled_instruction_gets_its_own_watchdog(limit):
    h, r, issue = rig(cfg=SMConfig().set_watchdog_ticks(17, limit))
    issue(WAIT)
    if limit > 1:
        h.bus.idle(limit - 2)
        issue(WAIT)
        h.bus.idle(limit - 2)
        assert r(R.SM_ADDR) == 0
    assert r(R.SM_ADDR) == 17
    assert not h.sm_exec_stalled(0)


@pytest.mark.parametrize("fair", [False, True])
@pytest.mark.parametrize("held_write", [False, True])
def test_page_engine_keeps_its_two_clock_jump(fair, held_write):
    h, r, issue = rig()
    h.page_fair(fair)
    h.store_write(0, [TARGET, 1] + [0] * 30)
    issue(1)
    h.page_load(0, 0)
    h.bus.idle(97)
    # No direct injection from the store. Host words while held also
    # take the pre-existing force path, even as the page is finishing.
    if held_write:
        issue(SET)
        assert r(R.SM_DBG_X) == 0
        assert r(R.SM_DBG_X) == 11
        h.bus.idle(2)
    else:
        h.bus.idle(2)
        assert not h.page_busy()
    assert r(R.SM_ADDR) == 0
    assert r(R.SM_INSTR) == TARGET
    h.enable_in_sync(1)
    h.bus.idle()
    assert r(R.SM_DBG_X) == 19


def test_nonblocking_fifo_and_sideset():
    cfg = SMConfig().set_sideset_pins(0).set_sideset(1)
    h, r, issue = rig(cfg=cfg)
    issue(SET | 0x1f00)
    assert h.bus.read(R.DBG_PADOUT) & 1
    issue(I.encode_pull(block=False))
    assert not h.bus.read(R.DBG_PADOUT) & 1
    assert r(R.SM_DBG_OSR) == 11
    for i in range(5):
        issue(I.encode_in(I.SRC_X, 32))
        issue(I.encode_push(block=False))
    assert not h.sm_exec_stalled(0)
    assert h.rx_level(0) == 4


@pytest.mark.parametrize("seed", [119, 503])
def test_successive_commands_and_concurrent_programs(seed):
    # Deterministic differential stress across all opcodes. The independent
    # checks above specify intended results. This one probes model/RTL skew.
    rng = random.Random(seed)
    h, r, issue = rig(program=[I.NOP] * 32)
    h.pio_compat(True, True, True, True, True, True)
    for i in range(4):
        h.load_program([SET, I.NOP, FLAG, I.encode_set(I.SET_Y, i), 0], i)
        h.sm_init(i, SMConfig().set_clkdiv_int_frac(1+i, i*59))
    h.enable_in_sync(15)
    for j in range(4096):
        sm = rng.randrange(4)
        op = rng.randrange(10)
        if op < 5:
            h.sm_exec(sm, rng.randrange(65536))
        elif op == 5:
            h.put(sm, rng.getrandbits(32))
        elif op == 6:
            h.bus.write(R.IRQ_FORCE, rng.randrange(256))
        elif op == 7:
            h.bus.idle()
        else:
            reg = rng.choice([R.SM_INSTR, R.SM_DBG_X, R.SM_DBG_Y, R.SM_DBG_STATE,
                              R.SM_DBG_OSR, R.SM_DBG_ISR, R.SM_ADDR, R.SM_EXECCTRL])
            h.bus.read(R.sm_reg(sm, reg))
    for sm in range(4):
        for reg in range(14):
            h.bus.read(R.sm_reg(sm, reg))
