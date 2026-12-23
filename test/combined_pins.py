# SPDX-License-Identifier: Apache-2.0
"""Collect a frame on pad 6 while two machines reply on pads 0 and 1."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import test as chip
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.ethernet import StoreEthernet
from mimic.host import SMConfig
from mimic.peers_eth import Cable


@cocotb.test()
async def simultaneous_replies(dut):
    _, _, host = await chip.start(dut)
    tx = assemble((chip.EXAMPLES / "ethernet_tx.pio").read_text())
    rx = assemble((chip.EXAMPLES / "ethernet_store_rx.pio").read_text())
    compare = chip.example("address_match")

    def setup():
        host.manchester_rx_clock(48, follow=True)
        port = StoreEthernet(host, tx, rx, td=4, rd=6, pulse_log2=None)
        host.set_enabled(0b1110, False)
        for sm, source in enumerate((R.VPIN_MATCH, R.VPIN_MATCH_B), 1):
            host.pin_match({2: sm & 1, 3: sm >> 1, 7: 0}, second=(sm == 2))
            host.load_program(compare, sm)
            cfg = SMConfig.for_program(compare)
            cfg.set_in_pins(source).set_set_pins(sm - 1, 1)
            host.sm_init(sm, cfg)
            mask = 1 << (sm - 1)
            host.sm_set_pindirs(sm, mask, mask)
        host.enable_in_sync(6)
        port.listen()
        return port

    port = await chip.bridge(setup)()
    body = bytes(range(73))
    line = Cable(sample_ns=500 / 48, seed=90)
    line.send(body, gap=3000, bit_ns=100 / 0.9999, jitter=12.5)
    # Scale both inputs to the testbench clock. Round the time of each
    # edge once and merge simultaneous changes before driving the pins.
    tick = chip.CLK_NS * 1000
    events = {}
    for ns, value in line.edges:
        events.setdefault(round(ns * chip.CLK_NS * 48), {})["line"] = value
    for k, at in enumerate(range(tick // 4, max(events), 12 * tick)):
        address, inactive = k % 4, k // 4 % 2
        events.setdefault(at, {})["address"] = address << 2 | inactive << 7
        expected = address if not inactive and address in (1, 2) else 0
        events.setdefault(at + 11 * tick, {})["reply"] = expected

    start = get_sim_time("ps")
    address = level = 0
    seen = set()
    for at, change in sorted(events.items()):
        delay = start + at - get_sim_time("ps")
        if delay:
            await Timer(delay, unit="ps")
        address = change.get("address", address)
        level = change.get("line", level)
        dut.uio_in.value = address | level << 6
        if "reply" in change:
            assert int(dut.uio_oe.value) & 3 == 3
            assert int(dut.uio_out.value) & 3 == change["reply"]
            if 500 * tick < at < 2000 * tick:
                seen.add(address)
    assert len(seen) == 8
    await chip.cycles(dut, 100)
    assert await chip.bridge(port.poll)() == (body, True)
