"""A one-shot report through both physical pin pairs. Also runs on gates."""
import cocotb

from mimic import regs
from package_io import chip, drive, load
from bench import Probe
from relay import prepare


@cocotb.test()
async def report_over_udp(dut):
    host = await load(dut, prepare)
    # Nothing in setup saw these bytes. Choose only after SPI returns.
    report = bytes.fromhex("7fc3ff018000a601")
    line = Probe(report)
    digest = await drive(dut, line, 4032)
    assert line.check(report)
    assert line.ether_start < line.usb_end
    assert await chip.bridge(host.bus.read)(regs.IRQ) == 0xBD
    assert await chip.bridge(host.stream_left)() == (0, False)
    assert await chip.bridge(host.stream_left)(True) == (0, False)
    dut._log.info("USB ACK gap %d clocks. Enabled pairs overlap for %d clocks. "
                  "Ethernet released at sample %d. Pin trace %s",
                  line.ack_gap, line.usb_end - line.ether_start, line.ether_end, digest)
