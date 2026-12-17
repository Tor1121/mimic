"""Join two chips at their pads. The memory has no host after setup."""
import importlib.util
from pathlib import Path

import pytest

from mimic.drivers.sda2506 import SDA2506, programs
from mimic.sim import Sim


def test_a_write_keeps_zeros_and_an_erase_keeps_the_command():
    path = Path(__file__).resolve().parents[2] / "verif/heldout/runs2/sda2506/driver.py"
    spec = importlib.util.spec_from_file_location("heldout_sda", path)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    image = bytearray(range(128))
    target = Sim()
    target.pads_in = 5 << 5
    device = SDA2506(target.host, image, pin_d=5, sm=3)
    driven = False

    def wires():
        nonlocal driven
        out, oe = (master.out[-1], master.oe[-1]) if master.out else (0, 0)
        # Pull CE and D up, PHI down. A controller drives D for commands.
        levels = (out & oe) | (5 & ~oe)
        low = target.oe[-1] >> 5
        if low:
            assert low == 1 and not (target.out[-1] & 32)
            assert not oe & 1
            driven = True
            levels &= ~1
        target.pads_in = levels << 5
        target.run(1)
        return levels

    master = Sim(pads=wires)
    # Keep the fastest legal pulses. Shorten the 10..20 ms CE-low dwell
    # after the start pulse, as the stand-in has no programming delay.
    ctl = driver.Controller(master.host, t_prog=80e-6)

    def finish():
        for _ in range(32):
            master.run(1000)
            if ctl.idle():
                master.run(300)
                assert not target.oe[-1]
                return
        pytest.fail("controller did not return to idle")

    for addr, data in [(0, 255), (127, 0x95), (85, 0xAA), (42, 0x5A)]:
        ctl.start_read(addr)
        ctl.write(addr, data)
        ctl.start_read(addr)
        finish()
        assert ctl.result() == image[addr]
        image[addr] &= data
        assert ctl.result() == image[addr]

    ctl.erase(42)
    ctl.start_read(42)
    finish()
    image[42] = 255
    assert ctl.result() == image[42]
    # Two programming intervals. Only the first sends an address and data.
    ctl.reprogram(127, 0xE3)
    ctl.start_read(127)
    finish()
    image[127] = 0xE3
    assert ctl.result() == image[127]
    assert driven and target.model.swaps == 14
    device.stop()
    assert device.image() == image


def test_both_pages_are_full():
    progs = programs()
    bus, write = progs["sda_bus"], progs["sda_program"]
    assert len(bus.instructions) == len(write.instructions) == 32
    assert (write.wrap_target, write.wrap) == (9, 31)
    chip = Sim()
    with pytest.raises(ValueError):
        SDA2506(chip.host, pin_d=6)
    with pytest.raises(ValueError):
        SDA2506(chip.host, [256] * 128)
    assert not chip.out
