"""Wire regressions for the next ten program limits, starting on the old drivers."""
import pytest

import test_can_errors as can
import test_i2c as i2c
import test_i2c_clone as clone
import test_i2c_target as target
import test_mdio as mdio
import test_modbus as modbus
import test_spi_target as spi
from mimic import peers_usb as usb
from mimic.asm import assemble
from mimic.host import Host
from mimic.drivers.usb_keyboard import Keyboard, report
from mimic.drivers.wiegand import WiegandController, WiegandReader
from mimic.drivers.z80_ram import Z80Ram
from test_small_drivers import loopback
from test_usb_full_speed import Pair
from test_usb_reports import poll
from util import Bench, EXAMPLES, example


@pytest.mark.parametrize("clock,standard", [(None, False), (40, False), (40, True), (48, False), (48, True)])
@pytest.mark.usefixtures("pico_timing")
def test_last_write_nack_then_recovery(clock, standard):
    from test_board_limits import Controller40
    from test_lift_limits import Controller

    class Refuse(i2c.I2CSlave):
        def _falling(self):
            if self.phase == "write" and self.bits == 8 and self.shift == 0xee:
                self.sda_out = 1
            else:
                super()._falling()

    if clock == 40:
        b = Controller40(standard, 0, 0)
    elif clock == 48:
        b = Controller(standard)
    else:
        b = i2c.I2CBench(clkdiv=3)
    b.slave = Refuse(i2c.ADDR)
    result = b.master.write_blocking(i2c.ADDR, [1, 0xee])
    b.run(2000)
    assert i2c.decode_i2c(b.scl, b.sda)[-2:] == [(0xee, False), "P"]
    assert result == -1
    assert b.master.write_blocking(i2c.ADDR, [1, 0xab]) == 0
    assert b.master.write_read_blocking(i2c.ADDR, [1], 1) == [0xab]


@pytest.mark.parametrize("samples,expected,dropped", [
    ((0, 1, 0, 6, 0), (0, 1, 0, 6, 0), 0),
    (list(range(18)) + [0], list(range(16)) + [0], 2),
])
def test_short_press_behind_an_unread_report(samples, expected, dropped):
    levels = 0

    def script(h):
        nonlocal levels
        yield from usb.enumerate_device([], 37, reset_bits=128)(h)
        for levels in samples:
            yield from h.idle(128)
        for n, value in enumerate(expected):
            yield from poll(h, 37, 1, usb.data("DATA%d" % (n & 1), report(value)), gap=128)
        yield from poll(h, 37, 1, usb.handshake("NAK"), gap=128)

    wire = Pair(script, interrupt_in=1)
    keys = Keyboard(wire.device, 0x1234, 1)

    class Service:
        def poll(self):
            keys.poll(levels, 0)

    wire.run(Service(), every=48, limit=200000)
    assert keys.dropped == dropped


@pytest.mark.parametrize("ident,data", [(0x123, b"again"), (0x7ff, bytes(range(8)))])
def test_can_retry_after_missing_ack(ident, data):
    peer = can.can.Node(can.BIT, ack=False)
    bus, node = can.node(peer)
    node.send(ident, data, retries=1)
    for _ in range(250):
        bus.sim.run(100)
        node.poll()
        if node.acked:
            peer.ack = True
    assert node.acked == [False, True]
    assert node.errors == ["ack"] and node.tec == 7 and not node.busy
    assert peer.heard == [(ident, data, False)] * 2


def test_z80_never_drives_previous_data():
    b = Bench()
    b.pads_in = 7 << 8
    ram = Z80Ram(b.host, bytes(range(32)), banked=True)
    for address in (31, 0, 17, 1):
        b.run(16)
        mark = len(b.out)
        b.pads_in = address << 11 | 4 << 8
        b.run(20)
        b.pads_in = 7 << 8
        b.run(8)
        data = [out & 255 for out, oe in zip(b.out[mark:], b.oe[mark:]) if oe & 255]
        assert data and set(data) == {address}
        assert not b.oe[-1]
    ram.stop()


@pytest.mark.parametrize("repeated", [False, True])
def test_target_beyond_four_bytes(repeated):
    b = clone.Bus(spi=True)
    dev = target.I2CTarget(Host(b.bus), target.PROGS, clone.SDA, target.ADDR)
    data = bytes(range(24))
    dev.buffer(data[::-1], len(data))
    ctl = b.go([("w", target.ADDR, data, repeated), ("r", target.ADDR, len(data))], 50)
    while not ctl.done:
        b.run(1000)
    assert dev.received() == data
    assert ctl.results == [len(data), data[::-1]]


def test_listener_without_host_visits():
    b = clone.Bus(clone.device())
    listener = clone.I2CListener(b.host, clone.TARGET["i2c_watch"], clone.CLONE["i2c_listen"], clone.SDA)
    listener.buffer()
    ctl = b.go(clone.SCRIPT, 20)
    while not ctl.done:
        b.run(1000)
    assert listener.read() == [event for event in b.events() if event != "P"]
    assert not listener.read() and not any(b.oe)


@pytest.mark.parametrize("serial", [False, True])
def test_spi_packet_without_host_service(serial):
    b = Bench(spi=serial, pads=lambda: controller.pads)
    controller = spi.Controller(b, half=8)
    dev = spi.SpiTarget(Host(b.bus), 0, spi.PROG, spi.MOSI, spi.MISO)
    data = bytes(range(64))
    dev.buffer(data[::-1], len(data))
    assert controller.transfer(data) == data[::-1]
    assert dev.received() == data
    assert not b.oe[-1] & (1 << spi.MISO)


def test_modbus_write_multiple_registers():
    b, line, dev = modbus.device()
    body = bytes.fromhex("11 10 0002 0003")
    request = body + bytes.fromhex("06 1234 abcd 0000")
    answer, _ = modbus.ask(b, line, dev, request)
    assert answer == body + modbus.crc16(body)
    assert dev.registers[2:5] == [0x1234, 0xabcd, 0]
    answer, _ = modbus.ask(b, line, dev, bytes.fromhex("11 03 0002 0003"))
    reply = bytes.fromhex("11 03 06 1234 abcd 0000")
    assert answer == reply + modbus.crc16(reply)


def test_mdio_station_only_sinks():
    b = Bench(pads=lambda: 1 << mdio.MDIO)
    bus = mdio.Mdio(b.host, 1, example("mdio"), mdio.MDC, mdio.MDIO, mdio.RATE, open_drain=True)
    bus.write(31, 0, 0xa55a)
    b.run(20)
    assert not any(out & oe & (1 << mdio.MDIO) for out, oe in zip(b.out, b.oe))
    clk, data = b.line(mdio.MDC), b.line(mdio.MDIO)
    bits = "".join(str(data[i]) for i in range(1, len(clk)) if clk[i] and not clk[i-1])
    assert bits == "1" * 32 + "0101111110000010" + f"{0xa55a:016b}" + "1"


def test_wiegand_34_bits():
    b = loopback()
    p = assemble((EXAMPLES / "wiegand.pio").read_text())
    reader = WiegandReader(b.host, 0, p["wiegand_tx"], 0, 1e6)
    b.run(200)
    door = WiegandController(b.host, 1, p["wiegand_rx"], 0, 1e6, bits=34)
    bits = [int(v) for v in "1" + f"{0x8000:016b}{0x1234:016b}" + "0"]
    reader.send(bits)
    b.run(36000)
    assert door.cards() == [(0x8000, 0x1234)]


@pytest.mark.parametrize("bank", [1, 15, 31])
def test_z80_banked_writes_and_turnaround(bank):
    b = Bench()
    b.pads_in = 7 << 8
    image = bytes(i // 32 for i in range(1024))
    ram = Z80Ram(b.host, image, banked=True)

    def hold(strobes, data, clocks):
        b.pads_in = 17 << 11 | strobes << 8 | data
        b.run(clocks)

    ram.select_bank(bank)
    hold(7, 0, 12)
    hold(6, 0, 12)
    hold(2, 0xa5, 12)
    hold(7, 0xa5, 12)
    assert not any(b.oe)
    for index, expected in [(bank, 0xa5), (0, 0), (2, 2), (bank, 0xa5)]:
        ram.select_bank(index)
        hold(7, 0, 12)
        mark = len(b.out)
        hold(4, 0, 18)
        hold(7, 0, 12)
        driven = [i for i, v in enumerate(b.oe[mark:]) if v & 255]
        assert driven == list(range(9, 21))
        assert all(b.out[mark+i] & 255 == expected for i in driven)
    with pytest.raises(ValueError):
        ram.select_bank(32)
    ram.stop()
    assert b.host.store_read(bank * 32 + 17, 1)[0] & 255 == 0xa5


@pytest.mark.parametrize("open_drain", [False, True])
@pytest.mark.parametrize("value", [0, 0x5aa5, 0xffff])
def test_clause45_as_seen_by_phy(open_drain, value):
    # The PHY starts its turnaround zero 300 ns after the first TA edge.
    rises = []
    pin = 1 << mdio.MDIO

    def pads():
        if len(b.out) > 1 and (b.out[-1] & ~b.out[-2]) & (1 << mdio.MDC):
            rises.append(len(b.out)-1)
        n = len(rises) - 3 * 65
        if rises and len(b.out) - rises[-1] < 6:
            n -= 1
        if 47 <= n <= 63:
            assert not b.oe[-1] & pin
            return pin if value & (1 << (63-n)) else 0
        return pin

    b = Bench(pads=pads)
    bus = mdio.Mdio(b.host, 0, example("mdio"), mdio.MDC, mdio.MDIO, mdio.RATE, open_drain=open_drain)
    bus.write45(3, 17, 0xabcd, 0x1234)
    assert bus.read45(3, 17, 0xf012) == value
    b.run(20)
    line = b.line(mdio.MDIO)
    assert len(rises) == 260
    for n, (opcode, data) in enumerate([("00", 0xabcd), ("01", 0x1234), ("00", 0xf012), ("11", value)]):
        edges = rises[n*65:n*65+65]
        assert all(right - left == 20 for left, right in zip(edges, edges[1:]))
        frame = "1"*32 + "00" + opcode + "00011" + "10001" + "10" + f"{data:016b}" + "1"
        assert "".join(str(line[i]) for i in edges) == frame
    if open_drain:
        assert not any(out & oe & pin for out, oe in zip(b.out, b.oe))
    with pytest.raises(OSError):
        bus.read45(0, 0, 0)
    with pytest.raises(ValueError):
        bus.read45(0, 0, 65536)


def test_spi_buffer_bounds_overrun_and_rearm():
    b, ctl, dev = spi.bench(half=8)
    for bad in (0, 1024):
        with pytest.raises(ValueError):
            dev.buffer(b"", bad)
    with pytest.raises(ValueError):
        dev.buffer(b"ab", 1023)
    dev.buffer(b"reply", 4)
    with pytest.raises(RuntimeError):
        dev.buffer(b"", 1)
    assert ctl.transfer(b"12345") == b"reply"
    with pytest.raises(OverflowError):
        dev.received()
    dev.buffer(b"A", 3)
    assert ctl.transfer(b"abc") == b"A\xff\xff"
    assert dev.received() == b"abc"
    dev.buffer(b"discard me", 10)
    assert ctl.transfer(b"q") == b"d"
    assert dev.received() == b"q"
    dev.buffer(b"XY", 2)
    assert ctl.transfer(b"pq") == b"XY"
    assert dev.received() == b"pq"


def test_listener_overflow_and_rearm():
    b = clone.Bus(clone.device(), spi=False)
    listener = clone.I2CListener(b.host, clone.TARGET["i2c_watch"], clone.CLONE["i2c_listen"], clone.SDA)
    for size in (2, 3):
        listener.buffer(size)
        ctl = b.go([("w", clone.ADDR, b"\x10")], 20)
        while not ctl.done:
            b.run(500)
        if size == 2:
            with pytest.raises(clone.Overrun):
                listener.read()
        else:
            assert listener.read() == ["S", (0xa0, True), (0x10, True)]


def test_modbus_bad_lengths_range_crc_and_mask_write():
    b, line, dev = modbus.device()
    dev.registers[15] = 0xabcd
    for command, code in [("000f 0002 04 1122 3344", 2), ("0000 0001 03 1122", 3),
                          ("0000 0000 00", 3), ("0000 0002 04 1122", 3)]:
        reply, _ = modbus.ask(b, line, dev, bytes.fromhex("11 10 " + command))
        error = bytes([17, 0x90, code])
        assert reply == error + modbus.crc16(error)
    command = bytes.fromhex("11 16 000f ff00 3456")
    assert not modbus.ask(b, line, dev, command, crc=bytes(2))[0]
    assert dev.registers == [0]*15 + [0xabcd]
    assert modbus.ask(b, line, dev, command)[0] == command + modbus.crc16(command)
    assert dev.registers[15] == 0xab56


def test_can_retry_limit_and_passive_boundary():
    for start, tries in [(0, 3), (120, 1)]:
        b, node = can.node()
        node.tec = start
        node.send(0x234, b"silent", retries=2)
        can.run(b, node, 600 * can.BIT)
        assert node.acked == [False] * tries
        assert not node.busy and node.tec == start + 8 * tries


def test_wiegand_half_read_and_bad_parity():
    from mimic.drivers.wiegand import card34
    p = assemble((EXAMPLES / "wiegand.pio").read_text())
    b = loopback()
    reader = WiegandReader(b.host, 0, p["wiegand_tx"], 0, 1e6)
    door = WiegandController(b.host, 1, p["wiegand_rx"], 0, 1e6, bits=34)
    b.run(200)
    for wrong in (0, 33, None):
        bits = card34(0xabcd, 0x9876)
        if wrong is not None:
            bits[wrong] ^= 1
        reader.send(bits)
        b.run(20000)
        assert door.cards() == []
        b.run(16000)
        assert door.cards() == [None if wrong is not None else (0xabcd, 0x9876)]


def test_target_buffer_short_read_and_overflow():
    b = clone.Bus(spi=False)
    dev = target.I2CTarget(b.host, target.PROGS, clone.SDA, target.ADDR)
    for replies, length, expected in [(b"unused", 1, b"u"), (b"x", 2, b"x\xff")]:
        dev.buffer(replies, 1)
        ctl = b.go([("r", target.ADDR, length)], 50)
        while not ctl.done:
            b.run(500)
        assert dev.received() == b""
        assert ctl.results == [expected]
    dev.buffer(b"", 2)
    ctl = b.go([("w", target.ADDR, b"abc")], 50)
    while not ctl.done:
        b.run(500)
    with pytest.raises(OverflowError):
        dev.received()


def test_spi_full_store():
    b, ctl, dev = spi.bench(half=8)
    payload = bytes(range(256)) * 2
    dev.buffer(payload, 512)
    assert ctl.transfer(payload[::-1]) == payload
    assert dev.received() == payload[::-1]


def test_modbus_largest_block():
    b, line, dev = modbus.device()
    dev.registers = [0] * 124
    data = bytes(range(246))
    header = bytes.fromhex("11 10 0001 007b")
    got, _ = modbus.ask(b, line, dev, header + bytes([246]) + data)
    assert got == header + modbus.crc16(header)
    assert dev.registers[1:] == [data[i] * 256 + data[i + 1] for i in range(0, 246, 2)]
    before = dev.registers.copy()
    got, _ = modbus.ask(b, line, dev, bytes.fromhex("11 10 0000 007c f8") + bytes(248))
    error = bytes.fromhex("11 90 03")
    assert got == error + modbus.crc16(error) and before == dev.registers
