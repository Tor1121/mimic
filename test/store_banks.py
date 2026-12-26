# SPDX-License-Identifier: Apache-2.0
"""Check the write masks of the wide macro through the real SPI port."""
import cocotb

import test as chip
from mimic import regs as R
from mimic.store import StoreHost


@cocotb.test()
async def both_halves(dut):
    _, bus, _ = await chip.start(dut)
    host = StoreHost(bus)

    def check():
        assert bus.read(R.STORE_BANK) == 0
        low = [0, 0xFFFF, 0x55AA, 0xAA55] + [1 << i for i in range(16)]
        high = [0xFFFF ^ w for w in low]
        host.store_write(1014, low)
        assert host.store_banks(host=1) == 1
        host.store_write(1014, high)
        assert host.store_read(1014, len(high)) == high
        assert host.store_banks() == 0
        assert host.store_read(1014, len(low)) == low
        host.store_write(1014, low[::-1])
        assert host.store_banks(host=1) == 1
        assert host.store_read(1014, len(high)) == high

    await chip.bridge(check)()
