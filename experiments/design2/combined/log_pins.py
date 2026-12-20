"""Keep a bus log on the fourth machine during Ethernet reception."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import test as chip
from eth_10base_t import edges
from long_frame import RD, RX, TD, TX
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.drivers.ethernet import StoreEthernet
from mimic.host import SMConfig
from test_address_log import LOG
from test_ethernet_store_rx import packet


@cocotb.test()
async def log_while_replying(dut):
    _, bus, host = await chip.start(dut)
    inactive = 1 << 7
    dut.uio_in.value = inactive
    raw = packet(128)
    addresses = (1, 0, 2, 3, 0, 2, 1, 3)

    def configure(packed):
        host.manchester_rx_clock(48, follow=True)
        port = StoreEthernet(host, TX, RX, TD, RD, pulse_log2=None)
        host.set_enabled(14, False)
        if packed:
            host.pack_rx(8)
        for sm, match in enumerate((R.VPIN_MATCH, R.VPIN_MATCH_B), 1):
            host.pin_match({2: sm & 1, 3: sm >> 1, 7: 0}, second=sm == 2)
            program = chip.example("address_match")
            host.load_program(program, sm)
            cfg = SMConfig.for_program(program).set_in_pins(match).set_set_pins(sm - 1, 1)
            host.sm_init(sm, cfg)
            host.sm_set_pindirs(sm, sm, sm)
        program = assemble_one(LOG)
        host.load_program(program, 3)
        cfg = SMConfig.for_program(program).set_in_pins(2).set_in_shift(False, True, 2)
        host.sm_init(3, cfg)
        host.enable_in_sync(14)
        port.listen()
        return port

    def check(port, packed):
        assert port.poll_raw() == (raw, True)
        count = 8 if packed else 4
        assert host.rx_level(3) == count
        stalled = 1 << (R.FDEBUG_RXSTALL_LSB + 3)
        assert bool(bus.read(R.FDEBUG) & stalled) == (not packed)
        for address in addresses[:count]:
            assert host.get(3) == address * (0x10001 if packed else 1)
        if packed:
            assert host.rx_empty(3)
        host.clear()
        for reg in (R.PACK_RX, R.MRX_CLOCK, R.PIN_MATCH, R.PIN_MATCH_B):
            assert bus.read(reg) == 0

    # The host is silent from before the frame until after its end.
    # Change the address a quarter of a clock after an edge. Sample
    # the reply one clock before the next change of the address bus.
    tick = 1000 * chip.CLK_NS
    changes = {}
    for ns, level in edges(raw, start=503.7, ppm=100, jitter=12.5, seed=18):
        changes.setdefault(round(ns * chip.CLK_NS * 48), {})["line"] = level << RD
    for i, address in enumerate(addresses):
        at = (512 + 24 * i) * tick + tick // 4
        changes.setdefault(at, {})["request"] = address << 2
        changes.setdefault(at + 11 * tick, {})["reply"] = address if address in (1, 2) else 0
        changes.setdefault(at + 12 * tick, {})["request"] = address << 2 | inactive
        changes.setdefault(at + 23 * tick, {})["reply"] = 0

    for packed in (False, True):
        port = await chip.bridge(configure)(packed)
        origin = get_sim_time("ps")
        request, line = inactive, 0
        for at, event in sorted(changes.items()):
            await Timer(origin + at - get_sim_time("ps"), unit="ps")
            request = event.get("request", request)
            line = event.get("line", line)
            dut.uio_in.value = request | line
            if "reply" in event:
                assert int(dut.uio_oe.value) & 3 == 3
                assert int(dut.uio_out.value) & 3 == event["reply"]
        await chip.cycles(dut, 200)
        await chip.bridge(check)(port, packed)
