"""USB PD 2.0 on a high-idle CC transceiver. Start on a fresh Mimic."""
import zlib

from mimic import regs as R
from mimic.host import SMConfig

CLOCK = 40_000_000
# Table 5-1, bit zero sent first (figure 5-2).
CODES = (30, 9, 20, 21, 10, 11, 14, 15, 18, 19, 22, 23, 26, 27, 28, 29)
SYNC1, SYNC2, SYNC3, RST1, RST2, EOP = 24, 17, 6, 7, 25, 13
ORDERS = {
    "SOP": (SYNC1, SYNC1, SYNC1, SYNC2),
    "SOP'": (SYNC1, SYNC1, SYNC3, SYNC3),
    "SOP''": (SYNC1, SYNC3, SYNC1, SYNC3),
    "Hard Reset": (RST1, RST1, RST1, RST2),
    "Cable Reset": (RST1, SYNC1, RST1, SYNC3),
}
RESET = ("Hard Reset", "Cable Reset")


def prefix(order, size):
    """Count, four preamble bits above a guard count, then ten bits per word."""
    a, b, c, d = ORDERS[order]
    bits = 84 if order in RESET else 84 + 10 * (size + 4) + 5
    return [bits - 1, 0b1010_111111] + [0x2AA] * 6 + [a | b << 5, c | d << 5]


def packet(bits):
    """Bits in arrival order, including possible postamble edges.

    Return (ordered set, message bytes). Refuse malformed data before
    handing it to the protocol layer. Require a perfect ordered set.
    """
    def symbol(i):
        return sum(b << k for k, b in enumerate(bits[i:i + 5]))

    # With the first edge lost (§5.8.3.1), the first fall we see is
    # halfway through UI 1 (numbering from 0). The first apparent one
    # closes at UI 3. From there we are back on the normal grid.
    if bits[:62] == [1, 1] + [0, 1] * 30:
        bits = [0, 1, 0] + bits[1:]
    if len(bits) < 84 or bits[:64] != [0, 1] * 32:
        raise ValueError("preamble")
    start = tuple(symbol(i) for i in range(64, 84, 5))
    order = next((name for name, codes in ORDERS.items() if codes == start), None)
    if not order:
        raise ValueError("ordered set")
    data = bytearray()
    end = 84
    if order not in RESET:
        while end + 10 <= len(bits) and symbol(end) != EOP:
            lo, hi = symbol(end), symbol(end + 5)
            data.append(CODES.index(lo) | CODES.index(hi) << 4)
            end += 10
        if end + 5 > len(bits) or symbol(end) != EOP:
            raise ValueError("EOP")
        end += 5
        if len(data) < 6 or len(data) != 6 + 4 * ((data[1] >> 4) & 7):
            raise ValueError("length")
        if zlib.crc32(data[:-4]) != int.from_bytes(data[-4:], "little"):
            raise ValueError("CRC")
        del data[-4:]
    # A rising trailing edge adds a full high UI. Releasing low to
    # the bias can also appear as a closing edge before the timeout.
    if bits[end:] not in ([], [0], [0, 0]):
        raise ValueError("trailer")
    return order, bytes(data)


class Port:
    def __init__(self, host, programs, pin=0, rate=300_000):
        if not 0 <= pin < 8:
            raise ValueError("need a bidirectional pad")
        if not 270_000 <= rate <= 330_000:
            raise ValueError("CC bit rate outside table 5-13")
        self.host = host
        self.armed = False
        for sm, name in enumerate(("pd_encode", "pd_bmc_tx", "pd_bmc_rx")):
            p = programs[name]
            host.load_program(p, sm)
            c = SMConfig.for_program(p)
            if sm == 0:
                c.set_crc().set_sideset_pins(24).set_in_pins(25)
                c.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
            elif sm == 1:
                c.set_out_pins(pin, 1).set_sideset_pins(pin).set_jmp_pin(pin)
                c.set_out_shift(True, True, 10).set_fifo_join("tx")
                # Round inward at the table limits. The divider has
                # eight fractional bits and one UI takes 16 ticks.
                scaled = CLOCK * 256 // 16
                fastest = (scaled + 329_999) // 330_000
                slowest = scaled // 270_000
                div = min(slowest, max(fastest, round(scaled / rate)))
                c.set_clkdiv_int_frac(div >> 8, div & 255)
            else:
                c.set_in_pins(pin).set_jmp_pin(pin).set_fifo_join("rx")
                c.set_in_shift(False, True, 32).set_watchdog(p.public["timeout"], 5)
                c.set_mov_status(False, 0).set_status_irq(4)
                c.set_clkdiv(CLOCK / (300_000 * 24))
            host.sm_init(sm, c)
        host.crc_config(0, 32, 0x04C11DB7, 0xC704DD7B, True, True)
        host.store_write(256, [CODES[i & 15] | CODES[i >> 4] << 5 for i in range(256)])
        host.store_write(0, [EOP])
        host.look_up(0, writes=True)
        host.set_enabled(7)

    def _wait(self, mask):
        for _ in range(10000):
            flags = self.host.bus.read(R.IRQ) & mask
            if flags:
                self.host.bus.write(R.IRQ, flags)
                return flags
            self.host.bus.idle(16)
        raise TimeoutError("PD IRQ")

    def _encode(self, size):
        self.host.put(0, size + 4 - 1)
        self._wait(1)
        words = 10 + size + 4  # prefix, message bytes and CRC bytes
        self.host.stream_tx(1, 1024 - words, words + 1)  # wrap to EOP

    def send(self, data=b"", order="SOP"):
        """Start one transmission. Call finish before reusing the store."""
        self.armed = False
        n = len(data)
        words = prefix(order, n)
        if order in RESET:
            if data:
                raise ValueError("reset with data")
            self.host.store_write(512, words)
            self.host.stream_tx(1, 512, len(words))
            return
        if n < 2 or n != 2 + 4 * ((data[1] >> 4) & 7):
            raise ValueError("header object count")
        words += [b << 8 for b in data] + [1] * 4
        self.host.store_write(1024 - len(words), words)
        self._encode(n)

    def finish(self):
        if self._wait(6) & 4:
            raise RuntimeError("CC busy, packet discarded")

    def receive(self):
        """Poll while receiving. A long frame can exceed the eight-word FIFO."""
        h = self.host
        bits = []
        while True:
            word = h.get_blocking(2, timeout=100_000)
            # Autopush produces 31 data bits after the one. The timeout
            # pushes a shorter chunk, possibly just the one.
            bits.extend((word >> k) & 1 for k in range(word.bit_length() - 2, -1, -1))
            if word < (1 << 31):
                return packet(bits)

    def arm_goodcrc(self, source=False, dfp=False):
        """Prepare invariant words before listening for one SOP message."""
        self.role = int(source)
        header = [(0x41 | dfp << 5) << 8, 0]
        self.host.store_write(1008, prefix("SOP", 2) + header + [1] * 4)
        self.armed = True

    def acknowledge(self, message):
        """After arm_goodcrc and successful SOP reception. Echo MessageID."""
        if not self.armed:
            raise RuntimeError("arm before reception")
        if len(message) == 2 and message[0] & 15 == 1:
            raise ValueError("cannot acknowledge GoodCRC")
        self.armed = False
        # Only the high byte of the header (immediately before the
        # four CRC slots) depends on the incoming message.
        self.host.store_write(1019, [((message[1] & 14) | self.role) << 8])
        self._encode(2)
