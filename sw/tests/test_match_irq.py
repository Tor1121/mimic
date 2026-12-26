"""A stopped clock hides a complete CS pulse from a level-only observer."""
import pytest

from mimic import regs as R
from util import Bench, example, start

MATCH_IRQ = 0x6C


@pytest.mark.parametrize("gap", [1, 2, 4, 8])
def test_spi_reframe(gap):
    b = Bench()
    b.host.pin_match({2: 1})
    b.bus.write(MATCH_IRQ, 1)
    start(b, example("spi_reframe"), in_pins=(0,), in_shift=(False, True, 8),
          jmp_pin=(16,))

    def send(bits):
        for bit in bits:
            for sck in (0, 2):
                b.pads_in = int(bit) | sck
                b.run(8)
        b.pads_in = 0
        b.run(8)

    send("101")
    b.pads_in = 4
    b.run(gap)
    send("0011100111000011")
    assert not b.host.rx_empty(0)
    assert b.host.get(0) == 0x39
    assert not b.host.rx_empty(0)
    assert b.host.get(0) == 0xC3
    assert b.host.rx_empty(0)
    assert b.bus.read(R.IRQ) == 0
