"""A second fresh report after damage on one SPI upload. Also runs on gates."""
import cocotb

from mimic import regs
from package_io import chip, drive, load
from bench import Probe
from repeat import arm


@cocotb.test()
async def repeated_reports(dut):
    host = await load(dut, arm)
    for pid, data, fault in (("DATA0", "7fc3ff018000a601", None),
                             ("DATA1", "dd0101038123bbcd", "crc"),
                             ("DATA1", "ee655fa111224281", None),
                             ("DATA0", "ffffffffffffffff", None)):
        report = bytes.fromhex(data)
        line = Probe(report, pid=pid, repeat=True, fault=fault)
        digest = await drive(dut, line, 4608)
        assert line.check(None if fault else report)
        if fault is None:
            assert line.usb_end < line.ether_start
        dut._log.info("Response %s %s, fault %s. ACK %s. Ethernet %s to %s. Pin trace %s",
                      pid, data, fault, line.ack_start, line.ether_start, line.ether_end, digest)
    assert await chip.bridge(host.bus.read)(regs.IRQ) == 0
    assert await chip.bridge(host.page_busy)() == 0
