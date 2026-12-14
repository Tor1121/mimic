"""The frozen Z80 bus against an addressed read/write store, plus all addresses."""
import importlib.util
from pathlib import Path
import random

import pytest

from mimic.drivers.z80_ram import Z80Ram
from mimic.sim import Sim


def _bus():
    p = Path(__file__).resolve().parents[2] / "verif" / "heldout" / "runs2" / "z80" / "driver.py"
    spec = importlib.util.spec_from_file_location("z80_source", p)
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver.Z80Bus


@pytest.mark.parametrize("div", [4, 5, 6, 7, 10])
def test_as_memory_for_an_unmodified_bus(div):
    rng = random.Random(814943 + div)
    memory = bytearray(rng.getrandbits(8) for _ in range(32))
    ram = Sim()
    ram.pads_in = 7 << 8
    target = Z80Ram(ram.host, memory, sm=div % 4)
    ram.run(20)

    def pins():
        c, m = cpu.model, ram.model
        assert not c.pads_oe & m.pads_oe & 255
        if m.pads_oe:
            assert m.pads_oe == 255
            assert any(level & 0x300 == 0 for level in ram.inp[-4:])
        value = c.pads_out
        floating = rng.getrandbits(8) & ~(c.pads_oe | m.pads_oe)
        data = floating | value & c.pads_oe | m.pads_out & m.pads_oe
        # The bus master has pads for A0..2 and two more strobes.
        ram.pads_in = (data | ((value >> 12) & 1) << 8 | ((value >> 14) & 3) << 9
                       | ((value >> 8) & 7) << 11)
        ram.run(1)
        return data

    cpu = Sim(pads=pins)
    bus = _bus()(cpu.host, div=div)
    cpu.run(20)
    cycles = []
    for i in range(8):
        b = rng.getrandbits(8)
        cycles.extend([("mem_wr", i, b), ("fetch", i), ("fetch", i ^ 1),
                       ("io_wr", i, b ^ 255), ("io_rd", i), ("mem_rd", i)])
    for _ in range(100):
        kind = rng.choice(["mem_rd", "mem_wr", "fetch", "fetch", "io_wr", "io_rd"])
        cycles.append((kind, rng.randrange(8), rng.getrandbits(8)))

    got = iter(bus.run(cycles))
    for j, (op, addr, *data) in enumerate(cycles):
        if op == "mem_wr":
            memory[addr] = data[0]
        if op in ("mem_rd", "fetch"):
            assert next(got) == memory[addr], (j, cycles[max(0, j - 2):j + 1])
        if op == "io_rd":
            next(got)
    assert not list(got)
    cpu.run(8 * 8 * div)       # run out the last burst, including any trailing writes
    target.stop()
    assert bytes(v & 255 for v in ram.host.store_read(0, 32)) == memory


def test_all_five_address_lines_and_the_response_time():
    chip = Sim()
    chip.pads_in = 7 << 8
    for wrong in (bytes(31), bytes(33), [256] * 32):
        with pytest.raises(ValueError):
            Z80Ram(chip.host, wrong)
    target = Z80Ram(chip.host, bytes(32))
    chip.run(5)

    def hold(addr, strobes, data, n):
        chip.pads_in = (addr << 11) | (strobes << 8) | data
        chip.run(n)

    expected = [(address * 103 + 17) & 255 for address in range(32)]
    for address, value in enumerate(expected):
        hold(address, 7, 0, 4)
        hold(address, 6, 255 - value, 8)
        hold(address, 2, value, 8)
        hold(address, 7, value, 4)
    assert not any(chip.oe)
    for address in reversed(range(32)):
        hold(address, 7, 0, 4)
        hold(address, 4, 0, 8)
        assert chip.model.pads_out & 255 != expected[address]
        hold(address, 4, 0, 1)
        assert chip.model.pads_oe == 255 and chip.model.pads_out & 255 == expected[address]
        hold(address, 4, 0, 3)
        hold(address, 7, 0, 4)
        assert chip.model.pads_oe == 0
        hold(address, 6, 0, 8)           # refresh
        assert not any(chip.oe[-8:])
        hold(address, 7, 0, 4)
    target.stop()
    assert chip.model.sm_enable == 0
    assert [v & 255 for v in chip.host.store_read(0, 32)] == expected
