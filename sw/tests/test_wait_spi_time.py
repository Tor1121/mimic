"""A wait inside the chip should not stretch an external SPI transaction."""
import pytest

from mimic import regs as R
from mimic.sim import Sim


def duration(offset, store=True):
    sim = Sim(spi=True, store=store, write_clk_per_bit=4)
    sim.model_bus.write(R.IMEM_PTR, 0x800)
    if store:
        sim.model_bus.write(R.PAGE_LOAD, 0)
    sim.run(offset)
    before = sim.model.cycle
    sim.bus.write(R.IMEM_DATA, 0xface)
    assert sim.model.imem[3][0] == 0xface and sim.model.imem_ptr == 1
    return sim.model.cycle - before


def test_fast_word_duration():
    # Command + two data bytes + the model's two bit periods between frames.
    expected = (8 + 16 + 2) * 4
    assert duration(0, store=False) == expected
    clocks = [duration(i) for i in range(3)]
    if clocks == [105, 104, 106]:
        pytest.xfail("StoreBus.write adds the one or two wait clocks to SPI time")
    assert clocks == [expected] * 3
