"""SWIM tool for a nominal 8 or 10 MHz SWIM clock and a 40 MHz Mimic.

Pass the dictionary from assemble(swim_source). Use pulled-up pads for
SWIM and NRST. The SM, CRC unit, RX stream and store words 0..255 are
reserved. Call enter() with the target in OFF, or link_reset() in ACTIVE.
Use check_access() before memory operations and again if MCU state changes.
Use high_speed() for HS changes so that both ends change speed together.
"""
from mimic import regs as R
from mimic.host import SMConfig

SRST, ROTF, WOTF = 0, 1, 2
CSR = 0x7F80


def _timed(program, high):
    """Only change delay fields (bits 11..8). Bit 12 gates the CRC."""
    code = list(program.instructions)
    if not high:
        for name, delays in (("middle", (8, 8)), ("reply", (7,)), ("release", (6,)),
                             ("receive", (7,)), ("sample_bit", (7,)), ("check", (11,)),
                             ("reject", (9, 9)), ("tail", (15,))):
            for i, delay in enumerate(delays, program.public[name]):
                code[i] = (code[i] & ~0xf00) | (delay << 8)
    return code


class Swim:
    def __init__(self, host, programs, pin=0, nrst=1, sm=0, swim_hz=8_000_000):
        if not (0 <= pin < 8 and 0 <= nrst < 8 and pin != nrst):
            raise ValueError("use distinct bidirectional pads")
        if swim_hz not in (8_000_000, 10_000_000):
            raise ValueError("expected an 8 or 10 MHz SWIM clock")
        self.host, self.sm, self.pin, self.nrst = host, sm, pin, nrst
        self.programs = programs
        self.div = 40_000_000 // swim_hz
        host.set_enabled(1 << sm, False)
        both = (1 << pin) | (1 << nrst)
        host.sm_set_pindirs(sm, 0, both)
        host.sm_set_pins(sm, 0, both)
        host.crc_config(0, 1, 1)

    def _load(self, name, stabilise=False, high=False):
        h, sm = self.host, self.sm
        h.set_enabled(1 << sm, False)
        p = self.programs[name]
        c = SMConfig.for_program(p)
        c.set_in_pins(self.pin).set_set_pins(self.nrst if stabilise else self.pin, 1)
        c.set_clkdiv_int_frac(40 if name == "swim_entry" else self.div)
        if name == "swim":
            c.set_out_pins(self.pin, 1).set_out_shift(False, False, 32)
            c.set_in_shift(False, False, 32).set_crc()
            c.set_sideset_pins(R.VPIN_CRC_EN).set_jmp_pin(R.VPIN_CRC_OK)
            h.load_program(_timed(p, high), sm)
        else:
            h.load_program(p, sm)
        h.sm_init(sm, c, initial_pc=p.public["stabilise"] if stabilise else 0)
        h.set_enabled(1 << sm)

    def enter(self):
        """UM0470 §3.2, including the CSR write under reset and 1 ms wait."""
        self.host.sm_set_pindirs(self.sm, 1 << self.nrst, 1 << self.nrst)
        self._load("swim_entry")
        self.host.get_blocking(self.sm)
        self._load("swim")
        self.write(CSR, b'\xa0')
        self._load("swim_entry", stabilise=True)
        self.host.get_blocking(self.sm)
        self._load("swim")

    def link_reset(self):
        """Reset the link and await sync. Both ends return to low speed."""
        self.host.bus.write(R.STREAM_RX, 0)
        self._load("swim_reset")
        self.host.get_blocking(self.sm)
        self._load("swim")

    def check_access(self):
        """Check the target state before accessing non-SWIM memory (§2)."""
        if self.read(CSR, 1)[0] & 0x60 != 0x20:
            raise OSError("SWIM memory access unavailable")

    def high_speed(self):
        """Only request the speed change after the target reports HSIT."""
        csr = self.read(CSR, 1)[0]
        if not csr & 2:
            raise OSError("HSI is not trimmed")
        self.write(CSR, bytes([(csr & 0xad) | 0x10]))
        self._load("swim", high=True)

    def _idle(self):
        # The final RX push occurs during the ACK. Wait for the machine
        # to reach PULL before changing speed or reusing its memory.
        for _ in range(1000):
            if self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) == 0:
                return
        raise TimeoutError("SWIM frame did not finish")

    def _wait_stream(self, remaining, polls):
        for _ in range(polls):
            self.host.bus.idle(8)
            left, running = self.host.stream_left(rx=True)
            if left <= remaining and (remaining > 0 or not running):
                return
        raise TimeoutError("incomplete SWIM read")

    def _send(self, value, bits=8, read=0):
        h, sm = self.host, self.sm
        # Leading host zero, value, XOR. A 1 in PINDIRS pulls low.
        n = bits + 2
        frame = value << 1 | (value.bit_count() & 1)
        directions = ((1 << n) - 1) ^ frame
        word = read << 24 | (n - 1) << 20 | directions << (20 - n)
        for _ in range(16):
            if read:
                # The target can start immediately after its ACK. Capture
                # that ACK and all the data in one stream, even over SPI.
                h.stream_rx(sm, 0, read + 1)
            h.put(sm, word)
            if read:
                self._wait_stream(read, 10000)
                ack = h.store_read(0, 1)[0]
                if not ack:
                    h.bus.write(R.STREAM_RX, 0)
            else:
                ack = h.get_blocking(sm, timeout=10000)
            if ack:
                if read:
                    self._wait_stream(0, 2000 * read)
                self._idle()
                return
        raise OSError("repeated SWIM NACK")

    def _request(self, cmd, address, count):
        if not 1 <= count <= 255 or not 0 <= address <= (1 << 24) - count:
            raise ValueError("expected 1..255 bytes in the 24-bit address space")
        self._send(cmd, 3)
        self._send(count)
        self._send(address >> 16)
        self._send(address >> 8 & 255)
        self._send(address & 255, read=count if cmd == ROTF else 0)

    def write(self, address, data):
        data = bytes(data)
        self._request(WOTF, address, len(data))
        for b in data:
            self._send(b)

    def read(self, address, count):
        self._request(ROTF, address, count)
        frames = self.host.store_read(1, count)
        if any(frame >> 9 != 1 for frame in frames):
            raise OSError("missing target header")
        return bytes(frame >> 1 & 255 for frame in frames)

    def system_reset(self):
        self._send(SRST, 3)


class SwimTarget:
    """Second role, already active at high speed. One transaction at a time.

    The host supplies read data in order (beforehand or after request()
    returns the address). Log up to 260 command/parameter/data bytes.
    """
    def __init__(self, host, programs, pin=0, swim_hz=10_000_000):
        if not 0 <= pin < 8 or swim_hz not in (8_000_000, 10_000_000):
            raise ValueError("use a bidirectional pad and an 8 or 10 MHz SWIM clock")
        self.host = host
        host.set_enabled(7, False)
        host.sm_set_pindirs(0, 0, 1 << pin)
        host.sm_set_pins(0, 0, 1 << pin)
        host.crc_config(0, 1, 1)
        for sm, name in enumerate(("swim_listen", "swim_route", "swim_answer")):
            p = programs[name]
            host.load_program(p, sm)
            c = SMConfig.for_program(p)
            c.set_in_pins(pin).set_set_pins(pin, 1).set_out_pins(pin, 1)
            c.set_clkdiv(40_000_000 / swim_hz if sm != 1 else 1)
            if sm == 0:
                c.set_in_shift(False, False, 32).set_mov_status(False, 0).set_status_irq(4)
                c.set_sideset_pins(R.VPIN_CRC_EN).set_jmp_pin(R.VPIN_CRC_OK).set_crc()
            elif sm == 1:
                c.set_tx_link().set_out_shift(True, False, 32)
            else:
                c.set_out_shift(False, False, 32).set_jmp_pin(pin)
            host.sm_init(sm, c)
        host.bus.write(R.IRQ, 0xf0)
        host.stream_rx(1, 0, 260)
        host.enable_in_sync(7)

    def _logged(self, count):
        for _ in range(100000):
            left, _ = self.host.stream_left(rx=True)
            if 260 - left >= count:
                return bytes(self.host.store_read(0, count))
            self.host.bus.idle(8)
        raise TimeoutError("missing request")

    def request(self):
        """Return the next complete request and rearm the command log."""
        raw = self._logged(1)
        if raw[0] != SRST:
            raw = self._logged(5)
            if raw[0] == WOTF:
                raw = self._logged(5 + raw[1])
        self.host.stream_rx(1, 0, 260)
        return raw

    def answer(self, data):
        data = bytes(data)
        if not 1 <= len(data) <= 255:
            raise ValueError("queue 1..255 bytes")
        words = []
        for b in data:
            packet = 0x200 | b << 1 | (b.bit_count() & 1)
            words.append((0x3ff ^ packet) << 5)
        words[-1] |= 0x8000
        self.host.store_write(512, words)
        self.host.stream_tx(2, 512, len(data))
