# SPDX-License-Identifier: Apache-2.0
"""Read both unused addresses and auxiliary pins before and after use."""
from mimic import isa, regs as R
from mimic.host import SMConfig
from mimic.sim import Sim


def test_disable_preserves_unused_reads():
    sim = Sim()
    host = sim.host

    def inactive():
        assert sim.bus.read(R.CRC_ROUTE) == 0
        assert sim.bus.read(R.CRC_AUX) == 0
        assert sim.bus.read(R.PINS) & (3 << 28) == 0

    def control(value):
        host.sm_exec(2, isa.encode_set(isa.SET_PINS, value))
        sim.run(3)

    inactive()
    host.sm_init(2, SMConfig().set_set_pins(24, 3).set_crc())
    host.crc_config(1, 32, 0x04c11db7, init_ones=True, residue=0xffffffff)
    host.crc_route(4)
    control(5)
    assert sim.bus.read(R.PINS) & (3 << 28) == 3 << 28
    control(4)  # release EN but retain the nonzero profile bit and saved result
    assert sim.bus.read(R.CRC_ROUTE) == (4 << 16) | 4
    assert sim.bus.read(R.CRC_AUX) == 0xffffffff
    host.crc_route(0)
    inactive()
