# SPDX-License-Identifier: Apache-2.0
"""The DE10-Standard wrapper, tried in simulation before anybody has the
board on a desk.

What is real here: de10_mimic.v with the chip's Verilog inside it; the pin
numbers of the header as the README gives them; the SPI framing a Pico
would use (sw/board/pico_fpga.py does the same with its SPI peripheral); and
the two scripts a Pico would run, sw/board/selftest.py and
sw/board/usb_demo.py, unchanged.

What is not: the PLL (a stand-in that makes 24 MHz), Quartus, the FPGA's
pins as electrical things, the Pico, and the computer at the other end of
the USB cable, which is the modelled host of sw/mimic/peers_usb.py.

So this finds a wrong pin, a wrong polarity, a pad that is never released
or a script that does not fit the wrapper. It says nothing about timing or
about what Quartus makes of the files.
"""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer

try:                                 # cocotb 2.0
    from cocotb import bridge, resume
except ImportError:                  # cocotb 2.1 and later
    from cocotb.task import bridge, resume

from mimic import peers_usb
from mimic.host import Host
from mimic.spi import SpiBus

# header signals, by their GPIO[...] numbers (README, "The header")
CSN, SCK, MOSI, MISO = 0, 1, 2, 3
PAD0 = 10                            # chip GPIO k is GPIO[10 + k]
DP, DM, ATTACH = 2, 3, 6             # chip GPIOs of the USB demo: D+, D-, and the pad that feeds the pull-up
HALF_NS = 168                        # SCK at clk / 8, the fastest the README allows


class Board:
    def __init__(self, dut):
        self.dut = dut
        self.drive = self.drive_en = self.pull = self.pull_en = 0

    def _put(self):
        d = self.dut
        d.drive.value, d.drive_en.value = self.drive, self.drive_en
        d.pull.value, d.pull_en.value = self.pull, self.pull_en

    def out(self, pin, level):
        """Something outside drives this header pin."""
        self.drive = (self.drive & ~(1 << pin)) | (level << pin)
        self.drive_en |= 1 << pin
        self._put()

    def resistor(self, pin, level):
        """A resistor from this header pin to a level (None: taken away)."""
        self.pull_en = (self.pull_en & ~(1 << pin)) | ((level is not None) << pin)
        self.pull = (self.pull & ~(1 << pin)) | ((level or 0) << pin)
        self._put()

    def read(self, pin):
        """The level on a header pin: 0, 1, or None if nothing drives or pulls it."""
        c = str(self.dut.GPIO.value)[35 - pin]
        return {"0": 0, "1": 1}.get(c)

    async def xfer(self, tx):
        """One SPI transfer, mode 0, most significant bit first, as the Pico does it."""
        rx = bytearray()
        self.out(CSN, 0)
        await Timer(HALF_NS, unit="ns")
        for byte in tx:
            got = 0
            for bit in range(7, -1, -1):
                self.out(MOSI, (byte >> bit) & 1)
                await Timer(HALF_NS, unit="ns")
                self.out(SCK, 1)
                got = (got << 1) | (self.read(MISO) or 0)
                await Timer(HALF_NS, unit="ns")
                self.out(SCK, 0)
            rx.append(got)
        await Timer(HALF_NS, unit="ns")
        self.out(CSN, 1)
        await Timer(2 * HALF_NS, unit="ns")
        return bytes(rx)


async def power_up(dut):
    board = Board(dut)
    board.out(CSN, 1)
    board.out(SCK, 0)
    board.out(MOSI, 0)
    dut.KEY.value = 0b1110                       # KEY0 held down
    await Timer(2000, unit="ns")
    dut.KEY.value = 0b1111
    clk = dut.u_dut.clk
    await ClockCycles(clk, 10)
    assert str(dut.LEDR.value)[9 - 0] == "1", "LEDR0: the PLL should be locked"
    assert str(dut.LEDR.value)[9 - 2] == "1", "LEDR2: the chip should be out of reset"

    async def idle(n):
        await ClockCycles(clk, n)
    wait = resume(idle)
    bus = SpiBus(resume(board.xfer), lambda n: wait(n))
    return board, bus, Host(bus), clk


@cocotb.test()
async def selftest_through_the_header(dut):
    """sw/board/selftest.py, as it is, over the four SPI pins of the header:
    identity register, program memories written and read back, and bytes
    from a UART transmitter to a UART receiver through the loopback."""
    import selftest
    board, bus, host, clk = await power_up(dut)
    lines = []
    ok = await bridge(lambda: selftest.run(host, log=lambda *a: lines.append(" ".join(map(str, a)))))()
    for line in lines:
        dut._log.info("selftest: " + line)
    assert ok is True, lines
    assert "4 state machines" in lines[0], lines


@cocotb.test()
async def la_demo_through_the_header(dut):
    """sw/board/la_demo.py, as it is, over the four SPI pins of the header:
    the chip records a UART it sends itself, and the script reads the bytes
    back from the recording."""
    import la_demo
    board, bus, host, clk = await power_up(dut)
    lines = []
    ok = await bridge(lambda: la_demo.run(host, log=lambda *a: lines.append(" ".join(map(str, a)))))()
    for line in lines:
        dut._log.info("la_demo: " + line)
    assert ok is True, lines
    assert lines[0].startswith("896 samples") and "what was sent" in lines[-1], lines


@cocotb.test()
async def talk_demo_through_the_header(dut):
    """sw/board/talk_demo.py, as it is but for DALI's speed (sixteen times
    faster, to keep the simulation short): the chip's Verilog plays both
    ends of SPI, DMX512 and DALI through its loopback."""
    import talk_demo
    board, bus, host, clk = await power_up(dut)
    lines = []
    ok = await bridge(lambda: talk_demo.run(host, log=lambda *a: lines.append(" ".join(map(str, a))),
                                            dali_bps=19200))()
    for line in lines:
        dut._log.info("talk_demo: " + line)
    assert ok is True, lines
    assert len(lines) == 3 and all(line.endswith("correct") for line in lines), lines


@cocotb.test()
async def usb_demo_meets_a_computer(dut):
    """sw/board/usb_demo.py, as it is, with the pull-up resistor on chip
    GPIO6 (`attach=6`, "The pull-up on a pad" in the README). A modelled
    computer on header pins GPIO[12] and GPIO[13] waits for the pull-up,
    then does what a computer does with a new device: reset, descriptors, a
    new address, a configuration. It must get this device's descriptors.

    Then what Windows adds (which driver would the device like? WinUSB),
    and what the program sw/pc/usb_panel.py does: it reads the board's
    switches SW[4:0], which SW[9] has put on the chip's inputs, and sets
    the lights LEDR[9:5]."""
    import usb_demo
    from mimic.drivers.usb_panel import WinUsb
    board, bus, host, clk = await power_up(dut)
    dut.SW.value = (1 << 9) | 0b01101
    seen, lights = [], []

    def the_program(h):
        for name, request in (("read", [0xC0, 1, 0, 0, 0, 0, 2, 0]), ("write", [0x40, 2, 0b10110, 0, 0, 0, 0, 0]),
                              ("read", [0xC0, 1, 0, 0, 0, 0, 2, 0])):
            seen.append((name, (yield from peers_usb.control(h, 0x2C, request, tries=400))))
            lights.append(int(str(dut.LEDR.value)[:5], 2))      # LEDR[9:5]; (LEDR[1] is a counter no reset sets)
        yield from h.idle(20)
    # (resets of 600 bit times: far shorter than a real one, 15,000, but longer than this
    # driver takes for one round, so that it must notice both)
    usb = peers_usb.Host(peers_usb.one_after_the_other(
        peers_usb.enumerate_device(seen, 0x2C, reset_bits=600, tries=400),
        peers_usb.ms_os_queries(seen, 0x2C, tries=400), the_program), 16 * 1.0025)
    state = {"plugged": False, "floated": False}

    async def cable():
        """D+ and D- outside the FPGA: the computer's two 15 kOhm resistors to
        ground, the device's 1.5 kOhm from D- to the attach pad, and the
        computer's driver. A resistor loses against the FPGA's driver, and
        so does the computer's driver in this model, which is all right
        because the two never drive at once."""
        while True:
            await RisingEdge(clk)
            oe = int(dut.u_dut.uio_oe.value)
            supply = board.read(PAD0 + ATTACH)                       # the far end of the 1.5 kOhm resistor
            if supply is None:
                state["floated"] = True
            if supply == 1 and state["floated"]:
                state["plugged"] = True                              # D- has gone high: a low-speed device is there
            p, m = 0, 1 if supply == 1 else 0                        # nobody driving: the resistors decide
            if state["plugged"]:
                driven = (oe >> DP) & 3
                dev = (board.read(PAD0 + DP) or 0, board.read(PAD0 + DM) or 0) if driven else None
                p, m = usb.clock(dev)
            board.resistor(PAD0 + DP, p)
            board.resistor(PAD0 + DM, m)
    cocotb.start_soon(cable())

    class Done(Exception):
        pass

    def sleep_ms(ms):                    # the script's sleep, in simulated time: 300 clocks for its millisecond
        bus.idle(300 if ms == 1 else 2000)
        if usb.done:
            raise Done

    log = []

    def body():
        usb_demo._sleep_ms = sleep_ms
        try:
            usb_demo.run(host, attach=ATTACH, log=lambda *a: log.append(" ".join(map(str, a))))
        except Done:
            pass
    await bridge(body)()
    for line in log:
        dut._log.info("usb_demo: " + line)
    for step, result in seen:
        dut._log.info("computer: %s: %s" % (step, result.hex() if isinstance(result, bytes) else result))
    assert state["floated"], "the attach pad was never let go"
    assert usb.done, seen
    lang, name = bytes([4, 3, 0x09, 0x04]), usb_demo.string("Mimic")
    tables = WinUsb(usb_demo.GUID)
    assert seen == [
        ("device, first packet", usb_demo.DEVICE[:8]),
        ("set address", b""),
        ("device, two packets", usb_demo.DEVICE[:16]),
        ("device", usb_demo.DEVICE),
        ("configuration, 9 bytes", usb_demo.CONFIGURATION[:9]),
        ("configuration", usb_demo.CONFIGURATION),
        ("string 0", lang),
        ("string 1", name),
        ("device qualifier", "STALL"),
        ("set feature", "STALL"),
        ("set configuration", b""),
        ("get configuration", b"\x01"),
        ("string 0xEE", tables.string),
        ("compatible ID, head", tables.compatible[:16]),
        ("compatible ID", tables.compatible),
        ("properties, head", tables.properties[:10]),
        ("properties", tables.properties),
        ("read", bytes([0b01101, 0])),
        ("write", b""),
        ("read", bytes([0b01101, 0b10110])),
    ], seen
    assert lights == [0, 0b10110, 0b10110], lights
    assert all(2.0 <= t <= 6.5 for t in usb.turnaround), usb.turnaround
    assert log[0] == "waiting for the computer", log
    assert log[-2:] == ["the computer sets the lights: 10110", "the computer reads the switches: 01101"], log
    assert log.count("bus reset") == 2 and log.index("bus reset") == 1, log


@cocotb.test()
async def eth_demo_sends_udp(dut):
    """sw/board/eth_demo.py, as it is: two UDP packets to everybody, on
    header pins GPIO[14] (TD+) and GPIO[15] (TD-). What comes out of the
    pins is decoded as a network card would: Manchester at two clocks a bit,
    preamble, frame, CRC-32; and the frame is taken apart as a computer
    would: addresses, the IP header's checksum, the UDP lengths, the text.

    (The stand-in PLL makes 24 MHz where Ethernet wants 20 MHz. In a
    simulation that changes nothing: a bit is two clocks either way. And the
    link pulses, 2^18 clocks apart, are too far apart for a run this short;
    test/test.py and sw/tests/test_ethernet.py have them.)"""
    import struct
    import zlib

    import eth_demo
    board, bus, host, clk = await power_up(dut)
    TDP, TDM = PAD0 + 4, PAD0 + 5
    wave = []

    async def watch():
        while True:
            await RisingEdge(clk)
            wave.append((board.read(TDP), board.read(TDM)))
    cocotb.start_soon(watch())
    log = []

    def body():
        eth_demo._sleep_ms = lambda ms: bus.idle(3000)
        eth_demo.run(host, count=2, log=lambda *a: log.append(" ".join(map(str, a))))
    await bridge(body)()
    assert log == ["sent packet 0", "sent packet 1"], log

    frames, i = [], 0
    while i < len(wave) - 2:
        if wave[i] in ((0, 1), (1, 0)) and wave[i + 2][0] is not None:     # driven, the two lines opposite: a burst
            bits = []
            while wave[i][0] is not None and wave[i + 1][0] is not None and wave[i][0] != wave[i + 1][0] \
                    and wave[i][0] != wave[i][1] and wave[i + 1][0] != wave[i + 1][1]:
                bits.append(wave[i + 1][0])                               # a 1 is low, then high
                i += 2
            assert all(w == (1, 0) for w in wave[i:i + 6]), "the end of a frame is TD+ high for three bit times"
            assert wave[i + 8] == (None, None), "the pair must be let go after a frame"
            assert len(bits) % 8 == 0
            frames.append(bytes(sum(b << k for k, b in enumerate(bits[j:j + 8])) for j in range(0, len(bits), 8)))
            i += 8
        else:
            assert wave[i][0] in (None, 0) and wave[i][1] in (None, 0), "the pair rests low or undriven between frames"
            i += 1
    assert len(frames) == 2
    for n, raw in enumerate(frames):
        assert raw[:8] == bytes([0x55] * 7 + [0xD5])
        frame, fcs = raw[8:-4], raw[-4:]
        assert fcs == zlib.crc32(frame).to_bytes(4, "little")
        assert frame[:6] == b"\xff" * 6 and frame[6:12] == eth_demo.MAC and frame[12:14] == b"\x08\x00"
        ip = frame[14:34]
        total = sum(struct.unpack(">10H", ip))
        assert (total & 0xFFFF) + (total >> 16) == 0xFFFF, "IP header checksum"
        length = struct.unpack(">H", ip[2:4])[0]
        assert ip[9] == 17 and ip[12:16] == eth_demo.SOURCE and ip[16:20] == b"\xff" * 4
        sport, dport, ulen, _ = struct.unpack(">4H", frame[34:42])
        assert (sport, dport) == (eth_demo.PORT, eth_demo.PORT) and ulen == length - 20
        text = frame[42:14 + length]
        assert text == ("Hello from Mimic, packet %d\n" % n).encode(), text
        dut._log.info("computer: UDP from %s: %r" % (".".join(map(str, ip[12:16])), text))


@cocotb.test()
async def eth_ping_answers_a_computer(dut):
    """sw/board/eth_ping.py, as it is. A computer on the cable asks who has
    169.254.77.77 and then pings it. Its frames arrive on header pin
    GPIO[16] (the chip's GPIO6) with edges that fall where they fall against
    the chip's clock; the answers are taken from GPIO[14] and GPIO[15] and
    decoded as a network card would: Manchester, preamble, frame, CRC-32;
    then as a computer would: an ARP reply naming the chip's address, and
    an echo reply with good checksums and the data that was sent.

    The computer is as quick as the standard lets it be: its ping starts 96
    bit times after the last bit of the chip's ARP answer. The chip is
    listening again by then only because the driver frees the queue before
    the answer has left, and because SPI here runs at an eighth of the
    clock with no time lost in the host. A Pico running MicroPython is
    slower than that; see the limits in sw/board/eth_ping.py.

    (The stand-in PLL makes 24 MHz where this wants 40 MHz. In a simulation
    that changes nothing as long as the line keeps step: a bit is four
    clocks either way. Link pulses every 2^12 ticks here, 2^18 on a cable.)"""
    import struct
    import zlib

    from cocotb.utils import get_sim_time

    import eth_ping
    from mimic.peers_eth import Cable
    board, bus, host, clk = await power_up(dut)
    TDP, TDM, RDP = PAD0 + 4, PAD0 + 5, PAD0 + 6
    scale = 4 * 2 * 20.833 / 100.0                   # the cable's 100 ns bit is four clocks of the stand-in PLL
    board.out(RDP, 0)
    cable = Cable(seed=21)                           # here only the maker of edges
    wave = []

    async def watch():
        while True:
            await RisingEdge(clk)
            wave.append((board.read(TDP), board.read(TDM)))
    cocotb.start_soon(watch())

    async def play(frame, **how):
        first = len(cable.edges)
        cable.send(frame, **how)
        edges = cable.edges[first:]
        t0 = get_sim_time("ps") - (edges[0][0] - 9600.0) * scale * 1000      # the standard's gap after what was last on the cable
        for when, level in edges:
            wait = round(t0 + when * scale * 1000 - get_sim_time("ps"))
            if wait > 0:
                await Timer(wait, unit="ps")
            board.out(RDP, level)

    def frames():
        """What the chip has sent so far: its frames, and how many link pulses."""
        out, pulses, i = [], 0, 0
        while i < len(wave):
            if wave[i][0] is None:
                i += 1
                continue
            j = i
            while j < len(wave) and wave[j][0] is not None:
                j += 1
            burst = wave[i:j]
            i = j
            if burst == [(1, 0)] * 4:
                pulses += 1
                continue
            if j == len(wave):
                break                                # still going
            bits, k = [], 2                          # (low and low for a tick, then the preamble)
            while k + 4 <= len(burst):
                h = burst[k:k + 4]
                if not (h[0] == h[1] and h[2] == h[3] and h[0][0] != h[0][1] and h[2][0] != h[2][1] and h[0][0] != h[2][0]):
                    break
                bits.append(h[2][0])                 # a 1 is low, then high
                k += 4
            assert burst[k:] == [(1, 0)] * 12 + [(0, 0)] * 2, "the end of a frame is TD+ high for three bit times"
            raw = bytes(sum(b << n for n, b in enumerate(bits[m:m + 8])) for m in range(0, len(bits), 8))
            assert raw[:8] == bytes([0x55] * 7 + [0xD5]) and raw[-4:] == zlib.crc32(raw[8:-4]).to_bytes(4, "little")
            out.append(raw[8:-4])
        return out, pulses

    def sum16(data):
        total = sum(struct.unpack(">%dH" % (len(data) // 2), data))
        while total >> 16:
            total = (total & 0xFFFF) + (total >> 16)
        return total ^ 0xFFFF
    pc_mac, pc_ip = bytes.fromhex("3c22fb112233"), bytes([169, 254, 77, 1])
    arp = (b"\xff" * 6 + pc_mac + b"\x08\x06" + b"\x00\x01\x08\x00\x06\x04\x00\x01"
           + pc_mac + pc_ip + bytes(6) + eth_ping.IP + bytes(18))
    data = bytes(range(56))
    icmp = struct.pack(">BBHHH", 8, 0, 0, 0xBEEF, 1) + data
    icmp = icmp[:2] + struct.pack(">H", sum16(icmp)) + icmp[4:]
    head = struct.pack(">BBHHHBBH", 0x45, 0, 20 + len(icmp), 1, 0x4000, 64, 1, 0) + pc_ip + eth_ping.IP
    head = head[:10] + struct.pack(">H", sum16(head)) + head[12:]
    ping = eth_ping.MAC + pc_mac + b"\x08\x00" + head + icmp
    log = []

    def body():
        eth_ping.run(host, count=2, log=lambda *a: log.append(" ".join(a)), wait=lambda: bus.idle(200),
                     pulse_log2=12)
    script = cocotb.start_soon(bridge(body)())

    async def heard(n):
        for _ in range(4000):
            await ClockCycles(clk, 100)
            got, pulses = frames()
            if len(got) >= n:
                return got, pulses
        raise AssertionError("no answer from the chip")
    while frames()[1] < 2:                           # the link is up: two link pulses seen
        await ClockCycles(clk, 500)
    await play(arp, jitter=4, distortion=4)
    got, _ = await heard(1)
    reply = got[0]
    assert reply[:6] == pc_mac and reply[6:12] == eth_ping.MAC and reply[12:14] == b"\x08\x06"
    assert reply[14:22] == b"\x00\x01\x08\x00\x06\x04\x00\x02"
    assert reply[22:32] == eth_ping.MAC + eth_ping.IP and reply[32:42] == pc_mac + pc_ip
    dut._log.info("computer: 169.254.77.77 is at %s" % ":".join("%02x" % v for v in reply[22:28]))
    await play(ping, jitter=4)
    got, pulses = await heard(2)
    await script
    reply = got[1]
    assert reply[:6] == pc_mac and reply[6:12] == eth_ping.MAC and reply[12:14] == b"\x08\x00"
    assert sum16(reply[14:34]) == 0 and reply[26:30] == eth_ping.IP and reply[30:34] == pc_ip
    assert reply[34] == 0 and sum16(reply[34:98]) == 0 and reply[38:98] == icmp[4:]
    assert log == ["answered ARP from 169.254.77.1", "answered ping from 169.254.77.1"], log
    dut._log.info("computer: 64 bytes from 169.254.77.77: icmp_seq=1 (%d link pulses seen)" % pulses)
