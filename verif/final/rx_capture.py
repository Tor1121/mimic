"""Measure which edge captures each transition on the full annotated layout."""
import csv
from pathlib import Path

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time

import test
from io_phase import cells


async def watch(pin, events):
    while True:
        await ValueChange(pin)
        if pin.value.is_resolvable:
            events.append((int(get_sim_time(unit="ps")), int(pin.value)))


@cocotb.test()
async def capture(dut):
    await Timer(1, unit="ps")
    test.CLK_NS = 25
    _, _, host = await test.start(dut)
    await test.bridge(lambda: host.coder_config(nrzi=False, pair=6, manchester=True))()
    await ClockCycles(dut.clk, 8)
    gates = cells(Path("dut.v").read_text())
    traces = {}
    for bit in (2, 3, 5, 6, -6):
        name = "u_core.u_mrx.n0" if bit < 0 else f"u_core.sync0[{bit}]"
        ff = dut.user_project[gates[name]]
        traces[bit] = [[], [], []]
        for pin, events in zip((ff.D, ff.CLK, ff.Q), traces[bit]):
            cocotb.start_soon(watch(pin, events))

    with open("capture.csv", "w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow("pin edge level offset_ps d_ps clk_ps q_ps".split())
        for rising in (True, False):
            for offset in range(-4000, 4001, 10):
                for level in (1, 0):
                    await (FallingEdge(dut.clk) if rising else RisingEdge(dut.clk))
                    ref = int(get_sim_time(unit="ps")) + 12500
                    await Timer(12500 + offset, unit="ps")
                    dut.uio_in.value = 0x6c if level else 0
                    await Timer(38000, unit="ps")
                    for bit, (data, clocks, q) in traces.items():
                        if (bit > 0) != rising:
                            continue
                        d, v = data[-1]
                        changed, w = q[-1]
                        clk = next(t for t, x in reversed(clocks) if x and ref <= t < ref + 10000)
                        assert v == w == level and ref + offset < d < ref + offset + 10000
                        assert 0 < (changed - clk) % 25000 < 3000 and clk < changed < clk + 28000
                        writer.writerow([abs(bit), "rise" if rising else "fall", level,
                                         offset, d - ref, clk - ref, changed - ref])
    from rx_examples import check_pins
    await check_pins(dut)
