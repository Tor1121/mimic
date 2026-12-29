"""Public host calls. Replay reads and pad outputs with verif/replay."""
import pytest

from mimic import isa, regs as R
from mimic.host import SMConfig
from mimic.sim import Sim


@pytest.mark.parametrize("spi", [False, True])
def test_clear_after_refused_bank_switch(spi):
    h = Sim(spi=spi).host
    h.store_banks(rx=1)
    h.look_up(3)
    assert h.store_banks() == 4  # RX still owns the upper bank
    h.clear()
    assert h.bus.read(R.STORE_BANK) == 0


def test_clear_during_page_queue():
    sim = Sim()
    h = sim.host
    h.store_banks(host=1, pages=1)
    h.store_write(0, [isa.NOP] * 32)
    for sm in range(4):
        h.page_load(sm, 0)
    h.clear()
    assert h.page_busy() == 0
    assert h.bus.read(R.STORE_BANK) == 0
    h.load_program([0xffff] * 32, 3)
    sim.run(500)
    assert h.read_program(3, 32) == [0xffff] * 32
