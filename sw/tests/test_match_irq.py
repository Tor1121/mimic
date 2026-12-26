"""A stopped clock hides a complete CS pulse from a level-only observer."""
import pytest

from mimic import regs as R
from util import Bench, example, start


@pytest.mark.parametrize("gap", [1, 2, 4, 8])
def test_spi_reframe(gap):
    b = Bench()
    b.host.pin_match({2: 1})
    b.host.match_irq(first=True)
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


@pytest.mark.parametrize("mask", range(4))
@pytest.mark.parametrize("bypass,stage", [(False, False), (True, False), (False, True), (True, True)])
def test_capture_latency_and_priority(mask, bypass, stage):
    b = Bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF if bypass else 0)
    b.host.pio_compat(outputs=False, input_stage=stage, pad_inputs=True)
    b.bus.write(R.PAD_IN_INV, 4)
    b.host.pin_match({0: 1, 2: 0})
    b.host.pin_match({1: 1, 2: 0}, second=True)
    b.host.match_irq(bool(mask & 1), bool(mask & 2))
    b.bus.write(R.IRQ_FORCE, 0x80)
    b.pads_in = 7
    # Two sync stages unless bypassed, then optional input stage. Both
    # patterns enter on the very edge that tries to clear both flags.
    b.run((0 if bypass else 2) + stage)
    assert b.model.irq == 0x80
    b.bus.write(R.IRQ, 3)
    assert b.model.irq == 0x80 | mask
    assert b.bus.read(R.PINS) >> 16 == 0  # virtual pins hidden, IRQ still works
    b.bus.write(R.IRQ, 3)
    b.run(4)
    assert b.model.irq == 0x80  # no repeat while held
    b.pads_in = 5
    b.run(4)
    b.pads_in = 7
    b.run(4)
    assert b.model.irq == 0x80 | (mask & 2)


def test_arm_disarm_and_clear():
    b = Bench()
    assert b.bus.read(R.MATCH_IRQ) == 0
    b.host.pin_match({0: 0})
    b.run(4)
    b.host.match_irq(True)
    b.bus.write(R.MATCH_IRQ, 0xFFFFFFFE)
    assert b.bus.read(R.MATCH_IRQ) == 1
    assert not b.bus.read(R.IRQ)  # already high on arming
    b.pads_in = 1
    b.run(4)
    b.pads_in = 0
    b.run(4)
    b.host.match_irq()
    assert b.bus.read(R.IRQ) == 1  # disabling leaves pending flags alone
    b.host.match_irq(True, True)
    b.host.clear()
    assert b.bus.read(R.MATCH_IRQ) == b.bus.read(R.IRQ) == 0
