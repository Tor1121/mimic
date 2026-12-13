# SPDX-License-Identifier: Apache-2.0
"""Pin-level tests for the design experiments. See docs/codex-experiment.md."""

import cocotb
from cocotb.triggers import RisingEdge

from test import EXAMPLES, bridge, can_wires, start


@cocotb.test()
async def can_mixed(dut):
    """Switch between the two CAN header lengths without a host write.
    Both eight-byte frames fit, one at a time, between SPI transactions."""
    from mimic import peers_can as can
    from mimic.asm import assemble
    from mimic.drivers.can import CanNode
    spi, bus, host = await start(dut)
    txd, rxd, bit = 4, 5, 24
    other = can.Node(bit * 1.002, mixed=True)
    cocotb.start_soon(can_wires(dut, other, txd, rxd))
    got, sent = [], []

    def body():
        node = CanNode(host, assemble((EXAMPLES / "can.pio").read_text()), txd, rxd,
                       clk_hz=24e6, bitrate=1e6, mixed=True)
        bus.idle(12 * bit)
        other.send_levels(can.frame29(0x1FFFFFFF, bytes(8)))
        bus.idle(180 * bit)
        got.extend(node.poll())
        other.send(0x123, bytes(range(8)))
        bus.idle(160 * bit)
        got.extend(node.poll())
        node.send(0x123, b"extended", extended=True)
        got.extend(node.poll())
        bus.idle(180 * bit)
        got.extend(node.poll())
        sent.extend(node.tx.acked)
        assert node.rx.own == 1 and node.rx.bad == 0

    await bridge(body)()
    assert other.acked == [True, True] and other.errors == []
    assert got == [(0x1FFFFFFF, bytes(8), False, True), (0x123, bytes(range(8)), False, False)]
    assert sent == [True] and other.heard == [(0x123, b"extended", False)]
