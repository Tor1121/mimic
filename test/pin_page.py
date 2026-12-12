"""Run with make chip COCOTB_TEST_MODULES=pin_page."""
import cocotb

import test as chip
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.store import StoreHost


def exercise(bus, paging):
    host = StoreHost(bus)
    # Reload the same page continuously so a normal-speed SPI write
    # can overlap an internal instruction-memory write.
    prog = assemble_one(".program reload\n set pins, 0\n")
    host.set_enabled(15, False)
    bus.write(0x60, 0)
    host.store_page(0, prog)
    host.load_program(prog, 0)
    cfg = SMConfig.for_program(prog)
    cfg.set_set_pins(27, 5)
    cfg.extctrl |= int(paging) << 29
    host.sm_init(0, cfg)
    host.set_enabled(1)
    reads = []
    for i in range(1, 7):
        bus.idle(i)
        bus.write(0x60, (i << 16) | i)
        reads.append(bus.read(0x60))
    return reads


@cocotb.test()
async def page_writes(dut):
    _, bus, _ = await chip.start(dut)
    expected = [i * 0x10001 for i in range(1, 7)]
    for paging in (False, True):
        model = exercise(Sim(spi=True).bus, paging)
        rtl = await chip.bridge(exercise)(bus, paging)
        dut._log.info("paging=%s expected=%s model=%s rtl=%s", paging, expected, model, rtl)
        assert rtl == expected
        assert model == expected
