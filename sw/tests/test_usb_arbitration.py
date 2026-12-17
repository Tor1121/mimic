"""Do not starve control handshakes while publishing an interrupt report."""
import pytest

from mimic import peers_usb as usb
from test_usb_full_speed import ADDR, Pair
from test_usb_reports import poll


@pytest.mark.parametrize("stall", [False, True])
def test_overlap_report_writes_and_control_handshake(stall):
    report = b"abcdefgh"
    expected = usb.handshake("STALL" if stall else "NAK")

    def client(h):
        yield from poll(h, ADDR, 0, expected, 12)
        yield from poll(h, ADDR, 1, usb.data("DATA0", report), 36)

    # Move all seven writes over the lookup a clock at a time.
    for tick in range(12 * 4 + 95, 12 * 4 + 166):
        wire = Pair(client, addr=ADDR, interrupt_in=1)
        if stall:
            wire.device.stall()
        wire.bench.run(tick)
        wire.device.interrupt.queue(report)
        wire.run()


def test_read_setup_during_the_ack():
    from mimic.drivers.usb_device import Control
    from test_usb_full_speed import DESCRIPTORS

    def request(h):
        yield from h.idle(8)
        yield from h.reset(255)
        yield from h.idle(200)
        data = yield from usb.control(h, 0, usb.get_descriptor(1, 0, 64), give_up_after=1)
        assert data == DESCRIPTORS[(1, 0)][:8]

    # Sweep the service interval in single-clock steps around the ACK.
    for period in range(246, 264):
        wire = Pair(request, interrupt_in=1, offset=0.0005)
        wire.run(Control(wire.device, DESCRIPTORS), every=period)
        assert max(wire.host.turnaround) <= 7.5
