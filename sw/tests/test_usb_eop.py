"""Vary the sampled width of SE0 independently of the packet bit rate."""
import pytest

from mimic import peers_usb as peer
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice
from mimic.host import Host, ModelBus
from mimic.model import Mimic
from util import EXAMPLES

PROGRAMS = assemble((EXAMPLES / "usb_device.pio").read_text())
REQUEST = bytes.fromhex("80 06 00 01 00 00 12 00")
REPLIES = ("SETUP", "OUT", "NAK", "STALL", "DATA")


def transaction(full, kind, width, phase, skew=0, bad_crc=False):
    """Pad 0 is low in J at either speed. Only the device can drive a reply."""
    m = Mimic()
    bit = 4 if full else 16
    device = UsbDevice(Host(ModelBus(m, pads=lambda: 2)), PROGRAMS, int(full),
                       48_000_000 if full else 24_000_000, full_speed=full)
    if kind == "DATA":
        device.queue("DATA1", REQUEST)
    if kind == "STALL":
        device.stall()

    def host(level, clocks):
        for _ in range(clocks):
            assert not m.pads_oe
            m.step(level)

    def send(bits):
        symbols = peer.symbols(bits)[:-3]
        for i, (a, b) in enumerate(symbols):
            host(a | b << 1, bit + (skew if i == len(symbols) - 1 else 0))
        host(0, width)

    host(2, bit * 10 + phase)
    write = kind in ("SETUP", "OUT")
    send(peer.token(kind if write else "IN", 0, 0))
    if write:
        host(2, bit * 4)
        payload = REQUEST if kind == "SETUP" else b""
        packet = peer.data("DATA0" if kind == "SETUP" else "DATA1", payload)
        if bad_crc:
            packet[-1] ^= 1
        send(packet)

    # Count from the first J sample to the first driven K. Check the
    # entire response, including stuffing, both direction bits and release.
    for age in range(18 * bit):
        assert m.pads_oe in (0, 3)
        if m.pads_oe:
            assert not bad_crc and m.pads_out in (1, 2)
            if m.pads_out == 1:
                break
        m.step(m.pads_out if m.pads_oe else 2)
    else:
        assert device.request() is None
        return None

    answer = peer.data("DATA1", REQUEST) if kind == "DATA" else peer.handshake("ACK" if write else kind)
    for a, b in peer.symbols(answer):
        for _ in range(bit):
            assert m.pads_oe == 3 and m.pads_out == a | b << 1
            m.step(m.pads_out)
    assert not m.pads_oe
    if write:
        assert device.request() == (kind, payload)
    return age


@pytest.mark.parametrize("kind", REPLIES)
@pytest.mark.parametrize("width", range(3, 10))
def test_full_speed_eop(kind, width):
    # Moving the start alone re-locks to the same edge. Also move the
    # end of the last bit through all four offsets relative to that lock.
    for phase in range(4):
        for skew in range(-1, 3):
            age = transaction(True, kind, width, phase, skew)
            assert age is not None and 8 <= age <= 26, (phase, skew, age)


@pytest.mark.parametrize("kind", REPLIES)
@pytest.mark.parametrize("width", [*range(3, 10), 16, 32, 36])
def test_low_speed_eop(kind, width):
    # At 24 MHz, 3..9 raw samples are shorter than even the 16-clock
    # receiver minimum. In this waveform the first line test comes four
    # clocks into SE0. Include the legal extremes and nominal two bits.
    for phase in range(16):
        age = transaction(False, kind, width, phase)
        if width < 5:
            assert age is None, phase
        else:
            assert age is not None and 32 <= age <= 104, (phase, age)


@pytest.mark.parametrize("width", range(3, 10))
def test_end_marker_alone_cannot_request_ack(width):
    for skew in range(-1, 3):
        assert transaction(True, "SETUP", width, 0, skew, bad_crc=True) is None
