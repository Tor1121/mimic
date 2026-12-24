# SPDX-License-Identifier: Apache-2.0
"""Clock out two distinct words and check both remainders over SPI."""
from binascii import crc_hqx

import cocotb
from cocotb.triggers import FallingEdge

import test as chip
from mimic.asm import assemble_one
from mimic.host import SMConfig


@cocotb.test()
async def simultaneous_words(dut):
    _, bus, host = await chip.start(dut)
    words = [b"\x8f\x08\x55\x61", b"\xc1\x34\x28\xa5"]
    seeds = [0, 0xFFFF]

    def setup():
        host.crc_route(2)
        for i in range(2):
            host.crc_config(i, 16, 0x1021, init=seeds[i])
            prog = assemble_one(f""".program bits
                pull block
                set x, 31
                set pins, {1 | (i << 2)}
            data:
                out pins, 1
                jmp x-- data
                set pins, 0
            done:
                jmp done
            """)
            host.load_program(prog, i)
            config = SMConfig.for_program(prog).set_crc().set_set_pins(24, 3)
            config.set_out_pins(i, 1).set_out_shift(False, False, 32)
            host.sm_init(i, config)
            host.sm_set_pindirs(i, 1 << i, 1 << i)
            host.put(i, int.from_bytes(words[i], "big"))

    await chip.bridge(setup)()
    samples = []

    async def sample():
        while True:
            await FallingEdge(dut.clk)
            assert int(dut.uio_oe.value) == 3
            samples.append(int(dut.uio_out.value) & 3)

    task = cocotb.start_soon(sample())
    await chip.bridge(lambda: host.enable_in_sync(3))()
    await chip.cycles(dut, 80)
    task.cancel()
    start = samples.index(3)
    for i in range(2):
        observed = sum((samples[start + k * 2] >> i & 1) << (31 - k) for k in range(32))
        assert observed.to_bytes(4, "big") == words[i]
        got = await chip.bridge(lambda: host.crc_value(16, aux=bool(i)))()
        assert got == crc_hqx(words[i], seeds[i])
