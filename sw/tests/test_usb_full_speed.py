"""12 Mbit/s from four 48 MHz clocks a bit, including actual D+/D− polarity."""
from itertools import groupby

import pytest

import sigrok
from mimic import peers_usb as usb
from mimic.asm import assemble
from mimic.drivers.usb_device import Control, UsbDevice
from mimic.sim import Sim
from test_usb_device import DESCRIPTORS, ENUMERATION
from util import EXAMPLES


PROGRAMS = assemble((EXAMPLES / "usb_device.pio").read_text())
HZ = 48_000_000
BIT = 4
ADDR = 44


class Pair:
    """The independent packet peer uses (low in J, high in J).
    At full speed these are D− and D+. Observe both direction bits.
    """

    def __init__(self, script, dp=5, addr=0, offset=0, retry=False, interrupt_in=None, **clock):
        self.dp, self.dm = dp, dp - 1
        self.mask = 3 << self.dm
        self.wave = []
        self.host = None
        self.bench = Sim(pads=self.pads)
        self.device = UsbDevice(self.bench.host, PROGRAMS, dp, HZ, addr=addr, full_speed=True,
                                retry=retry, interrupt_in=interrupt_in)
        assert (self.device.dp, self.device.dm) == (dp, dp - 1)
        self.host = usb.Host(script, BIT * (1 + offset), BIT, **clock)

    def pads(self):
        if self.host is None:
            return 1 << self.dp
        model = self.bench.model
        oe = model.pads_oe & self.mask
        assert oe in (0, self.mask)
        pins = model.pads_out
        sample = (pins >> self.dm & 1, pins >> self.dp & 1) if oe else None
        external = self.host.clock(sample)
        if sample is not None:
            assert external == (0, 1)    # the peer has released the bus
        minus, plus = sample or external
        assert not (plus and minus)
        self.wave.append(plus | (minus << 1))
        return (plus << self.dp) | (minus << self.dm)

    def run(self, endpoint=None, every=32, limit=100_000):
        while not self.host.done and len(self.wave) < limit:
            self.bench.run(every)
            if endpoint:
                endpoint.poll()
        assert self.host.done and not self.host.babble
        assert self.host.turnaround
        assert 2 <= min(self.host.turnaround) <= max(self.host.turnaround) <= 7.5
        self.bench.run(40)
        assert not (self.bench.model.pads_oe & self.mask)
        assert self.wave[-1] == 1       # idle J with D+ pulled high


@pytest.mark.parametrize("offset,every", [(0, 32), (-0.0005, 31), (0.0005, 37),
                                           (-0.0025, 32), (0.0025, 32), (0, 640)])
def test_full_speed_enumeration(offset, every):
    log = []
    host = usb.enumerate_device(log, ADDR, reset_bits=max(100, every))
    wire = Pair(host, offset=offset)
    control = Control(wire.device, DESCRIPTORS)
    wire.run(control, every)
    assert log == ENUMERATION
    assert wire.device.addr == ADDR and control.configuration == 1


def sof(frame):
    number = usb.lsb_first(frame, 11)
    return usb.lsb_first(0xA5, 8) + number + usb.crc(number, 5, 0x05)


def check_endings(wave, count):
    # At the nominal rate each packet ends with two bit times of SE0.
    lengths = [len(list(samples)) for level, samples in groupby(wave) if level == 0]
    assert lengths == [2 * BIT] * count


def stuffed_frame():
    payload = bytes.fromhex("ff ff ff ff ff ff ff ff")

    def transactions(h):
        yield from h.idle(12)
        first = h.n
        yield from h.send(sof(2047))
        assert (yield from h.receive()) is None
        yield from h.idle(8)
        yield from h.send(usb.token("IN", ADDR, 0))
        assert (yield from h.receive()) == usb.data("DATA1", payload)
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))
        # Finishing a reply can leave us part of a bit off the frame clock.
        clocks = first + 48_000 - h.n
        yield from h.idle(clocks // BIT)
        for _ in range(clocks % BIT):
            h.n += 1
            h.t += 1
            yield (0, 1)
        assert h.n - first == 48_000
        yield from h.send(sof(0))
        assert (yield from h.receive()) is None
        yield from h.idle(4)
        yield from h.send(usb.token("IN", ADDR, 0))
        assert (yield from h.receive()) == usb.handshake("NAK")

    wire = Pair(transactions, dp=1, addr=ADDR)
    wire.device.queue("DATA1", payload)
    wire.run()
    return wire.wave


def test_stuffed_frame_endings():
    check_endings(stuffed_frame(), 7)


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_full_speed_wire_and_stuffing():
    wave = stuffed_frame()
    spec = "usb_signalling:dp=0:dm=1:signalling=full-speed,usb_packet"
    packets = sigrok.decode(wave, HZ, spec, "usb_packet=packet", channels=2, idle=1, lead=80)
    fields = sigrok.decode(wave, HZ, spec, "usb_packet=fields", channels=2, idle=1, lead=80)
    assert [p.split()[0] for p in packets] == ["SOF", "IN", "DATA1", "ACK", "SOF", "IN", "NAK"]
    assert packets[2] == "DATA1 [ FF FF FF FF FF FF FF FF ]"
    assert not [s for s in fields if "error" in s.lower()]


@pytest.mark.parametrize("offset", [-0.0005, 0, 0.0005])
def test_only_answer_intact_packets_for_this_device(offset):
    def transactions(h):
        yield from h.idle(12)
        corrupted = usb.token("IN", ADDR, 0)
        corrupted[-1] ^= 1
        for token in (corrupted, usb.token("IN", ADDR + 1, 0), usb.token("IN", ADDR, 1)):
            yield from h.send(token)
            assert (yield from h.receive()) is None
        yield from h.send(usb.token("OUT", ADDR, 0))
        yield from h.idle(3)
        broken = usb.data("DATA1", [])
        broken[-1] ^= 1
        yield from h.send(broken)
        assert (yield from h.receive()) is None
        yield from h.idle(32)
        yield from h.send(usb.token("SETUP", ADDR, 0))
        yield from h.idle(3)
        yield from h.send(usb.data("DATA0", [0xFF] * 8))
        assert (yield from h.receive()) == usb.handshake("ACK")

    wire = Pair(transactions, dp=7, addr=ADDR, offset=offset)
    wire.run()
    assert wire.device.request() == ("SETUP", b"\xff" * 8)
    assert wire.device.request() is None


def test_full_speed_needs_two_pads_and_a_precise_clock():
    bench = Sim()
    start = bench.model.cycle
    for pad, hz in [(0, HZ), (8, HZ), (3, 40_000_000), (3, 48_500_000)]:
        with pytest.raises(ValueError):
            UsbDevice(bench.host, PROGRAMS, pad, hz, full_speed=True)
    assert bench.model.cycle == start
    assert PROGRAMS == assemble((EXAMPLES / "usb_device.pio").read_text())


@pytest.mark.parametrize("offset,jitter", [(-0.0005, 0.22), (0.0005, 0.22),
                                            (-0.0025, 0), (0.0025, 0),
                                            (-0.003, 0.22), (0.003, 0.22)])
def test_all_ones_near_the_end_of_a_long_packet(offset, jitter):
    # Re-locking after SYNC alone lost a CRC bit at the faster host rate.
    # Sweep the phase in sixteenths of a clock. 0.22 clocks is 4.58 ns.
    payload = b"\xff" * 8
    for phase in range(16):
        def setup(h):
            h.t = phase / 16
            yield from h.idle(8)
            yield from h.send(usb.token("SETUP", ADDR, 0))
            yield from h.idle(3)
            yield from h.send(usb.data("DATA0", payload))
            assert (yield from h.receive()) == usb.handshake("ACK")

        wire = Pair(setup, addr=ADDR, offset=offset, jitter=jitter, seed=phase)
        wire.run()
        assert wire.device.request() == ("SETUP", payload)


@pytest.mark.parametrize("offset", [-0.003, -0.0025, -0.0005, 0.0005, 0.0025, 0.003])
@pytest.mark.parametrize("jitter", [0, 0.16, 0.22])
def test_correct_early_edges_without_losing_late_ones(offset, jitter):
    # Changing both the position and direction of transitions catches
    # a one-clock overcorrection when the host is slower than expected.
    import random

    for i in range(48):
        rng = random.Random(11 + i)
        data = bytes(rng.getrandbits(8) for _ in range(8))
        payload = (bytes(8), b"\xff" * 8, data)[i % 3]

        def receive(h):
            h.t = (i // 3) / 16
            yield from h.idle(8)
            yield from h.send(usb.token("SETUP", ADDR, 0))
            yield from h.idle(3)
            yield from h.send(usb.data("DATA0", payload))
            assert (yield from h.receive()) == usb.handshake("ACK")
            yield from h.idle(12)
            yield from h.send(usb.token("IN", ADDR, 0))
            assert (yield from h.receive()) == usb.handshake("NAK")

        wire = Pair(receive, dp=1 + i % 7, addr=ADDR, offset=offset, jitter=jitter, seed=i)
        wire.run()
        assert wire.device.request() == ("SETUP", payload)


def test_one_end_of_packet_cannot_reset_the_bus():
    dp = 3
    stop = [0]
    b = Sim(pads=lambda: 0 if stop[0] and b.model.cycle < stop[0] else 1 << dp)
    dev = UsbDevice(b.host, PROGRAMS, dp, HZ, addr=ADDR, full_speed=True)
    for clocks in (8, 20, 110, 200):
        stop[0] = b.model.cycle + clocks
        b.run(4)
        assert dev.reset_seen() == (clocks == 200)
        b.run(clocks + 8)
        assert not dev.reset_seen()
