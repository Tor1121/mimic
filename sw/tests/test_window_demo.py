"""The December 12 board script, with the model at the other end of SPI."""
import hashlib
import pathlib
import shutil
import subprocess
import sys

import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import Host
from mimic.sim import Sim

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import window_demo as demo  # noqa: E402

PICO = 4800                         # 200 microseconds at 24 MHz
QUICK = 16

SOURCE = """
.program reload
    set pins, 0

.program drive
    pull block
    out pins, 3

.program watch
    wait 1 gpio 26
    mov isr, pins
    push block
    wait 0 gpio 26

.program lamp
    wait 1 gpio 26
    set pins, 1
    wait 0 gpio 26
    set pins, 0

.program write_and_ask
    pull block
    mov isr, osr
    pull block
    push block
    mov isr, osr
    push block
    pull block
    mov x, osr
    irq wait 0

.program other
""" + "".join("    set pins, %d\n" % i for i in range(20))


def test_programs():
    for name, made in assemble(SOURCE).items():
        mine = getattr(demo, name.upper())
        assert mine.instructions == made.instructions, name
        assert (mine.wrap_target, mine.wrap) == (made.wrap_target, made.wrap), name


def desk(pause=QUICK, **changes):
    sim = Sim(spi=True, **changes)
    sim.model_bus.trace = None          # no need to keep millions of clocks
    inner = sim.bus.xfer

    def xfer(tx):
        rx = inner(tx)
        sim.run(pause)
        return rx
    sim.bus.xfer = xfer
    return sim


def person(sim, leave=True):
    """Start counting when the lamp program starts. First one low switch
    is wrong, then all five agree, then a high switch goes down."""
    clocks = 0

    def pads():
        nonlocal clocks
        if not sim.model.sm_enable & 1 or sim.model.pin_match != 0xF800A800:
            clocks = 0
        else:
            clocks += 1
        if clocks < 11000:
            return 0b10111 << 11
        if leave and clocks > 24000:
            return 0b00101 << 11
        return 0b10101 << 11
    sim.model_bus.pads = pads


def go(sim, **kw):
    lines = []
    # Use the Pico's plain Host, and a short row of the same wire test.
    ok = demo.run(Host(sim.bus), log=lines.append, n=12, tries=100, **kw)
    return ok, lines


def check_clear(sim):
    for reg in (R.CTRL, R.IRQ, R.STREAM_TX, R.STREAM_RX, R.PAGE_LOAD, R.SYSCFG,
                R.PIN_MATCH, R.DBG_PADOE, R.DBG_PADOUT):
        assert sim.bus.read(reg) == 0, reg
    for sm in range(4):
        assert sim.bus.read(R.sm_reg(sm, R.SM_EXTCTRL)) == R.EXTCTRL_RESET
        assert sim.host.rx_empty(sm) and sim.host.tx_empty(sm)


def test_every_automatic_part_and_the_two_rows():
    sim = desk()
    ok, lines = go(sim)
    assert ok, lines
    assert [line.split(":")[0] for line in lines if line.endswith(": correct")] == [
        "filter", "waits", "match", "writes"]
    for name in ("on", "off"):
        assert "| %s | 0 of 2 | 0 of 2 | 0 of 2 | 0 of 12 |" % name in lines
    assert sim.model.swaps > 200
    check_clear(sim)


@pytest.mark.parametrize("part", ["filter", "waits", "match", "switches", "writes"])
def test_at_a_picos_pace(part):
    sim = desk(PICO)
    if part == "switches":
        person(sim)
    ok, lines = go(sim, parts=(part,))
    assert ok and lines[-1].startswith(part + ":") and lines[-1].endswith(": correct"), lines
    check_clear(sim)


def test_parts_twice_in_different_orders():
    sim = desk()
    person(sim)
    for parts in (("writes", "switches", "match", "waits", "filter"),
                  ("match", "switches", "filter", "waits", "writes")):
        ok, lines = go(sim, parts=parts)
        assert ok, lines
        check_clear(sim)


def test_bad_wire_with_the_filter_off():
    sim = desk()
    read = sim.bus.read

    def noisy(addr):
        value = read(addr)
        if addr == R.ID and sim.model.syscfg & (1 << R.SYSCFG_HOSTFILT_OFF_LSB):
            return value ^ 1
        return value
    sim.bus.read = noisy
    ok, lines = go(sim, parts=("filter",))
    assert not ok and lines[-2].startswith("| off | 2 of 2 |") and "2 wrong" in lines[-1], lines
    check_clear(sim)


def test_before_host_writes_waited():
    sim = desk(waits=False)
    ok, lines = go(sim, parts=("waits",))
    # How many are lost depends on which clock of a swap each write meets.
    assert not ok and "of 200 divider writes" in lines[-1] and "of 20 program words" in lines[-1], lines
    assert not lines[-1].startswith("waits: lost 0 ") and "and 0 of 20" not in lines[-1]
    check_clear(sim)


@pytest.mark.parametrize("mask,message", [(0, "missed 1"), (0xDFFF, "wanted 1, recorded 3")])
def test_comparator_misses_or_counts_too_often(mask, message):
    sim = desk()
    write = sim.bus.write

    def missing_pads(addr, data):
        if addr == R.PIN_MATCH:
            data &= mask << 16 | 0xFFFF
        write(addr, data)
    sim.bus.write = missing_pads
    ok, lines = go(sim, parts=("match",))
    assert not ok and message in lines[-1], lines
    check_clear(sim)


@pytest.mark.parametrize("arrives", [False, True])
def test_switches_do_not_move_far_enough(arrives):
    sim = desk()
    if arrives:
        person(sim, leave=False)
    ok, lines = go(sim, parts=("switches",))
    message = "never went away" if arrives else "never saw 10101"
    assert not ok and message in lines[-1], lines
    check_clear(sim)


def test_before_programs_could_write_at_an_address():
    sim = desk(writes=False)
    ok, lines = go(sim, parts=("writes",))
    assert not ok and "machine 0, address 0" in lines[-1] and "host read" in lines[-1], lines
    check_clear(sim)


def test_wrong_answer_on_the_last_word_of_the_second_machine():
    sim = desk()
    read = sim.bus.read

    def wrong_answer(addr):
        value = read(addr)
        if addr == R.sm_reg(3, R.SM_DBG_X) and sim.model.ptr == 0:
            return value ^ 1
        return value
    sim.bus.read = wrong_answer
    ok, lines = go(sim, parts=("writes",))
    assert not ok and "machine 3, address 1023" in lines[-1] and "program got" in lines[-1], lines
    check_clear(sim)


def test_first_lines_name_the_files(tmp_path, monkeypatch):
    expected = []
    for name in demo.FILES:
        src = SW / ("board" if "/" not in name else "") / name
        dest = tmp_path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src.read_bytes())
        expected.append("sha256 %s %s" % (hashlib.sha256(src.read_bytes()).hexdigest()[:16], name))
    monkeypatch.chdir(tmp_path)
    ok, lines = go(desk(), parts=())
    assert ok and lines[1:] == expected


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_micropython_reads_the_script():
    code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); "
            "import window_demo; print(window_demo.WRITE_AND_ASK.instructions)"
            % (str(SW / "board"), str(SW)))
    result = subprocess.run(["micropython", "-c", code], capture_output=True, text=True, timeout=60)
    assert result.stdout.strip() == str(demo.WRITE_AND_ASK.instructions), result.stdout + result.stderr
