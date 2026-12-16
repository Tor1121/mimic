# SPDX-License-Identifier: Apache-2.0
"""Pin-level tests for the design experiments. See docs/codex-experiment.md."""

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

from test import EXAMPLES, I2CWires, bridge, can_wires, record, start
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig


@cocotb.test()
async def can_mixed(dut):
    """Switch between the two CAN header lengths without a host write.
    Both eight-byte frames fit, one at a time, between SPI transactions."""
    from mimic import peers_can as can
    from mimic.asm import assemble
    from mimic.drivers.can import CanNode
    spi, bus, host = await start(dut)
    txd, rxd, bit = 4, 5, 24
    other = can.Node(bit * 1.002, mixed=True)
    cocotb.start_soon(can_wires(dut, other, txd, rxd))
    got, sent = [], []

    def body():
        node = CanNode(host, assemble((EXAMPLES / "can.pio").read_text()), txd, rxd,
                       clk_hz=24e6, bitrate=1e6, mixed=True)
        bus.idle(12 * bit)
        other.send_levels(can.frame29(0x1FFFFFFF, bytes(8)))
        bus.idle(180 * bit)
        got.extend(node.poll())
        other.send(0x123, bytes(range(8)))
        bus.idle(160 * bit)
        got.extend(node.poll())
        node.send(0x123, b"extended", extended=True)
        got.extend(node.poll())
        bus.idle(180 * bit)
        got.extend(node.poll())
        sent.extend(node.tx.acked)
        assert node.rx.own == 1 and node.rx.bad == 0

    await bridge(body)()
    assert other.acked == [True, True] and other.errors == []
    assert got == [(0x1FFFFFFF, bytes(8), False, True), (0x123, bytes(range(8)), False, False)]
    assert sent == [True] and other.heard == [(0x123, b"extended", False)]


@cocotb.test()
async def i2c_stretch(dut):
    """A full receiver delays the ACK, an empty sender delays bit seven.
    The controller releases SCL before the host starts its SPI transfer."""
    from mimic.asm import assemble
    from mimic.drivers.i2c_target import I2CTarget
    spi, bus, host = await start(dut)
    w = I2CWires(dut)
    cocotb.start_soon(w.run())
    await ClockCycles(dut.clk, 4)
    progs = assemble((EXAMPLES / "i2c_target.pio").read_text())
    target = await bridge(lambda: I2CTarget(host, progs, 0, 0x3A, stretch=True))()

    async def try_clock():
        w.sda = 1
        await w.half()
        w.scl = 1
        await ClockCycles(dut.clk, 1024)
        assert w.wire[1] == 0

    await w.begin()
    assert await w.write(0x3A << 1)
    for byte in range(4):
        assert await w.write(byte)
    for k in range(7, -1, -1):
        await w.bit((0x55 >> k) & 1)
    await try_clock()
    data = await bridge(target.received)()
    await w.half()
    assert w.wire == (0, 1)
    w.scl = 0
    await w.end()
    data += await bridge(target.received)()
    assert data == bytes([0, 1, 2, 3, 0x55])

    await w.begin()
    assert await w.write((0x3A << 1) | 1)
    await try_clock()
    await bridge(lambda: target.queue([0x53]))()
    await w.half()
    assert w.wire == (0, 1)
    w.scl = 0
    byte = 0
    for _ in range(7):
        byte = (byte << 1) | await w.bit(1)
    await w.bit(1)
    await w.end()
    assert byte == 0x53 and w.wire == (1, 1)


@cocotb.test()
async def onewire_search(dut):
    """Configure over SPI, then recover the entire 1-Wire code from the
    pad. One chip clock here is one microsecond on the 1-Wire bus."""
    from mimic.asm import assemble
    from mimic.drivers.onewire_device import OneWireDevice, rom_code
    spi, bus, host = await start(dut)
    master, line = 1, 1

    async def wire():
        nonlocal line
        while True:
            await FallingEdge(dut.clk)
            out, oe = int(dut.uio_out.value), int(dut.uio_oe.value)
            assert not (out & oe & 1)
            line = master & ~oe & 1
            dut.uio_in.value = line

    cocotb.start_soon(wire())
    rom = rom_code(0x28, 0xCA55AA123456)
    progs = assemble((EXAMPLES / "onewire_device.pio").read_text())
    dev = await bridge(lambda: OneWireDevice(host, 0, progs, 0, 1e6, rom, search=True))()

    async def slot(value=1):
        nonlocal master
        master = 0
        if value:
            await ClockCycles(dut.clk, 1)
            master = 1
            await ClockCycles(dut.clk, 14)
        else:
            await ClockCycles(dut.clk, 15)
        sample = line
        await ClockCycles(dut.clk, 45)
        master = 1
        await ClockCycles(dut.clk, 1)
        return sample

    master = 0
    await ClockCycles(dut.clk, 480)
    master = 1
    await ClockCycles(dut.clk, 80)
    assert not line
    await ClockCycles(dut.clk, 400)
    assert line
    for k in range(8):
        await slot((0xF0 >> k) & 1)
    found = 0
    for k in range(64):
        answer = await slot()
        assert await slot() != answer
        await slot(answer)
        found |= answer << k
    assert found.to_bytes(8, "little") == rom
    assert await bridge(dev.commands)() == [0xF0]


@cocotb.test()
async def crc_start_words_over_spi(dut):
    """Either set can be selected and started in the same SET PINS."""
    _, bus, host = await start(dut)

    def check():
        host.sm_init(0, SMConfig().set_set_pins(24, 3).set_crc())
        host.crc_config(0, 24, 0x5D6DCB, init=0xFEDCBA)
        host.crc_config(1, 11, 0x385, init=0x01A, send_inverted=True)
        assert bus.read(R.CRC_CTRL) == 0x604
        assert bus.read(R.CRC_INIT_A) == bus.read(R.CRC_INIT_B) == 0  # write only
        for bank, word in [(1, 0x01A << 21), (0, 0xFEDCBA00), (1, 0x01A << 21)]:
            host.sm_exec(0, 0xE001 | (bank << 2))
            assert bus.read(R.CRC_REG) == word
            host.sm_exec(0, 0xE000)
        host.crc_config(0, 24, 0x5D6DCB, init_ones=True)
        assert bus.read(R.CRC_CTRL) == 0x601
        host.sm_exec(0, 0xE001)
        assert bus.read(R.CRC_REG) == 0xFFFFFF00
    await bridge(check)()


@cocotb.test()
async def watchdog_counts_machine_ticks(dut):
    """A non-power-of-two timeout measured at an output pin."""
    _, bus, host = await start(dut)
    samples = []
    cocotb.start_soon(record(dut, 4, samples))

    def body():
        prog = assemble_one(".program waitlimit\n set pins, 1\n wait 1 pin 0\n jmp 0\n"
                            "public late:\n set pins, 0\ndone:\n jmp done")
        host.load_program(prog, 1)
        cfg = SMConfig.for_program(prog).set_set_pins(12, 1).set_in_pins(0)
        cfg.set_clkdiv_int_frac(3).set_watchdog_ticks(prog.public["late"], 37)
        host.sm_init(1, cfg)
        host.set_enabled(2)
        bus.idle(200)
        assert bus.read(R.FDEBUG) & (1 << (R.FDEBUG_WDT_LSB + 1))
    await bridge(body)()
    assert sum(samples) == (1 + 37) * 3


@cocotb.test()
async def pull_peek_over_spi(dut):
    """Peek twice, shift in between, consume once. Compare through RX."""
    _, bus, host = await start(dut)

    def body():
        prog = assemble_one("""
        .program copies
            pull peek
            out isr, 12
            push block
            pull peek
            mov isr, osr
            push block
            pull block
            mov isr, osr
            push block
        """)
        host.load_program(prog, 3)
        cfg = SMConfig.for_program(prog).set_tx_peek().set_out_shift(True, False, 32)
        host.sm_init(3, cfg)
        host.set_enabled(8)
        for word in (0x1234ABCD, 0xFFEEDDAA):
            assert bus.read(R.FDEBUG) & (1 << (R.FDEBUG_TXSTALL_LSB + 3))
            host.put(3, word)
            assert [host.get(3) for _ in range(3)] == [word & 0xFFF, word, word]
            assert host.tx_level(3) == host.rx_level(3) == 0
    await bridge(body)()


async def _start_usb(dut, addr, peer, retry=False, interrupt_in=None):
    from cocotb.clock import Clock
    from test import SpiMaster, cycles, resume
    from mimic.asm import assemble
    from mimic.drivers.usb_device import UsbDevice
    from mimic.host import Host
    from mimic.spi import SpiBus

    # 48 MHz to the nearest even number of picoseconds. Use the real
    # direction bits and drive the next sample on the falling edge.
    dp, dm = 6, 5
    pair = (1 << dp) | (1 << dm)
    dut.ena.value = 1
    dut.rst_n.value = 0
    dut.uio_in.value = 1 << dp
    spi = SpiMaster(dut, clk_per_half=5)
    cocotb.start_soon(Clock(dut.clk, 20834, unit="ps").start())
    await ClockCycles(dut.clk, 6)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 6)
    wait = resume(cycles)
    host = Host(SpiBus(resume(spi.xfer), lambda n: wait(dut, n)))
    programs = assemble((EXAMPLES / "usb_device.pio").read_text())
    dev = await bridge(lambda: UsbDevice(host, programs, dp, 48_000_000, addr, full_speed=True,
                                         retry=retry, interrupt_in=interrupt_in))()

    async def transfers():
        for _ in range(60_000):
            await FallingEdge(dut.clk)
            oe = int(dut.uio_oe.value) & pair
            assert oe in (0, pair)
            out = int(dut.uio_out.value)
            driven = (out >> dm & 1, out >> dp & 1) if oe else None
            state = peer.clock(driven)
            if oe:
                assert state == (0, 1)
            minus, plus = driven or state
            dut.uio_in.value = (plus << dp) | (minus << dm)
            if peer.done:
                return
        assert False, "USB transaction timed out"

    return dev, cocotb.start_soon(transfers())


@cocotb.test()
async def full_speed_usb_over_spi(dut):
    """A host reads eight bytes on D+ and D− while SPI services the queue."""
    from mimic import peers_usb as usb
    addr = 37
    request = bytes([0xC0, 1, 0, 0, 0, 0, 8, 0])
    answer = bytes([0xFF, 0xF8, 0, 0x7F, 0x01, 0xFE, 0xFF, 0xFF])
    log = []
    peer = usb.Host(usb.control_read(log, request, addr, max_in=100), 4 * 0.9995, 4)
    dev, wire = await _start_usb(dut, addr, peer)

    def service():
        for _ in range(80):
            msg = dev.request()
            if msg is not None:
                assert msg == ("SETUP", request)
                dev.queue("DATA1", answer)
                return
        assert False, "SETUP was not delivered"

    await bridge(service)()
    await wire
    assert await bridge(dev.request)() == ("OUT", b"")
    assert log[0] == ("setup", usb.handshake("ACK"))
    assert log[-1] == ("status", usb.handshake("ACK"))
    assert log[-2] == ("in", usb.data("DATA1", answer))
    assert len(log) > 3 and all(a == ("in", usb.handshake("NAK")) for a in log[1:-2])
    assert not peer.babble and 2 <= min(peer.turnaround) <= max(peer.turnaround) <= 7.5


@cocotb.test()
async def usb_retry_over_spi(dut):
    """Ignore a full-speed IN response. Accept it on the next attempt."""
    from mimic import peers_usb as usb
    addr = 57
    payload = b"one more"
    log = []

    def client(h):
        yield from h.idle(30)
        for attempt in range(2):
            for _ in range(100):
                yield from h.send(usb.token("IN", addr, 0))
                got = yield from h.receive()
                log.append(got)
                if got != usb.handshake("NAK"):
                    break
                yield from h.idle(12)
            assert got == usb.data("DATA1", payload)
            yield from h.idle(23 if attempt == 0 else 3)
        yield from h.send(usb.handshake("ACK"))
        yield from h.idle(64)
        yield from h.send(usb.token("IN", addr, 0))
        assert (yield from h.receive()) == usb.handshake("NAK")

    peer = usb.Host(client, 4 * 1.0005, 4)
    dev, wire = await _start_usb(dut, addr, peer, retry=True)

    def service():
        dev.queue("DATA1", payload)
        for _ in range(45):
            if dev.sent():
                return
        assert False, "ACK timeout"

    await bridge(service)()
    await wire
    assert log.count(usb.handshake("NAK")) >= 2
    assert not peer.babble and 2 <= min(peer.turnaround) <= max(peer.turnaround) <= 7.5


@cocotb.test()
async def usb_report_over_spi(dut):
    """Poll two endpoints while SPI fills their independent queues."""
    from mimic import peers_usb as usb
    addr = 55
    report = b"\x02\0\x04\0\0\0\0\0"
    ctrl = b"endpoint"
    nak = usb.handshake("NAK")
    messages = []

    def client(h):
        yield from h.idle(60)
        for _ in range(110):
            # Endpoint 2 can be polled throughout the store writes.
            yield from h.send(usb.token("IN", addr, 2))
            response = yield from h.receive()
            messages.append(response)
            if response == usb.data("DATA0", report):
                break
            assert response == nak
            yield from h.idle(12)
        else:
            raise AssertionError("no report")
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))
        for endpoint, data in [(2, nak), (0, usb.data("DATA1", ctrl))]:
            yield from h.idle(12)
            yield from h.send(usb.token("IN", addr, endpoint))
            assert (yield from h.receive()) == data
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))

    peer = usb.Host(client, 4 * 0.9995, 4, jitter=0.16, seed=11)
    dev, wire = await _start_usb(dut, addr, peer, interrupt_in=2)
    await bridge(lambda: dev.queue("DATA1", ctrl))()
    await bridge(lambda: dev.interrupt.queue(report))()
    await wire
    assert len(messages) > 2 and not peer.babble
    assert await bridge(dev.interrupt.sent)()
    assert await bridge(dev.sent)()
    assert 2 <= min(peer.turnaround) <= max(peer.turnaround) <= 7.5


@cocotb.test()
async def cjtag_over_spi(dut):
    """Set up the target over SPI and stop the scan clock in both phases."""
    from mimic.drivers.cjtag import CjtagTarget

    _, _, host = await start(dut)
    code = 0x80A71CF1
    dut.uio_in.value = 2
    await bridge(lambda: CjtagTarget(host, tckc=0, tmsc=1, idcode=code))()
    await FallingEdge(dut.clk)

    async def hold(clk, value, ticks=10):
        dut.uio_in.value = clk | value << 1
        await ClockCycles(dut.clk, ticks)
        await FallingEdge(dut.clk)
        assert int(dut.uio_oe.value) == 0

    async def drive(bit):
        await hold(0, bit)
        await hold(1, bit)

    await hold(1, 1)
    for i in range(10):
        await hold(1, i & 1, 6)
    for _ in range(24):
        await drive(1)
    await drive(0)
    for i in range(7):
        await hold(1, 1 - (i & 1), 6)
    for bit in "001100010000":
        await drive(int(bit))

    async def scan(tms, value=0):
        reply = 0
        for i, mode in enumerate(tms):
            await drive(1 ^ (value >> i & 1))
            await drive(mode)
            # Release TMSC and lower TCKC. Stop in the TDO slot.
            dut.uio_in.value = mode << 1
            await ClockCycles(dut.clk, 10 if i % 3 else 125)
            await FallingEdge(dut.clk)
            assert int(dut.uio_oe.value) == 2
            bit = int(dut.uio_out.value[1])
            reply |= bit << i
            dut.uio_in.value = 1 | bit << 1
            await ClockCycles(dut.clk, 3)
            await FallingEdge(dut.clk)
            assert int(dut.uio_oe.value) == 2 and int(dut.uio_out.value[1]) == bit
            await ClockCycles(dut.clk, 1)
            await FallingEdge(dut.clk)
            assert int(dut.uio_oe.value) == 0
            await hold(1, bit, 150 if i % 4 == 1 else 6)
        return reply

    await scan([1, 0, 0])
    assert await scan([0] * 31 + [1]) == code
    await scan([1, 0, 1, 1, 0, 0])
    assert await scan([0, 1], 3) == 1
    await scan([1, 0, 1, 0, 0])
    assert await scan([0] * 7 + [1], 0x37) == 0x6e


@cocotb.test()
async def usb_address_over_spi(dut):
    """Answer every status IN while SPI changes the address for reports."""
    from mimic import peers_usb as usb
    from mimic.drivers.usb_device import Control

    addr = 21
    packet = b"keyboard"

    def client(h):
        yield from h.idle(32)
        setup = [0, 5, addr, 0, 0, 0, 0, 0]
        assert (yield from usb.control(h, 0, setup, gap=3, tries=150)) == b""
        for old, expected in [(0, None), (addr, usb.handshake("NAK"))]:
            yield from h.idle(5)
            yield from h.send(usb.token("IN", old, 1))
            assert (yield from h.receive()) == expected
        for _ in range(70):
            yield from h.idle(4)
            yield from h.send(usb.token("IN", addr, 1))
            got = yield from h.receive()
            if got != usb.handshake("NAK"):
                break
        assert got == usb.data("DATA0", packet)
        yield from h.idle(3)
        yield from h.send(usb.handshake("ACK"))

    peer = usb.Host(client, 4 * 1.0005, 4, jitter=0.16, seed=13)
    dev, wire = await _start_usb(dut, 0, peer, interrupt_in=1)

    def configure():
        control = Control(dev, {})
        for _ in range(10):
            control.poll()
            if dev.addr == addr:
                dev.interrupt.queue(packet)
                return
        assert False, "new address never took effect"

    await bridge(configure)()
    await wire
    assert await bridge(dev.interrupt.sent)()
    assert not peer.babble and 2 <= min(peer.turnaround) <= max(peer.turnaround) <= 7.5


@cocotb.test()
async def usb_completion_over_spi(dut):
    """An OUT token inside a damaged SETUP cannot end a control transfer."""
    import struct
    from mimic import peers_usb as usb
    from mimic.drivers.usb_device import token_word

    addr = 44
    payload = struct.pack("<BBHI", 0xc0, 0x41, 1, token_word("OUT", addr))

    def client(h):
        yield from h.idle(24)
        for bad in (True, False):
            yield from h.send(usb.token("SETUP", addr, 0))
            yield from h.idle(3)
            data = usb.data("DATA0", payload)
            if bad:
                data[-1] ^= 1
            yield from h.send(data)
            assert (yield from h.receive()) == (None if bad else usb.handshake("ACK"))
            # Give the SPI host time to see the provisional payload words.
            yield from h.idle(2500)

    peer = usb.Host(client, 4, 4)
    dev, wire = await _start_usb(dut, addr, peer)

    def service():
        events = []
        for _ in range(150):
            if peer.done:
                return events
            msg = dev.request()
            if msg is not None:
                events.append(msg)
        assert False, "peer did not finish"

    assert await bridge(service)() == [("SETUP", payload)]
    await wire
    assert len(peer.turnaround) == 1 and 2 <= peer.turnaround[0] <= 7.5
    assert not peer.babble
