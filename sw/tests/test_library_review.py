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
