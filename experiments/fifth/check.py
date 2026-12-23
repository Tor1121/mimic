# SPDX-License-Identifier: Apache-2.0
"""Whole-chip SPI contracts. Run against the full shape first as a negative control."""
import os

import cocotb
import test as chip
from mimic import regs as R

shape = os.environ["SHAPE"]


@cocotb.test()
async def storage(dut):
    _, bus, h = await chip.start(dut)

    def check():
        # Reserved high bits and disabled register writes must do nothing.
        bus.write(R.CTRL, 0x7000)
        bus.write(R.sm_reg(4, R.SM_TXF), 123)
        assert bus.read(R.CTRL) == bus.read(R.FIFTH) == 0
        assert (bus.read(R.DBG_CFGINFO) >> 8) & 255 == 4
        words = [0xe020 + i for i in range(32)]
        h.load_program(words, 3)
        h.attach_fifth()
        assert h.tx_empty(4)
        if shape == "shared":
            assert h.read_program(4, 32) == words
            h.load_program([0xa042], 4, 31)
            assert h.read_program(3, 1, 31) == [0xa042]
            h.load_program([0xe022], 3, 7)
            assert h.read_program(4, 1, 7) == [0xe022]
        else:
            h.load_program([0xa042] * 4, 4)
            assert h.read_program(4, 4) == [0xa042] * 4
            if shape == "compact":
                assert h.read_program(4, 1, 4) == [0]  # jmp 0
                try:
                    h.load_program([0xe020], 4, 4)
                except ValueError:
                    pass
                else:
                    raise AssertionError("accepted fifth word")
        for i in range(2 if shape == "compact" else 4):
            assert not h.tx_full(4)
            h.put(4, i)
        assert h.tx_full(4)
        assert h.read_program(3, 1) == words[:1]

    await chip.bridge(check)()
