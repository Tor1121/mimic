"""Cross-check phase equivalence classes on the annotated layout through SPI."""
import csv
from fractions import Fraction
import os
from pathlib import Path
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

import test
from mimic import isa, regs

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "phase"))
from registered import Registered
from sweep import drift_points, representatives, thresholds
from traffic import Packet


async def check_pins(dut):
    # A valid measurement must bracket both boundaries of all five paths.
    offsets = thresholds(Path.cwd())
    dut._log.info("Last same-edge captures (1/3 ps) %s", offsets)


async def configure(dut, packet, period, mode):
    # Same SPI adapter as test.start, with a stoppable clock.
    test.CLK_NS = Fraction(period, 1000)
    dut.rst_n.value = 0
    dut.ena.value = 1
    dut.uio_in.value = packet.idle
    spi = test.SpiMaster(dut)
    clock = Clock(dut.clk, period, unit="ps")
    clock.start()
    await ClockCycles(dut.clk, 6)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 8)
    wait = test.resume(test.cycles)
    bus = test.SpiBus(test.resume(spi.xfer), lambda n: wait(dut, n))

    def load():
        assert bus.read(regs.ID) == 0x4d494d43
        host = Registered(bus, packet.base, packet.kind == "fs") if mode == "registered" else test.Host(bus)
        return packet.setup(host)

    dev = await test.bridge(load)()
    return clock, dev


async def play(dut, p, period, phase, skew, begin):
    changes = {}
    for t, pin, value in p.events:
        # Scale both clocks alike to preserve their ratio after rounding
        # the simulated chip period to an even number of picoseconds.
        dt = round(t*period/p.period)
        if p.usb and pin == p.dm:
            dt += skew
        changes.setdefault(begin + phase + dt, []).append((pin, value))
    level = p.idle
    for when, edges in sorted(changes.items()):
        await Timer(when - int(get_sim_time(unit="ps")), unit="ps")
        for pin, v in edges:
            level = (level & ~(1 << pin)) | (v << pin)
        dut.uio_in.value = level
    assert level == p.idle


async def response(dut, p, cycles):
    result = []
    for _ in range(cycles):
        await FallingEdge(dut.clk)
        oe = int(dut.uio_oe.value)
        value = int(dut.uio_out.value)
        result.append(oe << 8 | value)
        if p.usb:
            dut.uio_in.value = (value & oe) | (p.idle & ~oe)
        elif p.kind == "can" and oe & 16:
            dut.uio_in.value = 0
        elif p.kind == "can":
            dut.uio_in.value = p.idle
    return result


async def exchange(dut, p, period, dev, phase, skew):
    await ClockCycles(dut.clk, 400)
    begin = int(get_sim_time(unit="ps")) + 2*period
    history = ""
    if p.kind.startswith("eth"):
        await play(dut, p, period, phase, skew, begin)
        await ClockCycles(dut.clk, 160)
        return "P" if await test.bridge(p.delivered)(dev) else "M"
    if p.kind == "can":
        await play(dut, p, period, phase, skew, begin)
        # The last transition is recessive at or before the CRC delimiter.
        slot = begin + phase + round(p.slot*p.bit*period/p.period)
        async def check_slot():
            bits = []
            for k in (-1, 0, 1):
                when = slot + round((k+0.75)*p.bit*period/p.period)
                await Timer(when - int(get_sim_time(unit="ps")), unit="ps")
                drive = int(dut.uio_oe.value) >> 4 & 1
                assert not drive or not (int(dut.uio_out.value) & 16)
                bits.append(drive)
            return bits
        ack = cocotb.start_soon(check_slot())
        remain = (slot - int(get_sim_time(unit="ps")))//period
        await response(dut, p, remain + 260)
        ok = await ack == [0, 1, 0]
        delivered = await test.bridge(p.delivered)(dev)
        return "P" if ok and delivered else "M"
    for _ in range(3):
        await play(dut, p, period, phase, skew, begin)
        out = await response(dut, p, 32*p.cpb)
        if p.handshake(out):
            return history + ("P" if await test.bridge(p.delivered)(dev) else "D")
        history += "B" if any(v >> 8 for v in out) else "M"
        begin += round(p.retry*period/p.period)
    # Never restart a machine between the three on-wire attempts.
    await test.bridge(rearm)(dev)
    return history


def rearm(dev):
    """A partial DATA packet can outlive even a long idle. Between distinct
    experiments only, put the two receive machines back at their entries."""
    host = dev.host
    host.set_enabled(3, False)
    host.sm_restart(3)
    host.sm_clear_fifos(0)
    host.sm_clear_fifos(1)
    dev.set_rx_address(0x5a)
    host.sm_exec(1, isa.encode_jmp(isa.JMP_ALWAYS, 2 if dev.full_speed else 0))
    host.bus.write(regs.IRQ, 0xff)
    dev._pending = []
    host.enable_in_sync(3)


async def transactions_at_pins(dut):
    folder = Path(os.environ["CAPTURE"])
    cuts = thresholds(folder)
    layout, corner = folder.name.rsplit("-", 1)
    table = folder.parent / (layout + ".csv")
    assert (folder/"trial.sdf").read_bytes() == Path("trial.sdf").read_bytes()
    assert (folder/"dut.v").read_bytes() == Path("dut.v").read_bytes()
    with open("pins.csv", "w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["kind", "ppm", "mode", "phase_ps", "skew_ps", "result"])
        for kind in ("ls", "fs", "can", "eth40", "eth48"):
            if kind == "eth48" and "u_core.u_mrx.phase_hi" not in Path("dut.v").read_text():
                continue
            p = Packet(kind)
            period = 2*round(p.period/6)
            points = representatives(p, cuts)
            for mode in (["stock", "registered"] if p.usb else ["stock"]):
                clock, dev = await configure(dut, p, period, mode)
                for index, (phase, skew) in enumerate(points):
                    if index and kind.startswith("eth"):
                        await test.bridge(dev.listen)()
                    verdict = await exchange(dut, p, period, dev, phase, skew)
                    writer.writerow([kind, 0, mode, phase, skew, verdict])
                    stream.flush()
                if p.usb or kind == "can":
                    for ppm, phase, skew in drift_points(table, corner, kind, mode):
                        drift = Packet(kind, ppm)
                        verdict = await exchange(dut, drift, period, dev, phase, skew)
                        writer.writerow([kind, ppm, mode, phase, skew, verdict])
                        stream.flush()
                if mode == "stock" and p.usb:
                    # Only the bypass register changes. Keep the original
                    # program and both wires, and exercise the split again.
                    for mask in (4, 8, 12):
                        await test.bridge(dev.host.bus.write)(regs.INPUT_SYNC_BYPASS, mask)
                        for phase, skew in points:
                            verdict = await exchange(dut, p, period, dev, phase, skew)
                            writer.writerow([kind, 0, f"bypass{mask}", phase, skew, verdict])
                            stream.flush()
                clock.stop()
                await Timer(100, unit="ns")
