# SPDX-License-Identifier: Apache-2.0
"""Five MIDI Program Changes on separate cables, with no host refill."""
from fractions import Fraction
import os

import cocotb
from cocotb.triggers import FallingEdge
from cocotb.utils import get_sim_time
from cocotbext.uart import UartSink
import test as chip
from mimic.host import SMConfig


@cocotb.test()
async def scene(dut):
    chip.CLK_NS = Fraction("20.834")  # nearest even ps
    _, _, host = await chip.start(dut)
    shape = os.environ["SHAPE"]
    n = 4 if shape == "control" else 5
    tx = chip.example("uart_tx")
    scene = [bytes([0xc0, patch]) for patch in (0, 12, 33, 52, 81)]

    def arm():
        if n == 5:
            host.attach_fifth()
        for i in range(n):
            if i != 4 or shape != "shared":
                host.load_program(tx, i)
            cfg = SMConfig.for_program(tx).set_out_shift(True, False, 32)
            cfg.set_out_pins(i, 1).set_sideset_pins(i).set_clkdiv_int_frac(192)
            host.sm_init(i, cfg)
            host.sm_set_pins(i, 1 << i, 1 << i)
            host.sm_set_pindirs(i, 1 << i, 1 << i)
            for x in scene[i]:
                host.put(i, x)

    await chip.bridge(arm)()
    pins = [getattr(dut, f"line{i}") for i in range(5)]
    peers = [UartSink(pin, baud=31250) for pin in pins]

    async def first(pin):
        await FallingEdge(pin)
        return get_sim_time("ps")

    starts = [cocotb.start_soon(first(pin)) for pin in pins[:n]]
    await chip.bridge(lambda: host.enable_in_sync((1 << n) - 1))()
    await chip.cycles(dut, 34000)
    assert int(dut.uio_oe.value) == (1 << n) - 1
    assert len({task.result() for task in starts}) == 1
    actual = [bytes(peer.read_nowait()) for peer in peers]
    dut._log.info("MIDI scene %s", [x.hex() for x in actual])
    assert actual == scene[:n] + [b""] * (5 - n)
