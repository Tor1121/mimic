"""RC6 sending and receiving. Pass the dictionary returned by assemble(ir_rc6_source)."""
from mimic import isa
from mimic.host import SMConfig

CARRIER = 36_000


class Rc6Tx:
    """Drive the active-high envelope and a 25% duty LED signal."""

    def __init__(self, host, programs, envelope=0, led=12, sm=0, clk_hz=40_000_000):
        if not 0 <= envelope < 8 or led == envelope or not 0 <= led < 16 or led == 11:
            raise ValueError("need a bidirectional envelope pad and a distinct LED output")
        if not 0 <= sm < host.n_sm - 1:
            raise ValueError("need two consecutive state machines")
        self.host, self.sm = host, sm
        self.toggle = 0
        self.last = None
        # Round once so the two dividers stay in an exact 4:1 ratio.
        quarter = round(clk_hz * 256 / (4 * CARRIER)) / 256
        if quarter < 3:
            raise ValueError("allow at least three clocks for synchronized pad readback")
        tx = SMConfig.for_program(programs["rc6_tx"])
        tx.set_out_shift(False, False, 32).set_fifo_join("tx")
        tx.set_set_pins(envelope, 1).set_out_pins(envelope, 1).set_clkdiv(4 * quarter)
        carrier = SMConfig.for_program(programs["rc6_carrier"])
        carrier.set_in_pins(envelope).set_out_pins(led, 1).set_set_pins(led, 1)
        carrier.set_clkdiv(quarter)
        for i, name, config in ((sm, "rc6_tx", tx), (sm + 1, "rc6_carrier", carrier)):
            host.load_program(programs[name], i)
            host.sm_init(i, config)
        mask = (1 << envelope) | (1 << led)
        host.sm_set_pins(sm, 0, mask)
        host.sm_set_pindirs(sm, mask, mask)
        host.enable_in_sync(3 << sm)

    def send(self, address, command):
        """A new RC6 press, mode 000."""
        self._press(0, 16, _field(address, 8) << 8 | _field(command, 8))

    def send_a(self, customer, system, command):
        """A new RC6A press, mode 110 with a 31-bit payload."""
        data = 1 << 30 | _field(customer, 14) << 16 | _field(system, 8) << 8 | _field(command, 8)
        self._press(6, 31, data)

    def send_pace(self, prefix, command):
        """The table's Pace layout puts the toggle inside a 32-bit payload."""
        data = _field(prefix, 16) << 16 | (self.toggle ^ 1) << 15 | _field(command, 15)
        self._press(6, 32, data)

    def _press(self, mode, length, data):
        self.toggle ^= 1
        toggle = 0 if length == 32 else self.toggle
        header = (8 | mode) << 20 | toggle << 19 | (length - 1) << 14
        self.last = (data << (32 - length), header, length)
        self._queue(6)                  # six 16-period units of quiet

    def repeat(self):
        """Queue the previous press unchanged, 100 ms start to start if queued in time."""
        if self.last is None:
            raise ValueError("no previous press")
        # A frame before the gap takes 4 + 4 + 2 + length normal bit times.
        self._queue(CARRIER // 10 // 16 - 2 * (10 + self.last[2]))

    def _queue(self, gap):
        data, header, _ = self.last
        self.host.put_blocking(self.sm, data)
        self.host.put_blocking(self.sm, (gap - 2) << 24 | header)


def _field(value, bits):
    if not 0 <= value < 1 << bits:
        raise ValueError("expected a %d-bit field" % bits)
    return value


class Rc6Rx:
    """Receive one selected format on an active-high demodulator output."""

    def __init__(self, host, programs, pin, length=16, sm=2, clk_hz=40_000_000):
        if length not in (16, 31, 32):
            raise ValueError("choose RC6 (16), RC6A (31) or Pace (32)")
        self.host, self.sm, self.length = host, sm, length
        prog = programs["rc6_rx"]
        config = SMConfig.for_program(prog)
        config.set_in_pins(pin).set_jmp_pin(pin).set_in_shift(False, True, 32)
        config.set_fifo_join("rx").set_clkdiv(clk_hz / CARRIER)
        host.load_program(prog, sm)
        host.sm_init(sm, config)
        host.sm_exec(sm, isa.encode_set(isa.SET_Y, length - 1))
        host.set_enabled(1 << sm)

    def poll(self):
        """Return complete frames as (toggle, fields...), None for invalid samples."""
        frames = []
        size = 2 if self.length == 16 else 3
        while self.host.rx_level(self.sm) >= size:
            header = self.host.get(self.sm)
            samples = self.host.get(self.sm)
            if size == 3:
                samples = (samples << (2 * (self.length - 16))) | self.host.get(self.sm)
            frames.append(self._parse(header, samples))
        return frames

    def _parse(self, header, samples):
        samples |= header << (2 * self.length)
        word = 0
        for i in range(self.length + 5):
            pair = samples & 3
            if pair not in (1, 2):
                return None
            word |= (pair >> 1) << i
            samples >>= 2
        prefix = word >> self.length
        if self.length == 16 and prefix >> 1 == 0b1000:
            return prefix & 1, word >> 8 & 255, word & 255
        if self.length == 31 and prefix >> 1 == 0b1110 and word & (1 << 30):
            return prefix & 1, word >> 16 & 0x3FFF, word >> 8 & 255, word & 255
        if self.length == 32 and prefix == 0b11100:
            return word >> 15 & 1, word >> 16 & 0xFFFF, word & 0x7FFF
        return None
