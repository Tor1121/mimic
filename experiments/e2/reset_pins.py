# SPDX-License-Identifier: Apache-2.0
"""Exercise reset with both CRC owners still active, using only package pins."""
from binascii import crc_hqx

import cocotb
from cocotb.triggers import FallingEdge, Timer
import test as chip
from mimic import isa, regs as R
from mimic.asm import assemble_one
from mimic.host import Host, SMConfig


@cocotb.test()
async def busy_reset(dut):
    _, bus, host = await chip.start(dut)

    def occupy():
        host.crc_route(2)
        for sm in range(2):
            host.crc_config(sm, 32, 0x04c11db7, init_ones=True, residue=0xffffffff)
            cfg = SMConfig().set_crc().set_set_pins(24, 3)
            host.sm_init(sm, cfg)
            host.sm_exec(sm, isa.encode_set(isa.SET_PINS, 1 | sm << 2))
        assert bus.read(R.CRC_ROUTE) == 5 << 16 | 2
        assert bus.read(R.CRC_CTRL) >> 16 == 1
        assert host.crc_value() == host.crc_value(aux=True) == 0xffffffff
        assert bus.read(R.PINS) >> 28 & 3 == 3

    await chip.bridge(occupy)()
    await FallingEdge(dut.clk)
    await Timer(2, unit="ns")
    dut.rst_n.value = 0
    await chip.cycles(dut, 6)
    assert int(dut.uio_oe.value) == 0
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await chip.cycles(dut, 8)

    def classic():
        h = Host(bus)
        for reg in (R.CRC_ROUTE, R.CRC_AUX, R.CRC_CTRL, R.CRC_REG):
            assert bus.read(reg) == 0
        assert bus.read(R.PINS) >> 28 & 3 == 0
        # The old auxiliary owner must now use the original unit without
        # any write to the selector. Read each state independently.
        program = assemble_one(""".program classic
            pull block
            set x, 31
            set pins, 1
        data:
            out pins, 1
            jmp x-- data
            set pins, 0
        done:
            jmp done
        """)
        h.crc_config(0, 16, 0x1021, init=0xffff)
        cfg = SMConfig.for_program(program).set_crc().set_set_pins(24, 3)
        cfg.set_out_pins(1, 1).set_out_shift(False, False, 32)
        h.load_program(program, 1)
        h.sm_init(1, cfg)
        payload = b"\x2a\x37\xe5\xb3"
        h.put(1, int.from_bytes(payload, "big"))
        h.set_enabled(2)
        bus.idle(80)
        assert h.crc_value(16) == crc_hqx(payload, 0xffff)
        assert bus.read(R.CRC_ROUTE) == bus.read(R.CRC_AUX) == 0
        return h.crc_value(16)

    result = await chip.bridge(classic)()
    dut._log.info("RESET both owners busy, mask=0, auxiliary=0, SM1 primary=0x%04x", result)
