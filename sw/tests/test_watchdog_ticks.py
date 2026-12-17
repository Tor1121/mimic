"""Exact wait timeouts and the held-out sensor's one millisecond start."""
import importlib.util
from pathlib import Path

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

WAIT = assemble_one("""
.program timeout
    wait 1 pin 0
ready:
    jmp ready
public late:
    jmp late
""")


@pytest.mark.parametrize("ticks", [1, 2, 3, 255, 257, 999, 1001, 4095])
def test_watchdog_takes_the_vector_on_the_requested_tick(ticks):
    chip = Sim()
    chip.host.load_program(WAIT, 2)
    cfg = SMConfig.for_program(WAIT).set_watchdog_ticks(WAIT.public["late"], ticks)
    chip.host.sm_init(2, cfg)
    chip.host.set_enabled(4)
    chip.run(ticks - 1)
    sm = chip.model.sm[2]
    assert sm.pc == 0 and sm.wdt_cnt == ticks - 1
    chip.run(1)
    assert sm.pc == WAIT.public["late"] and sm.wdt_cnt == 0
    assert chip.bus.read(R.INTR) & (1 << 14)


def test_watchdog_full_range_and_switching_back():
    c = SMConfig().set_watchdog_ticks(31, 1 << 24)
    assert c.wdt_limit == 0xFFFFFF
    for n in [0, -1, (1 << 24) + 1]:
        with pytest.raises(ValueError):
            c.set_watchdog_ticks(0, n)
    assert c.set_watchdog(3, 9).extctrl == SMConfig().set_watchdog(3, 9).extctrl


@pytest.mark.parametrize("low_us,exact,answer", [(512, True, False), (999, False, True),
                                                (999, True, False), (1000, True, True), (1001, True, True)])
def test_am230x_start_pulse(low_us, exact, answer):
    """One tick is a microsecond. JMP observes the first low sample,
    leaving 999 waiting ticks to qualify the pulse. The original
    transmitter and its two-word queue are unchanged."""
    path = Path(__file__).resolve().parents[2] / "verif" / "heldout" / "runs" / "am230x" / "driver.py"
    spec = importlib.util.spec_from_file_location("heldout_am230x", path)
    am = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(am)
    chip = Sim()
    chip.pads_in = 1
    prog = am.programs()["am230x_sensor"]
    sensor = am.Am230xSensor(chip.host, 0, prog, 0, 40_000_000)
    if exact:
        addr = R.sm_reg(0, R.SM_EXTCTRL)
        chip.bus.write(R.sm_reg(0, R.SM_WDT_LIMIT), 999 - 1)
        chip.bus.write(addr, chip.bus.read(addr) | (1 << R.EXTCTRL_WDT_EXACT_LSB))
    assert sensor.set_reading([45, 0, 22, 0])
    chip.run(1000)
    start = len(chip.oe)
    chip.pads_in = 0
    chip.run(low_us * 40)
    chip.pads_in = 1
    chip.run(140 * 40)
    # The first response is an 80 us low pulse. A rejected start must
    # leave the reading queued and must never drive the wire.
    assert sum(chip.oe[start:]) == (80 * 40 if answer else 0)
    assert sensor.queued() == int(not answer)
