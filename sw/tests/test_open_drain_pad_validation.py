"""An output-only pad cannot be released by changing its direction."""
import pytest

from mimic import regs as R
from mimic.drivers.can import CanNode
from mimic.drivers.i2c_target import I2CTarget
from mimic.drivers.onewire_device import OneWireDevice
from mimic.sim import Sim


@pytest.mark.parametrize("pad", [-1, R.N_OE, R.N_PADS - 1])
def test_invalid_drive_pads_are_rejected_before_loading_any_machine(pad):
    sim = Sim()
    start = sim.model.cycle
    with pytest.raises(ValueError, match="bidirectional"):
        I2CTarget(sim.host, {}, pad - 1, 0x5A, stretch=True)
    with pytest.raises(ValueError, match="bidirectional"):
        OneWireDevice(sim.host, 0, {}, pad, 40_000_000, bytes(8), search=True)
    with pytest.raises(ValueError, match="bidirectional"):
        CanNode(sim.host, {"can_format": None, "can_rx": None}, pad, pad + 1, mixed=True)
    assert sim.model.cycle == start
