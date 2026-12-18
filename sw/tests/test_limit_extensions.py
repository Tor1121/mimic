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
from mimic.drivers.usb_keyboard import Keyboard, report
from mimic.drivers.wiegand import WiegandController, WiegandReader
from mimic.drivers.z80_ram import Z80Ram
from test_small_drivers import loopback
from test_usb_full_speed import Pair
from test_usb_reports import poll
from util import Bench, EXAMPLES, example


def test_last_write_nack_then_recovery():
    class Refuse(i2c.I2CSlave):
        def _falling(self):
            if self.phase == "write" and self.bits == 8 and self.shift == 0xee:
                self.sda_out = 1
            else:
                super()._falling()

    b = i2c.I2CBench(clkdiv=3)
    b.slave = Refuse(i2c.ADDR)
    result = b.master.write_blocking(i2c.ADDR, [1, 0xee])
    b.run(500)
    assert b.events()[-2:] == [(0xee, False), "P"]
    assert result == -1
    assert b.master.write_blocking(i2c.ADDR, [1, 0xab]) == 0
    assert b.master.write_read_blocking(i2c.ADDR, [1], 1) == [0xab]


def test_short_press_behind_an_unread_report():
    levels = 0

    def script(h):
        nonlocal levels
        yield from usb.enumerate_device([], 37, reset_bits=128)(h)
        for levels in (0, 1, 0, 6, 0):
            yield from h.idle(128)
        for n, value in enumerate((0, 1, 0, 6, 0)):
            yield from poll(h, 37, 1, usb.data("DATA%d" % (n & 1), report(value)), gap=128)
        yield from poll(h, 37, 1, usb.handshake("NAK"), gap=128)

    wire = Pair(script, interrupt_in=1)
    keys = Keyboard(wire.device, 0x1234, 1)

    class Service:
        def poll(self):
            keys.poll(levels, 0)

    wire.run(Service(), every=48, limit=200000)


def test_can_retry_after_missing_ack():
    peer = can.can.Node(can.BIT, ack=False)
    bus, node = can.node(peer)
    node.send(0x123, b"again", retries=1)
    for _ in range(250):
        bus.sim.run(100)
        node.poll()
        if node.acked:
            peer.ack = True
    assert node.acked == [False, True]
    assert node.errors == ["ack"] and node.tec == 7 and not node.busy
    assert peer.heard[-1] == (0x123, b"again", False)


def test_z80_never_drives_previous_data():
    b = Bench()
    b.pads_in = 7 << 8
    ram = Z80Ram(b.host, bytes(range(32)))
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


def test_target_beyond_four_bytes():
    b = clone.Bus(spi=True)
    dev = target.I2CTarget(b.host, target.PROGS, clone.SDA, target.ADDR)
    data = bytes(range(24))
    dev.queue(data[::-1])
    ctl = b.go([("w", target.ADDR, data), ("r", target.ADDR, len(data))], 50)
    while not ctl.done:
        b.run(1000)
    assert dev.received() == data
    assert ctl.results == [len(data), data[::-1]]


def test_listener_without_host_visits():
    b = clone.Bus(clone.device())
    listener = clone.I2CListener(b.host, clone.TARGET["i2c_watch"], clone.CLONE["i2c_listen"], clone.SDA)
    ctl = b.go(clone.SCRIPT, 20)
    while not ctl.done:
        b.run(1000)
    assert listener.read() == [event for event in b.events() if event != "P"]
    assert not listener.read() and not any(b.oe)


def test_spi_packet_without_host_service():
    b, controller, dev = spi.bench(half=8)
    data = bytes(range(64))
    dev.queue(data[::-1])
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
    bus = mdio.Mdio(b.host, 1, example("mdio"), mdio.MDC, mdio.MDIO, mdio.RATE)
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
