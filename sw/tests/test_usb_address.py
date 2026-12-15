"""Keep answering IN 0 while the interrupt endpoint changes address over SPI."""
import pytest

from mimic import peers_usb as usb
from mimic.drivers.usb_device import Control
from mimic.spi import SpiBus, SpiModel
from test_usb_full_speed import Pair
from test_usb_reports import poll


@pytest.mark.parametrize("addr,ep,clocks,gap,offset", [
    (1, 15, 8, 2, -0.0025),
    (21, 1, 24, 3, 0),
    (127, 3, 11, 23, 0.0025),
])
def test_status_while_readdressing(addr, ep, clocks, gap, offset):
    ready = False
    report = b"wait/SPI"
    nak = usb.handshake("NAK")

    def status(h):
        nonlocal ready
        yield from h.idle(12)
        request = [0, 5, addr, 0, 0, 0, 0, 0]
        # The peer retries NAK and fails on even one missing answer.
        assert (yield from usb.control(h, 0, request, tries=600, gap=gap)) == b""
        yield from poll(h, 0, 0, None)
        yield from poll(h, addr, 0, nak)
        yield from poll(h, 0, ep, None)
        yield from poll(h, addr, ep, nak)
        ready = True
        # Give SPI 32 transactions of 48 bits each before the next report.
        # There are four chip clocks per USB bit.
        yield from poll(h, addr, ep, usb.data("DATA0", report), gap=32 * clocks * 48 // 4)
        yield from poll(h, addr, 0, nak)

    wire = Pair(status, dp=1 + addr % 7, interrupt_in=ep, offset=offset)
    sim = wire.bench
    spi = SpiModel(sim.model_bus, clk_per_bit=clocks)
    sim.host.bus = SpiBus(spi.xfer, sim.run)
    ctrl = Control(wire.device, {})

    class Service:
        queued = False

        def poll(self):
            ctrl.poll()
            if ready and not self.queued:
                wire.device.interrupt.queue(report)
                self.queued = True

    wire.run(Service(), every=97, limit=400_000)
    assert wire.device.addr == addr and wire.device.interrupt.sent()
