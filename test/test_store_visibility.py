"""Run with make chip COCOTB_TEST_MODULES=test_store_visibility."""
import cocotb
from cocotb.triggers import ClockCycles

import test as chip
from mimic import regs as R
from mimic.host import SMConfig
from mimic.store import StoreHost


def configure(host, sm):
    ram = chip.example("store_ram")

    host.store_write(5, [3])
    host.load_program(ram, sm)
    cfg = SMConfig.for_program(ram)
    cfg.set_in_pins(0).set_out_pins(0, 4).set_set_pins(0, 4).set_jmp_pin(14)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    host.sm_init(sm, cfg)
    host.look_up(sm, writes=True)
    host.set_enabled(1 << sm)
    host.bus.write(R.STORE_PTR, 5)


@cocotb.test()
async def read_after_pin_write(dut):
    """Point at a known word, update it through the pads, then read twice."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    await chip.bridge(configure)(host, 3)
    dut.uio_in.value = 0x5c
    spi.set_gpio_in(0x40, 0xc0)
    await ClockCycles(dut.clk, 1)
    spi.set_gpio_in(0xc0, 0xc0)
    await ClockCycles(dut.clk, 6)
    spi.set_gpio_in(0, 0xc0)
    dut.uio_in.value = 0
    await ClockCycles(dut.clk, 32)

    def read():
        return bus.read(R.STREAM_RX), bus.read(R.STORE_DATA), host.store_read(5, 1)[0]

    status, first, second = await chip.bridge(read)()
    dut._log.info("STREAM_RX=%08x first=%d reselected=%d", status, first, second)
    assert status == 0xf4000005
    assert second == 12
    assert first == second


@cocotb.test()
async def rewrite_running_mode(dut):
    """Shift only the strobe phase relative to a redundant SPI write."""
    spi, bus, _ = await chip.start(dut)
    host = StoreHost(bus)
    await chip.bridge(configure)(host, 1)
    phases = range(302, 318)
    lost = []
    for phase in phases:
        await chip.bridge(host.store_write)(5, [3])
        dut.uio_in.value = 0x5c
        spi.set_gpio_in(0x40, 0xc0)
        # SPI write of RUN | LOOK | SM1 | WRITES, already active.
        transfer = cocotb.start_soon(spi.xfer(bytes.fromhex("9f 00 00 00 d4")))
        await ClockCycles(dut.clk, phase)
        spi.set_gpio_in(0xc0, 0xc0)
        await ClockCycles(dut.clk, 6)
        spi.set_gpio_in(0, 0xc0)
        await transfer
        await ClockCycles(dut.clk, 32)
        word, = await chip.bridge(host.store_read)(5, 1)
        if word != 12:
            lost.append((phase, word))
    assert not lost, lost
