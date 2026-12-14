"""Qi v1.3 digital signalling at a 40 MHz chip clock."""
from mimic import regs as R
from mimic.host import SMConfig


def message_size(header):
    """Tables 5 and 7. Integer division truncates in each range."""
    if not 0 <= header <= 255:
        raise ValueError("header must be one byte")
    if header < 0x20:
        return 1
    if header < 0x80:
        return 2 + (header - 0x20) // 16
    if header < 0xe0:
        return 8 + (header - 0x80) // 8
    return 20 + (header - 0xe0) // 4


def packet(header, message):
    if len(message) != message_size(header):
        raise ValueError("message length disagrees with Qi header")
    body = bytes([header]) + bytes(message)
    checksum = 0
    for byte in body:
        checksum ^= byte
    return body + bytes([checksum])


def serial(byte, odd):
    parity = (bin(byte).count("1") & 1) ^ odd
    return (byte << 1) | (parity << 9) | (1 << 10)


class _Sender:
    """Use the TX stream and IRQ flag sm. No host service during a send."""

    def __init__(self, host, prog, pin, sm, divider):
        self.host, self.sm = host, sm
        self.started = False
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_out_pins(pin, 1).set_set_pins(pin, 1)
        c.set_out_shift(True, False, 32).set_clkdiv(divider)
        host.sm_init(sm, c)
        host.sm_set_pins(sm, 0, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        host.set_enabled(1 << sm)

    def idle(self):
        return not self.started or bool(self.host.bus.read(R.IRQ) & (1 << self.sm))

    def _send(self, words):
        if not self.idle() or self.host.stream_left()[1]:
            raise RuntimeError("sender or TX stream busy")
        self.host.store_write(0, words)
        self.host.bus.write(R.IRQ, 1 << self.sm)
        self.host.stream_tx(self.sm, 0, len(words))
        self.started = True


class LoadModulator(_Sender):
    """Power Receiver. Store words 0..29, 16 ticks of 31.25 us per bit."""

    def __init__(self, host, prog, pin, sm=0):
        super().__init__(host, prog, pin, sm, 1250)

    def send(self, header, message):
        words = [0x7ff] + [serial(b, True) for b in packet(header, message)]
        words[-1] |= 1 << 11
        self._send(words)


class Carrier(_Sender):
    """Power Transmitter. Continuous carrier, store words 0..637 for FSK."""

    RESPONSE = {"ACK": 0xff, "NAK": 0x00, "ND": 0x55, "ATN": 0x33}

    def __init__(self, host, prog, pin, sm=2):
        super().__init__(host, prog, pin, sm, 5)

    def _modulate(self, frames, width):
        level = 0
        words = []
        for frame in frames:
            for i in range(width):
                level ^= 1
                words.append(255 << 1 | level)
                level ^= (frame >> i) & 1
                words.append(255 << 1 | level)
        words[-1] |= 1 << 9
        self._send(words)

    def respond(self, pattern):
        self._modulate([self.RESPONSE[pattern]], 8)

    def send(self, header, message):
        self._modulate([serial(b, False) for b in packet(header, message)], 11)


def received(bits):
    """Section 2.4. Accept one packet or discard the entire capture."""
    try:
        start = bits.index(0)
    except ValueError:
        return None
    if start < 4:
        return None
    bits = bits[start:]
    data = []
    while len(bits) >= 11:
        frame, bits = bits[:11], bits[11:]
        if frame[0] or not frame[10] or sum(frame[1:10]) % 2 != 1:
            return None
        data.append(sum(b << i for i, b in enumerate(frame[1:9])))
    # With an odd number of bytes, switching off may look like a zero.
    if bits and not (len(data) % 2 and bits == [0]):
        return None
    if len(data) < 3 or len(data) != message_size(data[0]) + 2:
        return None
    message = bytes(data[1:-1])
    if packet(data[0], message) == bytes(data):
        return data[0], message
    return None


class LoadListener:
    """Capture one packet in store words 640..985. IRQ sm marks a gap."""

    BASE = 640
    COUNT = 25 + 29 * 11 + 2  # longest packet, possible off edge, overflow

    def __init__(self, host, prog, pin, sm=1):
        self.host, self.sm = host, sm
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, True, 1)
        c.set_clkdiv(625).set_watchdog(prog.public["timeout"], 4)
        self.config = c
        self.arm()

    def arm(self):
        self.host.sm_init(self.sm, self.config)
        self.host.bus.write(R.IRQ, 1 << self.sm)
        self.host.stream_rx(self.sm, self.BASE, self.COUNT)
        self.host.set_enabled(1 << self.sm)

    def ready(self):
        return bool(self.host.bus.read(R.IRQ) & (1 << self.sm))

    def read(self):
        if not self.ready():
            raise RuntimeError("no completed capture")
        left, running = self.host.stream_left(rx=True)
        if not running:
            return None
        bits = self.host.store_read(self.BASE, self.COUNT - left)
        return received(bits)
