"""A low-speed USB host for the tests: it makes the two lines, clock by
clock, with a bit time that need not be a whole number of the chip's clocks,
and takes apart what a device drives. Written from the USB 2.0 specification
(chapters 7 and 8), separately from the programs it tests."""
import random

SYNC = [0, 0, 0, 0, 0, 0, 0, 1]
PID = {"OUT": 0x1, "IN": 0x9, "SETUP": 0xD, "DATA0": 0x3, "DATA1": 0xB, "ACK": 0x2, "NAK": 0xA, "STALL": 0xE}


def lsb_first(value, n):
    return [(value >> i) & 1 for i in range(n)]


def crc(bits, width, poly):
    """USB CRC: starts as ones, bits in wire order, sent inverted, high bit first."""
    reg = (1 << width) - 1
    for b in bits:
        top = (reg >> (width - 1)) & 1
        reg = (reg << 1) & ((1 << width) - 1)
        if top ^ b:
            reg ^= poly
    reg ^= (1 << width) - 1
    return [(reg >> i) & 1 for i in range(width - 1, -1, -1)]


def pid_bits(name):
    p = PID[name]
    return lsb_first(p | ((p ^ 0xF) << 4), 8)


def token(name, addr, endp):
    body = lsb_first(addr, 7) + lsb_first(endp, 4)
    return pid_bits(name) + body + crc(body, 5, 0x05)


def data(name, payload):
    body = [b for byte in payload for b in lsb_first(byte, 8)]
    return pid_bits(name) + body + crc(body, 16, 0x8005)


def handshake(name):
    return pid_bits(name)


def stuff(bits):
    out, run = [], 0
    for b in bits:
        out.append(b)
        run = run + 1 if b else 0
        if run == 6:
            out.append(0)
            run = 0
    return out


def symbols(packet_bits):
    """(D+, D-) for each bit time of a packet: sync, the bits with stuffing,
    two bit times of both-low, one of idle. Low speed: idle is D+ low, D- high."""
    dp, out = 0, []
    for b in stuff(SYNC + packet_bits):
        if b == 0:
            dp ^= 1
        out.append((dp, dp ^ 1))
    return out + [(0, 0), (0, 0), (0, 1)]


class Line:
    """The two lines as the host drives them, one sample per chip clock."""

    def __init__(self, clocks_per_bit=16.0, dp=2, dm=3):
        self.cpb, self.dp, self.dm = clocks_per_bit, dp, dm
        self.wave = []                    # (D+, D-) per clock
        self.t = 0.0                      # where the next bit time begins, in clocks

    def idle(self, bit_times):
        self.send_symbols([(0, 1)] * bit_times)
        return self

    def send(self, packet_bits, last_bit=0.0):
        """last_bit: clocks added to the last bit before both lines go low."""
        syms = symbols(packet_bits)
        self.send_symbols(syms, {len(syms) - 4: last_bit})
        return self

    def send_symbols(self, syms, longer=None):
        for k, s in enumerate(syms):
            self.t += self.cpb + (longer or {}).get(k, 0.0)
            while len(self.wave) < round(self.t):
                self.wave.append(s)

    def pads(self):
        """A function for Bench(pads=...): the line, then idle for ever."""
        state = {"i": -1}

        def f():
            state["i"] += 1
            p, m = self.wave[state["i"]] if 0 <= state["i"] < len(self.wave) else (0, 1)
            return (p << self.dp) | (m << self.dm)
        f.state = state
        return f


def packet_bits(syms):
    """Undo symbols(): the bits of a packet after its sync, from (D+, D-) per
    bit time. None if it is not sync, bits, two bit times of both-low, idle."""
    if len(syms) < 11 or syms[-3:] != [(0, 0), (0, 0), (0, 1)] or any(p == m for p, m in syms[:-3]):
        return None
    prev, run, bits = 0, 0, []
    for p, _ in syms[:-3]:
        b = int(p == prev)
        prev = p
        if run == 6:
            run = 0
            if b:
                return None                     # a stuff bit must be a 0
            continue
        bits.append(b)
        run = run + 1 if b else 0
    return bits[8:] if bits[:8] == SYNC else None


class Host:
    """A host that reacts. `script(host)` is a generator that sends packets
    and waits for answers with `yield from host.send(...)`, `host.idle(...)`
    and `answer = yield from host.receive(...)`; the bench calls `clock()`
    once per chip clock with what the device is driving, (D+, D-) or None,
    and gets what the host drives."""

    def __init__(self, script, clocks_per_bit=16.0, device_clocks_per_bit=16,
                 first_bit=0.0, last_bit=0.0, jitter=0.0, seed=1, frame=0):
        """first_bit, last_bit: clocks added to the first bit of each packet
        the host sends and to the last one before the end of packet.
        jitter: every edge inside a packet is moved by up to this many
        clocks either way, at random (seed). On a real bus (USB 2.0, tables
        7-10 and 7-11, low speed) the first bit may be 60 ns off either way
        after a hub, the last between 40 ns short and 300 ns long (a hub
        passes the end of packet on up to 200 ns later than the data), and a
        device has to take edges that are 75 ns from where the edge before
        them says they should be. A bit time is 667 ns; at sixteen clocks a
        bit a clock is 42 ns.
        frame: while the host is idle, both lines go low for two bit times
        every `frame` bit times, as a low-speed host does once a millisecond
        (1,500 bit times) to keep the device awake. 0: never."""
        self.cpb, self.dev_cpb = clocks_per_bit, device_clocks_per_bit
        self.first_bit, self.last_bit, self.jitter = first_bit, last_bit, jitter
        self._rng = random.Random(seed)
        self.frame, self._idle_bits = frame, 0
        self.t, self.n = 0.0, 0                 # where the next bit time begins; clocks so far
        self.turnaround = []                    # bit times from the host's end of packet to each answer
        self.done, self.babble = False, False
        self._gen = script(self)
        self._drive = next(self._gen)

    def clock(self, sample):
        if self.done:
            return (0, 1)
        drive = self._drive
        try:
            self._drive = self._gen.send(sample)
        except StopIteration:
            self.done = True
        return drive

    def _symbols(self, syms, longer=None, jitter=0.0):
        was = 0.0
        for k, s in enumerate(syms):
            # the edge that ends this bit time, off by `now`; the last three (the end of packet) are not moved
            now = self._rng.uniform(-jitter, jitter) if jitter and k < len(syms) - 4 else 0.0
            self.t += self.cpb + (longer or {}).get(k, 0.0) + now - was
            was = now
            while self.n < round(self.t):
                self.n += 1
                yield s

    def idle(self, bit_times):
        syms = []
        for k in range(bit_times):
            self._idle_bits += 1
            low = self.frame and self._idle_bits % self.frame < 2 and k < bit_times - 2   # never right before a packet
            syms.append((0, 0) if low else (0, 1))
        yield from self._symbols(syms)

    def reset(self, bit_times):
        """Both lines low (on a real bus for at least 10 ms, 15,000 bit times)."""
        yield from self._symbols([(0, 0)] * bit_times)

    def send(self, bits):
        syms = symbols(bits)
        yield from self._symbols(syms, {0: self.first_bit, len(syms) - 4: self.last_bit}, self.jitter)
        self._end = self.n - round(self.cpb)    # where the lines went back to idle

    def receive(self, wait_bit_times=18):
        """The device's answer: its bits after the sync, or None if nothing
        came in time (or what came was not a packet)."""
        seen = []
        for _ in range(round(wait_bit_times * self.cpb)):
            sample = yield (0, 1)
            self.n += 1
            if sample is not None and sample[0]:
                break
        else:
            self.t = float(self.n)
            return None
        self.turnaround.append((self.n - 1 - self._end) / self.cpb)
        while sample is not None and len(seen) < 150 * self.dev_cpb:
            seen.append(sample)
            sample = yield (0, 1)
            self.n += 1
        self.t = float(self.n)
        if sample is not None:
            self.babble = True                  # longer than any low-speed packet: give up on it
            return None
        return packet_bits(seen[self.dev_cpb // 2::self.dev_cpb])


def control_read(log, request, addr, max_in=12):
    """A host doing one control read: SETUP, IN until data comes, ACK, status."""
    def script(h):
        yield from h.idle(8)
        yield from h.send(token("SETUP", addr, 0))
        yield from h.idle(3)
        yield from h.send(data("DATA0", request))
        log.append(("setup", (yield from h.receive())))
        for _ in range(max_in):
            yield from h.idle(40)
            yield from h.send(token("IN", addr, 0))
            answer = yield from h.receive()
            log.append(("in", answer))
            if answer is not None and answer != handshake("NAK"):
                yield from h.idle(3)
                yield from h.send(handshake("ACK"))
                break
        yield from h.idle(20)
        yield from h.send(token("OUT", addr, 0))
        yield from h.idle(3)
        yield from h.send(data("DATA1", []))
        log.append(("status", (yield from h.receive())))
        yield from h.idle(20)
    return script


def unpack_data(bits):
    """(name, payload bytes) of a data packet's bits after the sync, or None
    if it is not one or its CRC is wrong."""
    if bits is None or len(bits) < 24 or (len(bits) - 24) % 8:
        return None
    for name in ("DATA0", "DATA1"):
        if bits[:8] == pid_bits(name) and crc(bits[8:-16], 16, 0x8005) == bits[-16:]:
            body = bits[8:-16]
            return name, bytes(sum(b << i for i, b in enumerate(body[k:k + 8])) for k in range(0, len(body), 8))
    return None


def _in(h, addr, tries, gap):
    """IN until the device sends data; the host's ACK. (name, payload), or
    None if it never came or came damaged."""
    for _ in range(tries):
        yield from h.idle(gap)
        yield from h.send(token("IN", addr, 0))
        answer = yield from h.receive()
        if answer == handshake("NAK"):
            continue
        if answer == handshake("STALL"):
            return "STALL"
        packet = unpack_data(answer)
        if packet is not None:
            yield from h.idle(3)
            yield from h.send(handshake("ACK"))
        return packet
    return None


def control(h, addr, request, packet=8, tries=60, gap=40, give_up_after=None, finish_after=None):
    """One control transfer on endpoint 0 as a host does it (USB 2.0, 8.5.3):
    SETUP; the data stage towards the host if the request has one; the
    status stage in the other direction. Returns the bytes read (b"" when
    there is no data stage), or a string saying which step went wrong.
    give_up_after: leave the transfer after that many data packets, without
    a status stage, as a host does that has seen enough. finish_after: go to
    the status stage after that many, which a host may also do."""
    length = request[6] | (request[7] << 8)
    yield from h.idle(8)
    yield from h.send(token("SETUP", addr, 0))
    yield from h.idle(3)
    yield from h.send(data("DATA0", request))
    if (yield from h.receive()) != handshake("ACK"):
        return "no ACK for SETUP"
    if request[0] & 0x80 and length:
        got, expect = b"", "DATA1"
        while len(got) < length:
            p = yield from _in(h, addr, tries, gap)
            if p == "STALL":
                return p
            if p is None or p[0] != expect:
                return "data stage: %r after %d bytes" % (p, len(got))
            got += p[1]
            expect = "DATA0" if expect == "DATA1" else "DATA1"
            if len(p[1]) < packet:
                break
            if give_up_after is not None and len(got) >= give_up_after * packet:
                return got
            if finish_after is not None and len(got) >= finish_after * packet:
                break
        yield from h.idle(gap)
        yield from h.send(token("OUT", addr, 0))
        yield from h.idle(3)
        yield from h.send(data("DATA1", []))
        if (yield from h.receive()) != handshake("ACK"):
            return "no ACK for the status stage"
        return got
    p = yield from _in(h, addr, tries, gap)
    return b"" if p == ("DATA1", b"") else p if p == "STALL" else "status stage: %r" % (p,)


def get_descriptor(kind, index, length):
    return [0x80, 6, index, kind, 0, 0, length & 0xFF, length >> 8]


def enumerate_device(log, addr, reset_bits=100, recovery_bits=200, **how):
    """What a host does with a device it has just found: reset; the device
    descriptor at address 0, of which it takes the first packet and leaves
    the rest; reset; SET_ADDRESS; the whole device descriptor at the new
    address, once left after two packets and asked again; the configuration
    descriptor, first its head, then all of it; two strings; two requests
    the device does not know; SET_CONFIGURATION; and GET_CONFIGURATION to see that it took. `log` gets (step, result).
    how: `tries` and `gap` for every transfer, as in control()."""
    def control(h, addr, request, **more):
        return globals()["control"](h, addr, request, **how, **more)

    def script(h):
        yield from h.idle(8)
        yield from h.reset(reset_bits)
        yield from h.idle(recovery_bits)
        log.append(("device, first packet", (yield from control(h, 0, get_descriptor(1, 0, 64), give_up_after=1))))
        yield from h.reset(reset_bits)
        yield from h.idle(recovery_bits)
        log.append(("set address", (yield from control(h, 0, [0x00, 5, addr, 0, 0, 0, 0, 0]))))
        yield from h.idle(recovery_bits)
        log.append(("device, two packets", (yield from control(h, addr, get_descriptor(1, 0, 18), give_up_after=2))))
        log.append(("device", (yield from control(h, addr, get_descriptor(1, 0, 18)))))
        head = yield from control(h, addr, get_descriptor(2, 0, 9))
        log.append(("configuration, 9 bytes", head))
        total = head[2] | (head[3] << 8) if isinstance(head, bytes) and len(head) == 9 else 9
        log.append(("configuration", (yield from control(h, addr, get_descriptor(2, 0, total)))))
        for i in (0, 1):                        # as hosts ask for strings: 255 bytes, take what comes
            log.append(("string %d" % i, (yield from control(h, addr, get_descriptor(3, i, 255)))))
        log.append(("device qualifier", (yield from control(h, addr, get_descriptor(6, 0, 10)))))   # not known
        log.append(("set feature", (yield from control(h, addr, [0x00, 3, 1, 0, 0, 0, 0, 0]))))     # nor this
        log.append(("set configuration", (yield from control(h, addr, [0x00, 9, 1, 0, 0, 0, 0, 0]))))
        log.append(("get configuration", (yield from control(h, addr, [0x80, 8, 0, 0, 0, 0, 1, 0]))))
        yield from h.idle(20)
    return script


def ms_os_queries(log, addr, **how):
    """What Windows adds for a new device that says it follows USB 2.0
    (Microsoft OS Descriptors 1.0 Specification): string 0xEE; if that is
    "MSFT100" with a request number, then with that number the compatible
    ID and the properties of interface 0, each first its head and then as
    long as the head says. `log` gets (step, result). Written from that
    specification, separately from the driver it tests."""
    def script(h):
        mark = yield from control(h, addr, get_descriptor(3, 0xEE, 18), **how)
        log.append(("string 0xEE", mark))
        if not (isinstance(mark, bytes) and len(mark) == 18 and mark[:2] == b"\x12\x03"
                and mark[2:16] == "MSFT100".encode("utf-16-le")):
            return
        code = mark[16]
        for name, kind, index, head_length in (("compatible ID", 0xC0, 4, 16), ("properties", 0xC1, 5, 10)):
            head = yield from control(h, addr, [kind, code, 0, 0, index, 0, head_length, 0], **how)
            log.append((name + ", head", head))
            if not (isinstance(head, bytes) and len(head) == head_length):
                return
            total = int.from_bytes(head[:4], "little")
            log.append((name, (yield from control(h, addr, [kind, code, 0, 0, index, 0, total & 0xFF, total >> 8], **how))))
    return script


def on_request(todo, done, addr, **how):
    """A host that waits, keeping the bus alive, and does each control
    transfer that turns up in the list `todo` (eight request bytes each);
    the result goes to the list `done`. It never ends by itself: this is a
    computer with a program on it that talks to the device now and then."""
    def script(h):
        while True:
            if todo:
                done.append((yield from control(h, addr, todo.pop(0), **how)))
            else:
                yield from h.idle(4)
    return script


def one_after_the_other(*scripts):
    def script(h):
        for s in scripts:
            yield from s(h)
    return script
