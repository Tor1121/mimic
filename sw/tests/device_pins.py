"""Capture on the pads, then read the two bus formats without the host data."""
from dataclasses import dataclass, replace

from mimic.asm import assemble
from mimic.drivers.i2c import I2CMaster
from mimic.drivers.i2c_target import I2CTarget
from mimic.drivers.spi_write import SPIWriter
from mimic.peers import I2CSlave
from test_i2c import STANDARD_MODE, bus_times
from util import Bench, EXAMPLES, official

RATE = 8_000_000
SPI = assemble((EXAMPLES / "spi_write.pio").read_text())
TARGET = assemble((EXAMPLES / "i2c_target.pio").read_text())


@dataclass
class Capture:
    clock: list
    data: list
    select: list = None
    mode: int = 0
    miso: list = None

    def stack(self):
        if self.select is None:
            return "i2c:scl=0:sda=1"
        # Channel 3 is the idle-low input (SO ready for the CC1101).
        return ("spi:clk=0:mosi=1:miso=3:cs=2:cpol=%d:cpha=%d"
                % (self.mode >> 1, self.mode & 1))


def spi_capture(send, mode=0, led=False):
    b = Bench()
    writer = SPIWriter(b.host, 0, SPI, mosi=1, clock=2, mode=mode, clkdiv=2)
    begin = len(b.out)
    rest = RATE * 600 // 1_000_000 if led else 32
    b.run(rest)
    send(writer)
    b.run(rest)
    assert all(oe == 0b1110 for oe in b.oe[begin:])
    return Capture(b.wave(2)[begin:], b.wave(1)[begin:], b.wave(3)[begin:], mode, b.line(0)[begin:])


def i2c_capture(address, send, sensor=False):
    # Controller pads 4 and 5. For a temperature read, the chip also
    # provides SDA on pad 0. For writes a target supplies only ACKs.
    scl, sda = [], []
    peer = None if sensor else I2CSlave(address)

    def wires():
        out, oe = b.model.pads_out, b.model.pads_oe
        release = out | ~oe
        data = (release >> 4 & 1) & (release & 1 if sensor else peer.sda_out)
        clock = release >> 5 & 1
        if peer:
            peer.step(clock, data)
        scl.append(clock)
        sda.append(data)
        return (clock << 5) | (data << 4) | (clock << 1) | data

    b = Bench(pads=wires)
    if sensor:
        target = I2CTarget(b.host, TARGET, 0, address)
    bus = I2CMaster(b.host, 3, official("i2c/i2c.pio", "i2c"),
                    official("i2c/i2c.pio", "set_scl_sda"), 4,
                    clkdiv=I2CMaster.standard_clkdiv(RATE), standard_mode=True)
    begin = len(scl)
    b.run(64)
    if sensor:
        send(target)
        assert bus.read_blocking(address, 2) is not None
    else:
        send(bus)
    b.run(128)
    assert not any(o & e & 0x33 for o, e in zip(b.out[begin:], b.oe[begin:]))
    return Capture(scl[begin:], sda[begin:])


def edges(wave):
    return [i for i in range(1, len(wave)) if wave[i] != wave[i-1]]


def octet(bits):
    assert len(bits) == 8
    return sum(bit << (7 - i) for i, bit in enumerate(bits))


def i2c_packets(pins, address, read=False):
    """Standard-mode I2C, independent transfers (no repeated START)."""
    scl, sda = pins.clock, pins.data
    assert scl[0] == sda[0] == scl[-1] == sda[-1] == 1
    times = bus_times(scl, sda, 1e9 / RATE)
    for key, ns in times.items():
        assert ns >= STANDARD_MODE[key], (key, ns)
    required = set(STANDARD_MODE) - {"clock high before a repeated START", "bus free between STOP and START"}
    assert required <= times.keys()
    boundaries = [i for i in edges(sda) if scl[i] and scl[i-1]]
    assert boundaries and len(boundaries) % 2 == 0
    if len(boundaries) > 2:
        assert "bus free between STOP and START" in times
    rises = [i for i in edges(scl) if scl[i]]
    assert all(y - x >= RATE // 100_000 for x, y in zip(rises, rises[1:]))
    packets = []
    for start, stop in zip(boundaries[::2], boundaries[1::2]):
        assert sda[start] == 0 and sda[stop] == 1
        bits = [sda[i] for i in rises if start < i < stop]
        assert bits and bits[-1] == 0  # SCL raised before STOP
        bits.pop()
        assert len(bits) >= 18 and len(bits) % 9 == 0
        # ACK every octet except for the controller's final NACK on reads.
        assert bits[8::9] == [0] * (len(bits)//9 - 1) + [int(read)]
        data = bytes(octet(bits[i:i+8]) for i in range(0, len(bits), 9))
        assert data[0] == (address << 1 | read)
        packets.append(data[1:])
    return packets


def spi_packets(pins, mode):
    """Sample at the device's edge. Check select, full cycles, stable
    data, 125 ns setup and hold and 250 ns minimum half-clock."""
    clk, data, cs = pins.clock, pins.data, pins.select
    idle, sample = mode >> 1, int(mode != 1)
    assert cs[0] == cs[-1] == 1
    selects, ticks = edges(cs), edges(clk)
    assert selects and len(selects) % 2 == 0
    assert all(not cs[i] and not cs[i-1] for i in ticks)
    # At 8 MHz, two clocks give 250 ns. Require 500 ns between
    # selects (nRF905 tCWH) and at least 250 ns per half-cycle.
    assert all(b - a >= 4 for a, b in zip(selects[1::2], selects[2::2]))
    assert all(b - a >= 2 for a, b in zip(ticks, ticks[1:]))
    packets = []
    for start, end in zip(selects[::2], selects[1::2]):
        assert clk[start] == clk[end] == idle
        clocks = [i for i in ticks if start < i < end]
        assert clocks and len(clocks) % 16 == 0
        assert clocks[0] - start >= 2 and end - clocks[-1] >= 2
        bits = []
        for i in clocks:
            if clk[i] == sample:
                assert data[i-1] == data[i] == data[i+1]
                bits.append(data[i])
        packets.append(bytes(octet(bits[i:i+8]) for i in range(0, len(bits), 8)))
    return packets


def corrupt_payload(pins, bit):
    """Change a bit in the final data byte, preserving all sampling edges
    and the surrounding bus framing. On I2C both changes must be at SCL low.
    """
    ticks = edges(pins.clock)
    if pins.select is None:
        # Last ten rises are eight data bits, ACK/NACK and STOP setup.
        sample = [i for i in ticks if pins.clock[i]][-3-bit]
    else:
        sample = [i for i in ticks if pins.clock[i] == (pins.mode != 1)][-1-bit]
    k = ticks.index(sample)
    before = ticks[k-1]
    after = ticks[k+1] if k+1 < len(ticks) else edges(pins.select)[-1]
    data = pins.data.copy()
    stop = after + 1 if pins.select is None else (sample + after) // 2
    for i in range((before + sample) // 2, stop):
        data[i] = 1 - pins.data[sample]
    return replace(pins, data=data)
