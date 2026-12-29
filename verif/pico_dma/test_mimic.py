"""Run with -p recorder to check the actual pads against the Verilog."""

import pytest
from mimic import regs as R
from mimic.asm import assemble
from mimic.drivers.can import CanRx
from mimic.drivers.ethernet import EthernetTx, frame_words
from mimic.drivers.i2c_memory import I2CMemory
from mimic.drivers.logic_analyser import StoreAnalyser
from mimic.drivers.spi_write import SPIWriter
from mimic.drivers.usb_device import UsbDevice
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.spi import SpiBus
from mimic.store import StoreHost
from no_host.assemble_demo import assemble_demo

import vectors as v


def program(name):
    return assemble((v.SW / "examples" / (name + ".pio")).read_text())


class Count(SpiBus):
    """Use the driver's actual SPI encoding, replay register accesses without SPI delays."""

    def __init__(self, sim):
        self.sim = sim
        self.trace = []
        self.phases = []
        super().__init__(self.exchange, sim.run)

    def exchange(self, tx):
        self.trace.append([tx.hex(), None])
        addr = tx[0] & 127
        if tx[0] & 128:
            self.sim.bus.write(addr, int.from_bytes(tx[1:], "little"))
            return bytes(len(tx))
        data = self.sim.bus.read(addr)
        rx = data.to_bytes(4, "little")[: len(tx) - 1]
        self.trace[-1][1] = rx.hex()
        return bytes(1) + rx

    def split(self):
        n = sum(len(bytes.fromhex(tx)) for tx, _ in self.trace)
        result = len(self.trace), n, 8 * n
        self.phases.append(self.trace)
        self.trace = []
        return result


def bits(raw):
    return [(b >> k) & 1 for b in raw for k in range(8)]


def reply(sim, start, pin, width):
    i = next(
        i
        for i in range(start, len(sim.oe))
        if sim.oe[i] & 1 << pin and sim.out[i] >> pin & 3 == width[0]
    )
    assert all((sim.out[i + j] >> pin & 3) == pair for j, pair in enumerate(width))
    return i - start


def send(sim, h, job):
    if job == "uart":
        p = program("uart_tx")["uart_tx"]
        c = SMConfig.for_program(p).set_clkdiv(6).set_out_pins(0, 1).set_sideset_pins(0)
        c.set_out_shift(True, False, 32)
        h.load_program(p, 0)
        h.sm_init(0, c)
        h.sm_set_pins(0, 1, 1)
        h.sm_set_pindirs(0, 1, 1)
        h.set_enabled(1)
    elif job == "spi":
        SPIWriter(h, 0, program("spi_write"), 0, 1, clkdiv=12)
    else:
        EthernetTx(h, program("ethernet_tx"), 4, pulse_log2=None)
    setup = h.bus.split()
    if job == "eth":
        words = frame_words(v.FRAME)
        h.store_write(0, words, wide=True)
        h.stream_tx(0, 0, len(words), wide=True)
        sim.run(100)
        h.bus.write(R.IRQ_FORCE, 1 << EthernetTx.GO)
        start = len(sim.out)
        sim.run(16400)
        wire = [level for b in bits(v.wire(v.FRAME)) for level in (1 + b, 2 - b)]
        first = next(i for i in range(start, len(sim.oe)) if sim.oe[i] & 48 and sim.out[i] & 48)
        assert [o >> 4 & 3 for o in sim.out[first : first + len(wire)]] == wire
    else:
        # Ordinary store mode repeats each halfword. SPI takes the top byte.
        h.store_write(0, list(v.FRAME) if job == "uart" else [b << 8 for b in v.FRAME])
        if job == "spi":
            h.put(0, 999)
        start = len(sim.out)
        h.stream_tx(0, 0, 1000)
        sim.run(481000 if job == "uart" else 433000)
        if job == "spi":
            got = [
                sim.out[i] & 1
                for i in range(start, len(sim.out))
                if sim.out[i] & 6 == 2 and not sim.out[i - 1] & 2
            ]
            assert got == [b >> k & 1 for b in v.FRAME for k in reversed(range(8))]
            h.get(0)
        else:
            first = sim.wave(0).index(0, start)
            assert sim.wave(0)[first + 24 : first + 480000 : 48] == [
                x for b in v.FRAME for x in [0, *bits([b]), 1]
            ]
    return setup, h.bus.split(), "-"


def record(sim, h, n):
    scope = StoreAnalyser(h)
    scope.arm({15: 1}, after=n - 1)
    # Count the reusable instruction upload as setup and every other
    # access (including arming and stopping the recorder) per shot.
    program = [row for row in h.bus.trace if int(row[0][:2], 16) & 127 in (R.IMEM_PTR, R.IMEM_DATA)]
    other = [row for row in h.bus.trace if row not in program]
    h.bus.trace = program
    setup = h.bus.split()
    h.bus.trace = other
    for k in range(n):
        sim.pads_in = 65535 - k
        sim.run(5)
    sim.run(32)
    data, trigger = scope.read()
    assert trigger == 0 and data == [65535 - k for k in range(n)]
    return setup, h.bus.split(), "-"


def memory(sim, h):
    sim.pads_in = 3
    image = bytes(i ^ 0xB5 for i in range(256))
    I2CMemory(h, 0, 0x50, image)
    setup = h.bus.split()
    delays = []
    for index in (16, 17):

        def half(pins):
            sim._pads = lambda: pins & ~sim.model.pads_oe
            sim.run(240)
            return sim.inp[-1] & 1

        def byte(value, nack=1):
            read = 0
            for bit in [*reversed(range(8)), -1]:
                level = value >> bit & 1 if bit >= 0 else nack
                half(level)
                read = 2 * read + half(level | 2)
            return read

        half(3)
        half(2)
        assert byte(160) == 320 and byte(index) == index * 2
        half(1)
        half(3)
        half(2)
        assert byte(161) == 322
        start = len(sim.out)
        assert bytes(byte(255, i == 3) >> 1 for i in range(4)) == image[index : index + 4]
        delays.append(sim.oe.index(0, start) - start)
        half(0)
        half(2)
        half(3)
    return setup, h.bus.split(), delays


def ethernet(sim, h):
    v.demo.ethernet(h, assemble_demo(), v.PEER, v.SOURCE)
    setup = h.bus.split()
    sim.run(500)
    for bit in bits(v.wire(v.PING)):
        for level in (1 - bit, bit):
            sim.pads_in = level << 6
            sim.run(2)
    start = len(sim.out)
    sim.pads_in = 64
    sim.run(12)
    sim.pads_in = 0
    sim.run(3500)
    wave = [x for b in bits(v.wire(v.REPLY)) for x in (1 + b, 1 + b, 2 - b, 2 - b)]
    return setup, h.bus.split(), reply(sim, start, 4, wave)


def can(sim, h):
    sim.pads_in = 2
    rx = CanRx(h, 0, program("can")["can_rx"], 0, 1, clk_hz=48e6)
    setup = h.bus.split()
    sim.run(1500)
    for bit in v.can.frame(v.ID, v.CAN):
        sim.pads_in = bit << 1
        sim.run(96)
    start = len(sim.oe) - 960
    gap = sim.oe.index(1, start) - start
    assert 96 <= gap < 168 and sim.oe[start + 168] and not sim.out[start + 168] & 1
    assert rx.frames() == [(v.ID, v.CAN, False)]
    return setup, h.bus.split(), gap


def usb(sim, h, full, mhz=48):
    sim.pads_in = 2
    dev = UsbDevice(h, program("usb_device"), int(full), mhz * 1e6, full_speed=full)
    setup = h.bus.split()
    div = 4 if full else mhz * 2 // 3
    delays = []
    for payload in (v.DATA, bytes.fromhex("0005090000000000")):
        packet = v.packet(v.usb.data("DATA0", payload))
        for pair in [2] * 12 + v.packet(v.TOKEN) + [2] * 8 + packet:
            sim.pads_in = pair
            sim.run(div)
        start = len(sim.out) - div
        sim.run(40 * div)
        ack = [a for a in v.packet(v.usb.handshake("ACK")) for _ in range(div)]
        delays.append(reply(sim, start, 0, ack))
        assert dev.request() == ("SETUP", payload)
        counts = h.bus.split()
        if len(delays) == 1:
            per = counts
        assert counts == per
    return setup, per, delays


def exercise(job):
    sim = Sim()
    h = StoreHost(Count(sim))
    if job in ("uart", "spi", "eth"):
        result = send(sim, h, job)
    elif job in ("record", "capacity"):
        result = record(sim, h, 1000 if job == "record" else 1024)
    elif job in ("ls", "ls24", "fs"):
        result = usb(sim, h, job == "fs", 24 if job == "ls24" else 48)
    else:
        result = {"can": can, "ping": ethernet, "memory": memory}[job](sim, h)
    return result, h.bus.phases


COST = {
    "uart": ((26, 122, 976), (1002, 5010, 40080), "-"),
    "spi": ((31, 137, 1096), (1004, 5020, 40160), "-"),
    "record": ((17, 53, 424), (1025, 5125, 41000), "-"),
    "capacity": ((17, 53, 424), (1049, 5245, 41960), "-"),
    "eth": ((91, 393, 3144), (509, 2545, 20360), "-"),
    "memory": ((410, 1880, 15040), (0, 0, 0), [3, 3]),
    "ping": ((421, 1975, 15800), (0, 0, 0), 459),
    "can": ((59, 235, 1880), (9, 45, 360), 104),
    "ls24": ((179, 703, 5624), (12, 60, 480), [48, 48]),
    "ls": ((179, 703, 5624), (12, 60, 480), [96, 92]),
    "fs": ((186, 726, 5808), (12, 60, 480), [19, 19]),
}


@pytest.mark.parametrize("job", COST)
def test_driver(job):
    result, _ = exercise(job)
    print(job, *result)
    assert result == COST[job]


def test_paired_rates():
    from fractions import Fraction

    from january import clocks

    for job, bits, cycles in [
        ("eth", 10, 2),
        ("ping", 10, 4),
        ("ls", 1.5, 32),
        ("ls24", 1.5, 16),
        ("fs", 12, 4),
    ]:
        for f, core in clocks(job).items():
            divider = round(64 * f / bits)
            rate = Fraction(core, cycles)
            assert rate == Fraction(64 * f, divider)
            assert rate != Fraction(64 * f, divider + 1)
            assert core <= 48
