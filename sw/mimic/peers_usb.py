"""A low-speed USB host for the tests: it makes the two lines, clock by
clock, with a bit time that need not be a whole number of the chip's clocks,
and takes apart what a device drives. Written from the USB 2.0 specification
(chapters 7 and 8), separately from the programs it tests."""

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

    def send(self, packet_bits):
        self.send_symbols(symbols(packet_bits))
        return self

    def send_symbols(self, syms):
        for s in syms:
            self.t += self.cpb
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

    def __init__(self, script, clocks_per_bit=16.0, device_clocks_per_bit=16):
        self.cpb, self.dev_cpb = clocks_per_bit, device_clocks_per_bit
        self.t, self.n = 0.0, 0                 # where the next bit time begins; clocks so far
        self.turnaround = []                    # bit times from the host's end of packet to each answer
        self.done = False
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

    def _symbols(self, syms):
        for s in syms:
            self.t += self.cpb
            while self.n < round(self.t):
                self.n += 1
                yield s

    def idle(self, bit_times):
        yield from self._symbols([(0, 1)] * bit_times)

    def send(self, bits):
        yield from self._symbols(symbols(bits))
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
        while sample is not None:
            seen.append(sample)
            sample = yield (0, 1)
            self.n += 1
        self.t = float(self.n)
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
