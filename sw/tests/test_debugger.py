"""Debug through the register port. The replay sees every read and pin change."""
from itertools import groupby

import pytest

from mimic import isa, regs as R
from mimic.asm import assemble_one
from mimic.debugger import Debugger
from mimic.host import SMConfig
from mimic.sim import Sim


PROGRAM = assemble_one("""
.program echo
    set pindirs, 3
    pull block
    set x, 2
again:
    out pins, 2 [1]
    in pins, 2
    jmp x-- again
    mov y, osr
    push block
    wait 1 gpio 31
""")


def setup_echo(spi):
    sim = Sim(spi=spi)
    h = sim.host
    h.bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    cfg = SMConfig.for_program(PROGRAM).set_clkdiv(3).set_set_pins(0, 2)
    cfg.set_out_pins(0, 2).set_in_shift(False, False, 32)
    h.load_program(PROGRAM, 2)
    h.sm_init(2, cfg)
    h.put(2, 0xe7)
    return sim, Debugger(h, 2)


@pytest.mark.parametrize("spi", [False, True])
def test_step_to_end_matches_free_run(spi):
    def run(stepped):
        sim, d = setup_echo(spi)
        if stepped:
            for pc in [1, 2, 3, 4, 5, 3, 4, 5, 3, 4, 5, 6, 7, 8]:
                state = d.step()
                assert state["pc"] == pc and not state["enabled"]
                if pc == 4:
                    assert state["delay"] == 1
        else:
            sim.host.set_enabled(1 << 2)
            sim.run(100)
            state = d.halt()
        assert state["pc"] == 8 and state["instr"] == PROGRAM.instructions[8]
        assert (state["tx"], state["rx"]) == (0, 1)
        assert (state["x"], state["y"], state["isr"], state["osr"]) == (0xffffffff, 3, 0, 3)
        assert (state["isr_count"], state["osr_count"]) == (0, 6)
        assert (state["padout"], state["padoe"], state["pins"] & 3) == (2, 3, 2)
        # Compare every transition, dropping only the number of clocks between them.
        pins = [k for k, _ in groupby(zip(sim.out, sim.oe))]
        return pins, sim.host.get(2)

    assert run(True) == run(False) == ([(0, 0), (0, 3), (3, 3), (1, 3), (2, 3)], 0x36)


@pytest.mark.parametrize("spi", [False, True])
def test_break_before_push_then_step_original_once(spi):
    sim, d = setup_echo(spi)
    h = sim.host
    h.load_program([isa.NOP], 1, offset=7)
    saved = h.bus.read(R.IMEM_PTR)
    state = d.run_until(7)
    assert not state["enabled"] and state["pc"] == 7
    assert state["asm"] == "push block" and state["instr"] == PROGRAM.instructions[7]
    assert (state["isr"], state["isr_count"], state["rx"]) == (0x36, 6, 0)
    assert h.bus.read(R.IMEM_PTR) == saved
    assert h.read_program(1, 1, 7) == [isa.NOP]
    assert d.step()["rx"] == d.snapshot()["rx"] == 1
    d.resume()
    sim.run(20)
    assert d.halt()["pc"] == 8
    assert h.get(2) == 0x36


def test_break_timeout_restores_code_and_does_not_stop_a_neighbour():
    sim, d = setup_echo(False)
    h = sim.host
    h.load_program([isa.encode_jmp(0, 0)], 0)
    h.bus.write(R.CTRL, 1)  # attach to a machine already running outside Host
    d.step()
    with pytest.raises(TimeoutError):
        d.run_until(0, timeout=100)
    assert h.bus.read(R.CTRL) == 1
    assert d.snapshot()["pc"] == 8
    assert h.read_program(2, len(PROGRAM.instructions)) == list(PROGRAM.instructions)
    h.set_enabled(2)
    assert h.bus.read(R.CTRL) == 3


def test_wrap_and_self_branch_are_one_instruction_each():
    h = Sim().host
    h.load_program([isa.encode_set(isa.SET_X, 1), isa.encode_jmp(isa.JMP_X_DEC, 31)], 0, 30)
    h.sm_init(0, SMConfig().set_wrap(30, 31), initial_pc=30)
    d = Debugger(h, 0)
    assert d.step()["x"] == 1
    assert d.step()["pc"] == 31
    assert d.step()["pc"] == 30


def test_pending_exec_is_a_separate_step_and_can_write_pc():
    h = Sim().host
    h.load_program([isa.encode_pull(), isa.encode_out(isa.OUT_EXEC, 16), isa.NOP], 0)
    h.sm_init(0, SMConfig())
    h.put(0, isa.encode_jmp(0, 9))
    d = Debugger(h, 0)
    d.step()
    s = d.step()
    assert s["exec_valid"] and s["pc"] == 2 and s["asm"] == "jmp 9"
    with pytest.raises(RuntimeError):
        d.run_until(2)
    assert d.step()["pc"] == 9


def test_helper_jump_neither_drives_side_set_nor_prefetches_tx():
    sim = Sim()
    h = sim.host
    cfg = SMConfig().set_sideset(1).set_out_shift(True, True, 32)
    h.load_program([isa.encode_jmp(isa.JMP_NOT_OSRE, 7, ds=16)], 0)
    h.sm_init(0, cfg)
    h.sm_set_pins(0, 1, 1)
    h.put(0, 123)
    d = Debugger(h, 0)
    start = len(sim.out)
    state = d.step()
    assert state["pc"] == 1 and state["osr"] == 123
    assert all(sim.out[start:])
    for reg, value in [(R.SM_PINCTRL, cfg.pinctrl), (R.SM_SHIFTCTRL, cfg.shiftctrl)]:
        assert h.bus.read(R.sm_reg(0, reg)) == value


def test_blocked_step_is_bounded_and_never_overwritten():
    h = Sim().host
    h.load_program([isa.encode_pull(), isa.encode_mov(isa.MOVD_X, 0, isa.SRC_OSR)], 0)
    h.sm_init(0, SMConfig())
    d = Debugger(h, 0)
    with pytest.raises(TimeoutError):
        d.step(timeout=4)
    s = d.snapshot()
    assert s["forced"] and s["exec_valid"] and s["asm"] == "pull block"
    with pytest.raises(RuntimeError):
        d.step()
    h.put(0, 42)
    assert not d.snapshot()["forced"]
    assert d.step()["x"] == 42


@pytest.mark.parametrize("cfg", [SMConfig().set_sideset(1), SMConfig().set_watchdog_ticks(3, 1)])
def test_unsafe_wait_rejected_before_patching(cfg):
    h = Sim().host
    h.load_program([isa.NOP, isa.NOP], 1)
    h.sm_init(1, cfg)
    d = Debugger(h, 1)
    with pytest.raises(RuntimeError):
        d.run_until(1)
    assert d.snapshot()["pc"] == 0
    assert h.read_program(1, 2) == [isa.NOP, isa.NOP]


def test_bad_arguments_and_running_step_do_not_touch_code():
    sim, d = setup_echo(False)
    for sm in (-1, 4):
        with pytest.raises(ValueError):
            Debugger(sim.host, sm)
    for addr in (-1, 32):
        with pytest.raises(ValueError):
            d.run_until(addr)
    d.resume()
    with pytest.raises(RuntimeError):
        d.step()
    assert d.snapshot()["enabled"]


def test_pending_jump_past_breakpoint_is_not_a_hit():
    h = Sim().host
    h.load_program([isa.encode_pull(), isa.encode_out(isa.OUT_EXEC, 16), isa.NOP,
                    isa.encode_jmp(0, 3)], 0)
    h.sm_init(0, SMConfig())
    h.put(0, isa.encode_jmp(0, 3))
    d = Debugger(h)
    # PC briefly reads 2 while the OUT-supplied jump is still pending.
    with pytest.raises(TimeoutError):
        d.run_until(2, timeout=20)
    assert d.snapshot()["pc"] == 3
    assert h.read_program(0, 1, 2) == [isa.NOP]


def test_breakpoint_interrupted_during_poll_restores_word_and_pointer(monkeypatch):
    sim, d = setup_echo(False)
    bus = sim.bus
    read, write = bus.read, bus.write
    saved = read(R.IMEM_PTR)
    words = []

    def record(addr, data):
        if addr == R.IMEM_DATA:
            words.append(data)
        write(addr, data)

    def interrupt(addr):
        if addr == R.sm_reg(2, R.SM_ADDR) and len(words) == 1:
            raise KeyboardInterrupt
        return read(addr)

    monkeypatch.setattr(bus, "write", record)
    monkeypatch.setattr(bus, "read", interrupt)
    with pytest.raises(KeyboardInterrupt):
        d.run_until(7)
    assert words == [isa.encode_wait(1, isa.WAIT_GPIO, 31), PROGRAM.instructions[7]]
    assert read(R.CTRL) == 0 and read(R.IMEM_PTR) == saved
    assert sim.host.read_program(2, 1, 7) == [PROGRAM.instructions[7]]


def test_halted_irq_wait_must_finish_without_raising_the_flag_again():
    sim = Sim()
    h = sim.host
    h.load_program([isa.encode_irq(False, True, 3), isa.encode_jmp(0, 1)], 0)
    h.sm_init(0, SMConfig())
    d = Debugger(h)
    d.resume()
    sim.run(5)
    assert d.halt()["phase"]
    h.bus.write(R.IRQ, 8)
    with pytest.raises(RuntimeError):
        d.step()
    with pytest.raises(RuntimeError):
        d.run_until(1)
    d.resume()
    sim.run(5)
    assert d.halt()["pc"] == 1 and h.bus.read(R.IRQ) == 0
