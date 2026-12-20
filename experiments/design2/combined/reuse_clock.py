"""Run USB, receive Ethernet and return to USB with one clock and no reset."""
from mimic import peers_usb as usb, regs
from mimic.drivers.usb_device import UsbDevice
from test_ethernet_store_rx import packet
from test_usb_full_speed import PROGRAMS

DP, DM = 6, 5
PAIR = 3 << DM


def prepare_usb(host, address):
    assert host.bus.read(regs.MRX_CLOCK) == 0
    device = UsbDevice(host, PROGRAMS, DP, 48_000_000, address, full_speed=True)
    payload = bytes((address, 0, 1, 0x80, 0xFF, 0x7F, 0xFE, 0xFF))
    device.queue("DATA1", payload)

    def read_twice(peer):
        yield from peer.idle(12)
        yield from peer.send(usb.token("IN", address, 0))
        assert (yield from peer.receive()) == usb.data("DATA1", payload)
        yield from peer.idle(3)
        yield from peer.send(usb.handshake("ACK"))
        yield from peer.idle(8)
        yield from peer.send(usb.token("IN", address, 0))
        assert (yield from peer.receive()) == usb.handshake("NAK")
        yield from peer.idle(6)

    return usb.Host(read_twice, 4, 4)


def usb_sample(peer, enables, out):
    assert enables & PAIR in (0, PAIR)
    driven = (out >> DM & 1, out >> DP & 1) if enables & PAIR else None
    host = peer.clock(driven)
    if driven is not None:
        assert host == (0, 1)
    low, high = driven or host
    assert not (low and high)
    return low << DM | high << DP


def finished(peer):
    assert peer.done and not peer.babble
    assert len(peer.turnaround) == 2
    assert 2 <= min(peer.turnaround) <= max(peer.turnaround) <= 7.5


def test_same_clock():
    from long_frame import listen, RD
    from mimic.sim import Sim
    from test_mrx_track import Wire, RD as origin

    ethernet = Wire()
    idle = 1 << DP
    peer = None

    def pads(mid=False):
        if peer and not peer.done and not mid:
            return usb_sample(peer, board.model.pads_oe, board.model.pads_out)
        if idle:
            return idle
        return ((ethernet.sample() >> origin) & 1) << RD

    board = Sim(pads=pads, mid=lambda: pads(True), spi=True)
    host = board.host
    for address in (11, 42):
        peer = prepare_usb(host, address)
        board.run(4096)
        finished(peer)
        host.clear()
        assert board.model.pads_oe == 0
        if address == 11:
            idle = 0
            port = listen(host)
            assert host.bus.read(regs.MRX_CLOCK) == 2
            raw = packet(65)
            board.run(ethernet.send(raw, phase=0, ppm=100, jitter=12.5, seed=65))
            assert port.poll_raw() == (raw, True)
            host.clear()
            assert board.model.pads_oe == 0
            idle = 1 << DP
