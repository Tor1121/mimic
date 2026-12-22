# SPDX-License-Identifier: Apache-2.0
"""SPI on the package, two independent USB transactions and an Ethernet peer."""
from functools import partial
from hashlib import sha256
import json
from pathlib import Path

import cocotb
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

from mimic import regs
from package_io import PERIOD, chip, load
from peers import Options, Peers
from repeatable import setup
from series import DEFAULT
from single import arm
from turn import DURATION, REQUEST


async def _wires(dut, host, peers, period, levels):
    # Sample outputs a quarter cycle after each rising edge. Supply
    # falling and rising input values a quarter cycle before sampling.
    await RisingEdge(dut.clk)
    await Timer(PERIOD//4, unit="ps")
    start = get_sim_time("ps")
    for peer in peers:
        for _ in range(period):
            assert int(dut.ui_in.value) == 1 and int(dut.uo_out.value) & ~8 == 0
            mid, pads = peer.step(int(dut.uio_out.value), int(dut.uio_oe.value))
            dut.uio_in.value = mid
            await Timer(PERIOD//2, unit="ps")
            dut.uio_in.value = pads
            await Timer(PERIOD//2, unit="ps")
    assert get_sim_time("ps") - start == len(peers)*period*PERIOD
    irq = await chip.bridge(host.bus.read)(regs.IRQ)
    assert await chip.bridge(host.bus.read)(regs.FLEVEL) == levels
    assert await chip.bridge(host.bus.read)(regs.PAGE_LOAD) == 0
    for peer in peers:
        case = peer.finish(irq if peer is peers[-1] else None)
        assert case["completed"]
        dut._log.info("%s -> %s, USB %s, Ethernet %s to %s, paired pin trace %s",
                      case["request"], case["reply"],
                      [(p["packet"], p["k"]) for p in case["usb"]],
                      case["tx"]["start"], case["tx"]["stop"], case["pins_sha256"])
    return irq


@cocotb.test()
async def one_turn(dut):
    """Stimulate the exact bytes observed in one private kernel exchange."""
    host = await load(dut, partial(arm, variable_ip=True))
    saved = json.loads(Path(__file__).with_name("kernel.json").read_bytes())["cases"][0]
    assert saved["request"] == REQUEST.hex()
    wire = bytes.fromhex(saved["rx"]["bytes"])
    assert wire[:-4].hex() == saved["kernel"]["response"]
    peer = Peers(REQUEST, bytes.fromhex(saved["reply"]), service=lambda _: wire)
    # SM3 samples its launch flag every three clocks. One extra idle
    # clock aligns the SPI setup with the saved direct setup.
    await RisingEdge(dut.clk)
    irq = await _wires(dut, host, [peer], DURATION, 0)
    assert irq == saved["irq"] == 0x16
    assert peer.overlap == saved["overlap"] == [[578, 656]]
    assert sha256(peer.trace).hexdigest() == saved["pins_sha256"]


@cocotb.test()
async def three_turns(dut):
    """One SPI setup, then three changed IN and OUT pairs at stress spacing."""
    host = await load(dut, setup)
    peers = []
    for n, (request, reply) in enumerate(DEFAULT):
        cfg = Options(phase=n*7 % 24, ppm=-100 if n % 2 else 100, gap_net=510+17*n)
        peers.append(Peers(request, reply, cfg, series=True, toggle=n % 2))
    assert await _wires(dut, host, peers, 12288, 3 << 16) == 2
    assert [p.usb[0]["k"] for p in peers] == [8]*3
