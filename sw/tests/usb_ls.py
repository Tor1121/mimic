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
