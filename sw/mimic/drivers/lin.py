"""LIN: host drivers for sw/examples/lin.pio (the master's side: break and
bytes) and sw/examples/lin_rx.pio (listening), and a LIN node that answers
the headers it is asked to answer.

A LIN frame is a header from the master (break, the sync byte 0x55, an
identifier with two parity bits) and a response from whichever node owns
that identifier (one to eight data bytes and a checksum). The checksum is a
sum with the carries added back in, inverted; the "enhanced" kind of LIN 2
includes the identifier byte, the "classic" kind does not (identifiers 0x3C
and 0x3D always use the classic kind).

    node = LinNode(host, progs, rx_pin=1, tx_pin=0, div=...)
    node.publish[0x11] = bytes([1, 2, 3, 4])      # our answer to identifier 0x11
    while True:
        for ident, data, ok in node.poll():       # every frame seen on the bus
            ...

`div` is clocks per tick; a bit is eight ticks, so baud = clock / (8 div).
"""
from ..host import SMConfig, _check

BREAK, QUIET = 0x7FFFFFFF, 0xFFFFFFFF       # what lin_rx sends besides bytes


def pid(ident):
    """The identifier byte: six bits and two parity bits."""
    _check(ident, 63, "LIN identifier")
    b = [(ident >> k) & 1 for k in range(6)]
    p0 = b[0] ^ b[1] ^ b[2] ^ b[4]
    p1 = 1 ^ b[1] ^ b[3] ^ b[4] ^ b[5]
    return ident | (p0 << 6) | (p1 << 7)


def checksum(data, ident=None):
    """Classic over the data; enhanced (ident given, and not 0x3C or 0x3D)
    over the identifier byte as well."""
    if ident is not None:
        _check(ident, 63, "LIN identifier")
    total = pid(ident) if ident is not None and ident < 0x3C else 0
    for byte in data:
        _check(byte, 255, "LIN checksum byte")
        total += byte
        if total > 255:
            total -= 255
    return total ^ 0xFF


class LinRx:
    def __init__(self, host, sm, prog, pin, div):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(True, True, 8).set_fifo_join("rx")
        c.set_watchdog(prog.public["end"], 8).set_clkdiv(div)
        host.sm_init(sm, c, initial_pc=prog.public["start"])
        host.set_enabled(1 << sm)

    def events(self):
        """What has come since the last call: ("break",), ("byte", value)
        or ("quiet",), in order."""
        out = []
        while not self.host.rx_empty(self.sm):
            word = self.host.get(self.sm)
            out.append(("break",) if word == BREAK else ("quiet",) if word == QUIET else ("byte", word >> 24))
        return out


def parse(body, enhanced=True):
    """(identifier, data, good) from the bytes between a break and the end
    of a frame, or None if there is not even a header."""
    if len(body) < 2:
        return None
    ident = body[1] & 0x3F
    data, good = bytes(body[2:-1]), False
    if len(body) >= 4:
        good = (body[0] == 0x55 and body[1] == pid(ident)
                and body[-1] == checksum(data, ident if enhanced else None))
    return ident, data, good


class LinNode:
    """Listens to every frame, and answers the headers whose identifier is
    in `publish` with those data bytes and their checksum. A real LIN
    transceiver has separate pins for sending and receiving on the one
    wire; so does this: `tx_pin` and `rx_pin`."""

    def __init__(self, host, progs, rx_pin, tx_pin, div, rx_sm=0, tx_sm=1, enhanced=True):
        self.host, self.tx_sm, self.enhanced = host, tx_sm, enhanced
        self.publish = {}
        tx = progs["uart_tx"]
        host.load_program(tx, tx_sm)
        c = SMConfig.for_program(tx)
        c.set_out_shift(True, False, 32).set_out_pins(tx_pin, 1).set_sideset_pins(tx_pin)
        c.set_fifo_join("tx").set_clkdiv(div)                 # nine bytes at most: eight wait while one goes out
        host.sm_init(tx_sm, c)
        host.sm_set_pins(tx_sm, 1 << tx_pin, 1 << tx_pin)
        host.sm_set_pindirs(tx_sm, 1 << tx_pin, 1 << tx_pin)
        host.set_enabled(1 << tx_sm)
        # The receiver only now: until the lines above, our own pin held
        # the wire low, and the receiver would have heard a break.
        self.rx = LinRx(host, rx_sm, progs["lin_rx"], rx_pin, div)
        self.body, self.inside = [], False

    def _close(self, frames):
        if self.inside:
            got = parse(self.body, self.enhanced)
            if got is not None:
                frames.append(got)
        self.body, self.inside = [], False

    def poll(self):
        """Frames that have ended since the last call, each as (identifier,
        data, good); and our answer sent wherever a header asked for it."""
        frames = []
        for event in self.rx.events():
            if event[0] == "break":
                if self.body and self.body[-1] == 0:
                    self.body.pop()             # the zero byte before it was the break itself
                self._close(frames)
                self.inside = True
            elif event[0] == "quiet":
                self._close(frames)
            elif self.inside:
                self.body.append(event[1])
                if len(self.body) == 2 and self.body[0] == 0x55:
                    ident = self.body[1] & 0x3F
                    if self.body[1] == pid(ident) and ident in self.publish:
                        data = bytes(self.publish[ident])
                        for byte in data + bytes([checksum(data, ident if self.enhanced else None)]):
                            self.host.put_blocking(self.tx_sm, byte)
        return frames
