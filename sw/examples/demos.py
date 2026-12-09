#!/usr/bin/env python3
"""Six demonstrations on the software model of the chip. Python 3 is all
they need.

    cd sw
    python3 examples/demos.py                 # all six
    python3 examples/demos.py usb can         # some of them
    python3 examples/demos.py --vcd out       # also write a waveform file for each into out/

    uart      the four-instruction transmitter sends "Hi"
    usb       a modelled computer finds a low-speed USB device and reads its descriptors
    can       a frame from another node is acknowledged; a frame of ours is acknowledged by it
    ethernet  a modelled computer asks for the chip's address and pings it
    bridge    a lighting desk (DMX512) drives an LED strip through the chip, with no host
    clone     the chip listens to an I2C device, then answers in its place

In each, the other end of the wire is a model written from the protocol's
specification, apart from the programs it talks to (mimic/peers*.py), and it
is that model which says whether the chip spoke the protocol. Each demo
prints what the other end made of it and stops with an error if that is not
what was sent.

The pictures in docs/demo.md are drawn from these very runs by
docs/img/make_waves.py.
"""
import pathlib
import struct
import sys
import zlib

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW))
sys.path.insert(0, str(SW / "board"))

from mimic import peers_can, peers_usb                      # noqa: E402
from mimic.asm import assemble, assemble_one                # noqa: E402
from mimic.drivers.can import CanNode                       # noqa: E402
from mimic.drivers.dmx import DmxToLeds                     # noqa: E402
from mimic.drivers.usb_device import Control, UsbDevice     # noqa: E402
from mimic.host import SMConfig                             # noqa: E402
from mimic.drivers.i2c_clone import I2CClone, I2CListener, learn   # noqa: E402
from mimic.peers import I2CController, I2CSlave, decode_i2c, decode_leds, dmx_line   # noqa: E402
from mimic.peers_eth import Cable                           # noqa: E402
from mimic.sim import Sim                                   # noqa: E402

EXAMPLES = pathlib.Path(__file__).parent


def program(name):
    return assemble_one((EXAMPLES / (name + ".pio")).read_text())


def programs(name):
    return assemble((EXAMPLES / (name + ".pio")).read_text())


class Picture:
    """What docs/img/make_waves.py draws: wires, sample by sample, and the
    stretches worth naming. `rows`: [(name, samples)]. `spans`: [(first
    sample, one past the last, label, kind)], kind being "them" (the other
    end), "us" (the chip) or "note". `clocks`: how many chip clocks a sample
    is; `clk_hz`: the clock."""

    def __init__(self, title, rows, spans, clk_hz, foot=""):
        self.title, self.rows, self.spans, self.clk_hz, self.foot = title, rows, spans, clk_hz, foot


# ---- 1. UART -------------------------------------------------------------------
def uart(say=print):
    """The transmitter of the README: four instructions, eight ticks a bit."""
    clk, baud, pin, text = 24e6, 1_000_000, 12, b"Hi"
    per_bit = round(clk / baud)                      # 24 clocks: a tick is 3 clocks
    sim = Sim()
    host = sim.host
    prog = program("uart_tx")
    host.load_program(prog, 0)
    cfg = SMConfig.for_program(prog)
    cfg.set_out_shift(True, False, 32)
    cfg.set_out_pins(pin, 1).set_sideset_pins(pin)
    cfg.set_clkdiv(clk / (8 * baud))
    host.sm_init(0, cfg)
    host.set_enabled(1)
    sim.run(2 * per_bit)
    begin = len(sim.out)
    for byte in text:
        host.put(0, byte)
    sim.run(len(text) * 10 * per_bit + 4 * per_bit)
    line = sim.wave(pin)[begin - per_bit:]

    got, i = [], 1                                   # a receiver: find a start bit, look at the middle of each bit
    starts = []
    while i < len(line) - 10 * per_bit:
        if line[i - 1] == 1 and line[i] == 0:
            starts.append(i)
            mid = i + per_bit // 2
            got.append(sum(line[mid + (k + 1) * per_bit] << k for k in range(8)))
            assert line[mid + 9 * per_bit] == 1, "no stop bit"
            i = mid + 9 * per_bit
        else:
            i += 1
    say("sent %r; a receiver at %d baud read %r" % (text, baud, bytes(got)))
    assert bytes(got) == text

    spans = []
    for s, byte in zip(starts, text):
        spans.append((s, s + per_bit, "start", "note"))
        spans.append((s + per_bit, s + 9 * per_bit, "'%s' = 0x%02X, low bit first" % (chr(byte), byte), "us"))
        spans.append((s + 9 * per_bit, s + 10 * per_bit, "stop", "note"))
    pic = Picture("UART: the four-instruction program sends \"Hi\" at 1 Mbit/s", [("TX", line)], spans, clk,
                  "each bit is 8 ticks of the program: one OUT and one JMP with 6 ticks of delay")
    return sim, {pin: "tx"}, pic


# ---- 2. USB --------------------------------------------------------------------
USB_DEVICE = bytes([18, 1, 0x10, 0x01, 0xFF, 0, 0, 8, 0x09, 0x12, 0x01, 0x00, 0x00, 0x01, 1, 2, 0, 1])
USB_CONFIGURATION = bytes([9, 2, 18, 0, 1, 1, 0, 0x80, 50, 9, 4, 0, 0, 0, 0xFF, 0, 0, 0])


def usb_string(text):
    raw = text.encode("utf-16-le")
    return bytes([2 + len(raw), 3]) + raw


USB_DESCRIPTORS = {(1, 0): USB_DEVICE, (2, 0): USB_CONFIGURATION, (3, 0): bytes([4, 3, 0x09, 0x04]),
                   (3, 1): usb_string("Mimic"), (3, 2): usb_string("protocol emulator")}


def usb(say=print):
    """A low-speed USB device on the four machines. A computer (modelled:
    mimic/peers_usb.py) resets the bus, reads the descriptors, gives the
    device an address and configures it, as a real one does with a device
    it has just found. Every answer has to begin within 6.5 bit times of
    the end of the computer's packet; the host of the chip, on the far side
    of a slow serial link, is asked only now and then."""
    dp, dm, bit, clk = 2, 3, 16, 24e6
    log, seen, state = [], [], {}
    pc = peers_usb.Host(peers_usb.enumerate_device(log, 0x2C), bit * 1.0025)     # the computer's clock is 0.25% off ours

    def pads():
        model = state.get("model")
        dev = [None, None]
        if model is not None:
            for k, pad in enumerate((dp, dm)):
                if (model.pads_oe >> pad) & 1:
                    dev[k] = (model.pads_out >> pad) & 1
        driven = dev[0] is not None or dev[1] is not None
        if "ready" in state:
            p, m = pc.clock((dev[0] or 0, dev[1] or 0) if driven else None)
        else:
            p, m = 0, 1                              # the bus rests while the chip is being set up
        p = dev[0] if dev[0] is not None else p
        m = dev[1] if dev[1] is not None else m
        seen.append((p, m, int(driven)))
        return (p << dp) | (m << dm)

    sim = Sim(pads=pads)
    state["model"] = sim.model
    dev = UsbDevice(sim.host, programs("usb_device"), dp, clk_hz=clk, addr=0)
    ep0 = Control(dev, USB_DESCRIPTORS)
    state["ready"] = True
    del seen[:]
    polls = 0
    while not pc.done and len(seen) < 600_000:
        sim.run(640)                                 # the host looks every forty bit times
        ep0.poll()
        polls += 1
    assert pc.done and not pc.babble

    want = {"device": USB_DEVICE, "configuration": USB_CONFIGURATION, "string 1": usb_string("Mimic"),
            "set address": b"", "set configuration": b"", "get configuration": b"\x01",
            "device qualifier": "STALL"}
    for step, result in log:
        if step in ("device", "configuration", "string 0", "string 1"):
            shown = result.hex(" ")
        else:
            shown = {b"": "done"}.get(result, result if isinstance(result, str) else result.hex(" "))
        say("%-24s %s" % (step + ":", shown))
        if step in want:
            assert result == want[step], (step, result)
    name = dict(log)["string 1"][2:].decode("utf-16-le")
    say("the computer read the name %r; address %#x, configuration %d" % (name, dev.addr, ep0.configuration))
    say("answers began %.1f to %.1f bit times after the computer's packet (USB allows up to 6.5); "
        "the chip's host looked %d times in %d bit times"
        % (min(pc.turnaround), max(pc.turnaround), polls, len(seen) // bit))
    assert name == "Mimic" and dev.addr == 0x2C and ep0.configuration == 1
    assert all(2.0 <= t <= 6.5 for t in pc.turnaround)

    # the picture: the first exchange in which the chip answers (SETUP token, the request, the chip's ACK)
    first = next(i for i, s in enumerate(seen) if s[2])
    last = next(i for i in range(first, len(seen)) if not seen[i][2])
    i = first
    while seen[i][:2] != (0, 0) or seen[i - 4 * bit][:2] != (0, 0):
        i -= 1                                       # back to the reset: both lines low for a long time
    packets = []
    for _ in range(2):                               # forward again, over the computer's two packets
        while seen[i][:2] in ((0, 0), (0, 1)):
            i += 1                                   # a packet begins when the lines leave their rest
        begin = i
        while seen[i][:2] != (0, 0):
            i += 1
        while seen[i][:2] == (0, 0):
            i += 1                                   # ... and ends with both low for two bit times
        packets.append((begin, i))
    answer = next(i for i in range(first, last) if seen[i][0])
    a, b = packets[0][0] - 4 * bit, last + 5 * bit
    cut = seen[a:b]
    spans = [(packets[0][0] - a, packets[0][1] - a, "computer: SETUP token", "them"),
             (packets[1][0] - a, packets[1][1] - a, "computer: the request, 8 bytes and their CRC-16", "them"),
             (answer - a, last - a, "chip: ACK", "us"),
             (packets[1][1] - a, answer - a, "", "gap")]
    wait = (answer - packets[1][1]) / (bit * 1.0025)
    assert abs(wait - pc.turnaround[0]) < 0.2, (wait, pc.turnaround[0])
    pic = Picture("USB, low speed (1.5 Mbit/s): the computer's first request and the chip's answer",
                  [("D+", [s[0] for s in cut]), ("D-", [s[1] for s in cut])], spans, clk,
                  "the chip checked the address and the CRC-16 by itself and answered %.1f bit times after the "
                  "request ended; nothing was asked of its host in between" % wait)
    return sim, {dp: "dp", dm: "dm"}, pic


# ---- 3. CAN --------------------------------------------------------------------
def can_fields(ident, data):
    """Where the fields of a frame lie on the bus, in bit times from the
    start bit, stuff bits counted: [(first, one past the last, name)], and
    the places of the stuff bits."""
    body = peers_can.fields(ident, data)
    body += peers_can.msb_first(peers_can.crc15(body), 15)
    where, stuffed, run, last, at = [], [], 0, None, 0
    for b in body:
        where.append(at)
        at += 1
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            stuffed.append(at)
            at += 1
            last ^= 1
            run = 1
    where.append(at)
    n = len(data)
    marks = [(0, 1, "start"), (1, 12, "identifier 0x%03X" % ident), (12, 15, ""), (15, 19, "length %d" % n)]
    if n:
        marks.append((19, 19 + 8 * n, "data " + data.hex(" ")))
    marks.append((19 + 8 * n, 34 + 8 * n, "CRC-15"))
    out = [(where[a], where[b], name) for a, b, name in marks]
    end = where[-1]
    return out, stuffed, end                         # then: CRC delimiter, ACK slot, ACK delimiter, 7 bits of end of frame


def can(say=print):
    """A CAN node on three machines, at 1 Mbit/s, with another node on the
    bus (modelled: mimic/peers_can.py) whose clock is 0.5% off. The other
    node sends a frame: the chip has to check its CRC-15 as it arrives and
    pull the bus low in the one bit time after it, the ACK slot. Then the
    chip sends one, and the other node acknowledges it."""
    txd, rxd, bit, clk = 4, 5, 24, 24e6
    other = peers_can.Node(bit * 1.005)
    seen, state = [], {"level": 1}

    def pads():
        m = state.get("model")
        ours = 1
        if m is not None and (m.pads_oe >> txd) & 1:
            ours = (m.pads_out >> txd) & 1           # a transceiver pulls the bus low when TXD is low
        theirs = other.clock(state["level"])
        state["level"] = ours & theirs
        seen.append((ours, theirs, state["level"]))
        return (state["level"] << rxd) | (ours << txd)

    sim = Sim(pads=pads)
    state["model"] = sim.model
    node = CanNode(sim.host, programs("can"), txd, rxd, clk_hz=clk, bitrate=clk / bit)
    sim.run(bit * 12)
    theirs, ours = (0x123, bytes([0xC0, 0xFF, 0xEE])), (0x456, b"Mimic")
    got = []

    def run(clocks):
        for _ in range(clocks // 100):
            sim.run(100)
            got.extend(node.poll())

    start = len(seen)
    other.send(*theirs)
    run(bit * 140)
    node.send(*ours)
    run(bit * 180)
    say("the other node sent identifier %#x, data %s" % (theirs[0], theirs[1].hex(" ")))
    say("  the chip's host read  %s" % ["%#x: %s" % (i, d.hex(" ")) for i, d, _ in got])
    say("  the other node saw its frame acknowledged: %s" % other.acked)
    say("the chip sent identifier %#x, data %r" % ours)
    say("  the other node heard  %s and found nothing wrong with it" % [(hex(i), d) for i, d, _ in other.heard])
    assert got == [theirs + (False,)] and other.acked == [True]
    assert other.heard == [ours + (False,)] and not other.errors

    first = next(i for i in range(start, len(seen)) if seen[i][1] == 0)
    fields, stuffed, end = can_fields(*theirs)
    nb = bit * 1.005
    a = first - 3 * bit
    b = first + round((end + 11) * nb)
    cut = seen[a:b]

    def at(k):
        return round(first - a + k * nb)

    spans = [(at(f), at(t), name, "them") for f, t, name in fields]
    spans += [(at(k), at(k + 1), "s", "stuff") for k in stuffed]
    spans.append((at(end + 1), at(end + 2), "ACK by the chip", "us"))
    spans.append((at(end + 3), at(end + 10), "end of frame", "note"))
    pic = Picture("CAN at 1 Mbit/s: another node's frame, acknowledged by the chip",
                  [("bus", [s[2] for s in cut]), ("the other node", [s[1] for s in cut]),
                   ("the chip's TXD", [s[0] for s in cut])], spans, clk,
                  "s: stuff bits, which the chip removes. The CRC is checked as the bits arrive, so the verdict "
                  "is ready one bit time (1 microsecond) later, in the ACK slot")
    return sim, {txd: "txd", rxd: "rxd"}, pic


# ---- 4. Ethernet ---------------------------------------------------------------
PC_MAC, PC_IP = bytes.fromhex("3c22fb112233"), bytes([169, 254, 77, 1])


def sum16(data):
    data += b"\x00" * (len(data) % 2)
    total = sum(struct.unpack(">%dH" % (len(data) // 2), data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return total ^ 0xFFFF


def arp_request(ip):
    return (b"\xff" * 6 + PC_MAC + b"\x08\x06" + b"\x00\x01\x08\x00\x06\x04\x00\x01"
            + PC_MAC + PC_IP + bytes(6) + ip + bytes(18))


def echo_request(seq, dst_ip, dst_mac, size=56):
    data = bytes((seq * 7 + i) & 0xFF for i in range(size))
    icmp = struct.pack(">BBHHH", 8, 0, 0, 0x1234, seq) + data
    icmp = icmp[:2] + struct.pack(">H", sum16(icmp)) + icmp[4:]
    head = struct.pack(">BBHHHBBH", 0x45, 0, 20 + len(icmp), seq, 0x4000, 64, 1, 0) + PC_IP + dst_ip
    head = head[:10] + struct.pack(">H", sum16(head)) + head[12:]
    return dst_mac + PC_MAC + b"\x08\x00" + head + icmp


def ethernet(say=print):
    """10 Mbit Ethernet both ways, with the chip at 40 MHz: four clocks a
    bit. A computer on the cable (modelled: mimic/peers_eth.py) asks who has
    the address 169.254.77.77 (ARP) and then pings it three times. The
    chip's fixed receiver finds the bits and a 17-instruction program takes
    them; the CRC unit checks and makes the frames' CRC-32; the answers are
    put together by the chip's host (sw/board/eth_ping.py)."""
    import eth_ping
    td, rd, clk = 4, 9, 40e6
    cable = Cable(seed=4)
    sim = Sim(pads=lambda: cable.sample() << rd, mid=lambda: cable.sample() << rd)
    plan = [arp_request(eth_ping.IP)] + [echo_request(k, eth_ping.IP, eth_ping.MAC) for k in (1, 2, 3)]
    heard, sent_at, state = [], [], {"since": 0, "rest": 0}

    def pair(since):
        return [((o >> td) & 1, (o >> (td + 1)) & 1, (e >> td) & 3 == 3) for o, e in zip(sim.out[since:], sim.oe[since:])]

    def computer():
        """Called while the chip's host has nothing to do: time passes; the
        computer takes what the chip sent and, a little after each answer,
        sends its next frame. (A real `ping` waits a second.)"""
        sim.run(64)
        wave, i = pair(state["since"]), 0
        while i < len(wave) and not wave[i][2]:
            i += 1
        j = i
        while j < len(wave) and wave[j][2]:
            j += 1
        if i < len(wave) and j + 4 < len(wave):      # a whole burst: four clocks a bit, a 1 is low then high
            burst, bits, k = wave[i:j], [], 2
            while k + 4 <= len(burst) and burst[k][0] != burst[k + 2][0] and burst[k][0] != burst[k][1]:
                bits.append(burst[k + 2][0])
                k += 4
            raw = bytes(sum(b << n for n, b in enumerate(bits[m:m + 8])) for m in range(0, len(bits) - 7, 8))
            assert raw[:8] == bytes([0x55] * 7 + [0xD5]), "preamble and start of frame"
            assert raw[-4:] == zlib.crc32(raw[8:-4]).to_bytes(4, "little"), "the chip's CRC-32"
            heard.append((state["since"] + i, state["since"] + j, raw[8:-4]))
            state["since"] += j
            state["rest"] = 0
        state["rest"] += 1
        answered = len(heard) == len(sent_at)        # like `ping`: the next one goes when the last has been answered
        if plan and not cable.busy() and answered and state["rest"] > 20:
            sent_at.append(len(sim.out))
            cable.send(plan.pop(0), gap=1000)
            state["rest"] = 0

    log = []
    eth_ping.run(sim.host, td, rd, log=lambda *a: log.append(" ".join(a)), count=4, wait=computer, pulse_log2=None)
    for _ in range(40):
        computer()
    assert len(heard) == 4 and not plan

    arp = heard[0][2]
    assert arp[:6] == PC_MAC and arp[12:14] == b"\x08\x06" and arp[20:22] == b"\x00\x02"
    assert arp[22:28] == eth_ping.MAC and arp[28:32] == eth_ping.IP
    say("who has %s?  ->  %s is at %s" % (".".join(map(str, eth_ping.IP)), ".".join(map(str, arp[28:32])),
                                          ":".join("%02x" % v for v in arp[22:28])))
    for (first, last, reply), asked in zip(heard[1:], sent_at[1:]):
        ip, icmp = reply[14:34], reply[34:98]
        assert sum16(ip) == 0 and ip[12:16] == eth_ping.IP and ip[16:20] == PC_IP
        assert icmp[0] == 0 and sum16(icmp) == 0, "an echo reply with a good checksum"
        seq = struct.unpack(">H", icmp[6:8])[0]
        assert icmp[8:] == bytes((seq * 7 + i) & 0xFF for i in range(56)), "the data comes back as it went"
        say("%d bytes from %s: icmp_seq=%d" % (len(icmp), ".".join(map(str, ip[12:16])), seq))

    # the picture: the last bits of the chip's first ping reply would be dull; its first bits are the protocol
    first = heard[1][0]
    a, n = first - 10, 4 * 80
    tdp = [(o >> td) & 1 if (e >> td) & 1 else None for o, e in zip(sim.out[a:a + n], sim.oe[a:a + n])]
    tdm = [(o >> (td + 1)) & 1 if (e >> (td + 1)) & 1 else None for o, e in zip(sim.out[a:a + n], sim.oe[a:a + n])]
    at0 = 12                                         # the first bit begins two clocks into the burst
    spans = [(at0, at0 + 4 * 56, "preamble: 1 0 1 0 ... (56 bits, to let the receiver find the rhythm)", "note"),
             (at0 + 4 * 56, at0 + 4 * 64, "start of frame: 1 0 1 0 1 0 1 1", "us"),
             (at0 + 4 * 64, min(n, at0 + 4 * 76), "first byte of the address ...", "us")]
    pic = Picture("Ethernet, 10 Mbit/s: the beginning of the chip's answer to a ping",
                  [("TD+", tdp), ("TD-", tdm)], spans, clk,
                  "every bit is two halves, low then high for a 1 (Manchester code); one bit is 4 clocks at 40 MHz. "
                  "The pair is not driven between frames")
    return sim, {td: "td_p", td + 1: "td_n", rd: "rd"}, pic


# ---- 5. no host: DMX512 in, LED strip out ---------------------------------------
def bridge(say=print):
    """Two machines and a FIFO link turn one protocol into another. Once
    the host has set them up it does nothing: every level that arrives in a
    DMX512 frame goes down the LED strip's line."""
    clk, dmx, led, per = 8e6, 2, 13, 32
    frames = [[0, 0, 255, 0, 255, 0, 0, 0, 0, 255], [0, 0, 32, 0, 32, 0, 0, 0, 0, 32]]
    wave = dmx_line(frames, cycles_per_bit=per)
    state = {"i": -1}

    def pads():
        state["i"] += 1
        return (wave[state["i"]] if 0 <= state["i"] < len(wave) else 1) << dmx

    sim = Sim(pads=pads)
    DmxToLeds(sim.host, 0, programs("dmx_rx"), dmx, led, clk)
    state["i"] = -1
    begin = len(sim.out)
    asked = []                                       # every register access from here on would be counted
    for name in ("read", "write"):
        access = getattr(sim.bus, name)
        setattr(sim.bus, name, lambda *a, access=access: (asked.append(a), access(*a))[1])
    sim.run(len(wave) + 2000)
    strip = decode_leds(sim.line(led)[begin:], cycles_per_bit=10, reset=400)
    say("the desk sent (start code, then nine levels): %s" % frames)
    say("the strip was sent:                           %s" % strip)
    say("register accesses by the host while this ran: %d" % len(asked))
    assert strip == [f[1:] for f in frames] and not asked

    n = wave.index(0)                                # the first frame: break, mark, start code, nine slots
    end = n + (23 + 3 + 11 * 10) * per + 3 * per
    a = n - 4 * per
    din = wave[a:end]
    dout = sim.line(led)[begin + a:begin + end]
    spans = [(n - a, n - a + 23 * per, "break", "note"),
             (n - a + 26 * per, n - a + 37 * per, "start code", "note")]
    names = ["G", "R", "B"]
    for k in range(9):
        s = n - a + (26 + 11 * (k + 1)) * per
        spans.append((s, s + 11 * per, "%d" % frames[0][k + 1], "them"))
    pic = Picture("No host: a lighting desk (DMX512, 250 kbit/s) drives an LED strip (WS2812, 800 kbit/s)",
                  [("DMX512 in", din), ("LED strip out", dout)], spans, clk,
                  "each level leaves for the strip as soon as its last bit is in: " + ", ".join(
                      "LED %d %s" % (k // 3 + 1, names[k % 3]) for k in (0, 1, 2)) + ", ...")
    return sim, {dmx: "dmx", led: "leds"}, pic


# ---- 6. capture and clone: an I2C device -----------------------------------------
def clone(say=print):
    """The chip listens to a controller talking to an I2C device, without
    driving the wires. Then the device is unplugged, the chip is given other
    programs and what it heard, and it answers in the device's place."""
    clk, sda_pad, scl_pad, half, addr = 40e6, 0, 1, 200, 0x50          # 100 kHz
    device = I2CSlave(addr)
    device.mem[0:4] = [0xDE, 0xAD, 0xBE, 0xEF]                         # "who are you"
    device.mem[0x10:0x13] = [1, 2, 3]                                  # "your settings"
    script = [("w", addr, b"\x00", True), ("r", addr, 4), ("w", addr, b"\x10"), ("r", addr, 3)]
    wires = {"scl": [1], "sda": [1], "held": [0], "others": []}

    def pads():
        m = sim.model
        low = [(m.pads_oe >> p) & 1 and not (m.pads_out >> p) & 1 for p in (sda_pad, scl_pad)]
        scl, sda = wires["scl"][-1], wires["sda"][-1]
        for x in wires["others"]:
            x.step(scl, sda)
        wires["sda"].append(int(not low[0] and all(x.sda_out for x in wires["others"])))
        wires["scl"].append(int(not low[1] and all(x.scl_out for x in wires["others"])))
        wires["held"].append(int(bool(low[1])))
        return (wires["sda"][-1] << sda_pad) | (wires["scl"][-1] << scl_pad)

    def hexes(data):
        return " ".join("%02x" % b for b in data)

    sim = Sim(pads=pads, spi=True)                   # the host talks to the chip over SPI, at 5 MHz: its time is real
    host = sim.host
    target, extra = programs("i2c_target"), programs("i2c_clone")

    # 1. listen
    listener = I2CListener(host, target["i2c_watch"], extra["i2c_listen"], sda_pad)
    controller = I2CController(script, half=half)
    wires["others"] = [controller, device]
    heard = []
    while not controller.done:
        heard += listener.read()
    heard += listener.read()
    original = [r for r in controller.results if isinstance(r, bytes)]
    on_wires = decode_i2c(wires["scl"], wires["sda"])
    assert heard == [e for e in on_wires if e != "P"] and not any(sim.oe)
    say("the controller read from the device: %s" % " | ".join(hexes(r) for r in original))
    say("the chip, driving nothing, took down %d bytes in %d transfers" % (
        sum(1 for e in heard if e != "S"), heard.count("S")))
    table = learn(heard)
    for a, answers in table.items():
        say("learned: the device at 0x%02x answers %s" % (a, "; ".join(
            "%s after %s" % (hexes(v), hexes(k)) for k, v in answers.items())))

    # 2. the device is unplugged; the same chip takes its place
    host.clear()
    begin = len(wires["scl"])
    stand_in = I2CClone(host, target, extra["i2c_answer_wait"], sda_pad, addr, table[addr])
    controller = I2CController(script, half=half)
    wires["others"] = [controller]
    start = len(wires["scl"])
    while not controller.done:
        stand_in.service()
    cloned = [r for r in controller.results if isinstance(r, bytes)]
    say("the controller read from the chip:   %s" % " | ".join(hexes(r) for r in cloned))
    again = decode_i2c(wires["scl"][begin:], wires["sda"][begin:])
    say("START, byte, acknowledgement and STOP, one after another, the same both times: %d events" % len(again))
    assert cloned == original and again == on_wires

    # the picture: the first exchange with the chip in the device's place
    scl, sda, held = wires["scl"], wires["sda"], wires["held"]
    rises = [i for i in range(start, len(scl)) if scl[i] and not scl[i - 1]]
    stop = next(i for i in range(rises[6 * 9 - 1], len(scl)) if scl[i] and scl[i - 1] and sda[i] and not sda[i - 1])
    a, b = rises[0] - 3 * half, stop + 2 * half
    labels = [("address 0x50, write", "them"), ("register 0", "them"), ("address 0x50, read", "them"),
              ("0xDE", "us"), ("0xAD", "us"), ("0xBE", "us"), ("0xEF", "us")]
    spans, k = [], 0
    for n, (label, kind) in enumerate(labels):
        first = rises[k] if n != 2 else rises[k + 1]             # the rise before the repeated START carries no bit
        k = rises.index(first)
        spans.append((first - half // 2 - a, rises[k + 8] + half - a, label, kind))
        k += 9
    i = a
    while i < b:                                     # where the chip holds the clock low, waiting for the host
        if held[i]:
            j = i
            while j < b and held[j]:
                j += 1
            spans.append((i - a, j - a, "", "gap"))
            i = j
        else:
            i += 1
    pic = Picture("Capture and clone: the chip answers in an I2C device's place, at 100 kHz",
                  [("SCL", scl[a:b]), ("SDA", sda[a:b])], spans, clk,
                  "under each bracket the chip holds the clock low while it asks the host for the next byte and the host "
                  "gives it over SPI; the controller waits, as the standard says it must")
    return sim, {sda_pad: "sda", scl_pad: "scl"}, pic


DEMOS = {"uart": uart, "usb": usb, "can": can, "ethernet": ethernet, "bridge": bridge, "clone": clone}
TITLES = {"uart": "the four-instruction transmitter sends two letters",
          "usb": "a computer finds a low-speed USB device and reads what it is",
          "can": "a frame from another node is acknowledged, and one of ours by it",
          "ethernet": "a computer asks for the chip's address and pings it",
          "bridge": "a lighting desk drives an LED strip through the chip, with no host",
          "clone": "the chip listens to an I2C device, then answers in its place"}


def main(argv):
    out = None
    if "--vcd" in argv:
        k = argv.index("--vcd")
        out = pathlib.Path(argv[k + 1])
        out.mkdir(parents=True, exist_ok=True)
        argv = argv[:k] + argv[k + 2:]
    names = argv or list(DEMOS)
    for name in names:
        if name not in DEMOS:
            sys.exit("no demo called %r; there are: %s" % (name, ", ".join(DEMOS)))
    for name in names:
        print("== %s: %s" % (name, TITLES[name]))
        sim, pins, pic = DEMOS[name]()
        if out is not None:
            path = out / (name + ".vcd")
            sim.write_vcd(str(path), names=pins, clk_hz=pic.clk_hz)
            print("waveform written to", path)
        print("ok\n")


if __name__ == "__main__":
    main(sys.argv[1:])
