"""Run with make COCOTB_TEST_MODULES=wait_bursts in test/."""
import cocotb
from cocotb.triggers import FallingEdge

import test as chip
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.store import StoreHost

REG = R.sm_reg(2, R.SM_CLKDIV)
DIVS = [i << 16 | i << 8 for i in range(1, 9)]
WORDS = [0xe000 + i for i in range(32)]


def setup(bus):
    host = StoreHost(bus)
    loop = assemble_one(".program loop\n set pins, 0\n")
    host.store_page(0, loop)
    host.load_program(loop, 0)
    cfg = SMConfig.for_program(loop)
    cfg.set_set_pins(27, 5)
    cfg._field("extctrl", R.EXTCTRL_PAGES_LSB, 1, 1)
    host.sm_init(0, cfg)
    bus.write(R.IMEM_PTR, 0x800)
    host.set_enabled(1)


def burst(bus):
    bus.write_stream(REG, DIVS)
    bus.write_stream(R.IMEM_DATA, WORDS)


def expected():
    return [(REG, v) for v in DIVS] + [(R.IMEM_DATA, v) for v in WORDS]


@cocotb.test()
async def fastest_bursts(dut):
    spi, bus, _ = await chip.start(dut)
    spi.half = 2 * chip.CLK_NS
    await chip.bridge(setup)(bus)
    core = dut.user_project.u_core
    strobes, accepted, waits = [], [], set()

    async def monitor():
        t = 0
        while True:
            await FallingEdge(dut.clk)
            t += 1
            if int(core.h_we.value):
                strobes.append(t)
                waits.add(int(core.u_store.ew.value))
            if int(core.sw_setup.value):
                addr = int(core.sw_addr.value)
                if addr == R.IMEM_DATA and int(core.iw_mask.value) == 1:
                    continue
                accepted.append((addr, int(core.sw_data.value) & (0xffff if addr == R.IMEM_DATA else 0xffffffff)))

    task = cocotb.start_soon(monitor())
    await chip.bridge(burst)(bus)
    await chip.cycles(dut, 5)
    task.cancel()
    assert accepted == expected()
    assert len(strobes) == len(accepted) and waits == {0, 1, 2}
    for times, gap in [(strobes[:len(DIVS)], 128), (strobes[len(DIVS):], 64)]:
        assert all(b-a == gap for a, b in zip(times, times[1:]))
    spi.half = 4 * chip.CLK_NS
    assert await chip.bridge(bus.read)(REG) == DIVS[-1]
    assert await chip.bridge(bus.read)(R.IMEM_PTR) == 0x800
    assert await chip.bridge(StoreHost(bus).read_program)(3, 32) == WORDS

    sim = Sim(spi=True, write_clk_per_bit=4)
    setup(sim.bus)
    seen = []
    model = sim.model

    def trace(cycle, out, oe):
        if model.sw_stage == 1 and (model.sw_addr != R.IMEM_DATA or model.iw_mask != 1):
            seen.append((model.sw_addr, model.sw_data))

    sim.model_bus.trace = trace
    burst(sim.bus)
    assert seen == expected()
    assert model.imem[3] == WORDS and model.imem_ptr == 0
    assert model.sm[2].clkdiv == DIVS[-1]
