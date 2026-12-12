"""Host driver for t55xx.pio: the reader's side of the ATA5577C (T55xx)
downlink, the gaps a reader makes in its field: the envelope on one pad
(1 = field on) and, with a second machine, the field itself on another
(a square wave of the coil's frequency that stops in the gaps).

    rd = T55xxReader(host, sm, progs, pin, clk_hz)          # progs = assemble(t55xx.pio)
    rd.write(block=3, data=0x12345678)                      # standard write, page 0
    rd.write(3, 0x12345678, lock=1, page=1, password=0xCAFEF00D)   # protected write
    rd.read(block=3)                                        # direct access
    rd.read(3, password=0xCAFEF00D)
    rd.wake_up(password=0xCAFEF00D)                         # AOR (answer on request)
    rd.regular_read(page=1)
    rd.reset()

What the host does: load the program, set the tick to one field clock
(clk_hz / coil_hz), start the machine in the program's rest so that the
field has been on for 4 ms before the first gap, and for each command
write its intervals into the TX FIFO as numbers of two bits. Every time
on the line is made by the program. The machine is stopped while the
words of a command go into its FIFO (the field stays on meanwhile) and
started when all are there, so a slow host cannot stretch an interval in
the middle of a command: a command is at most 6 words and the joined TX
FIFO holds 8.

Everything here is from the Atmel data sheet 9187H-RFID-07/14: the command
formats from figures 5-10 and 5-11 and table 6-1, the four downlink
protocols from tables 5-10 to 5-13.

Bit order, as the figures label the fields: the opcode "1p" with the 1
first; "1 Password 32", "1 Data 32": bit 1 first; "2 Addr 0": the block
address with its most significant bit first. The data sheet numbers a
block's bits 1 to 32 and does not say which end of a number bit 1 is;
here bit 1 is the most significant bit of the 32-bit number (so the
master key, bits 1 to 4 of block 0, is the first hex digit).

Not here: the test-mode opcode "01" (send_bits takes any row of bits),
and everything the tag sends back.
"""
from mimic import regs as R
from mimic.host import SMConfig

# The downlink protocols: (does it take the long reference, has it a
# reference interval of the length of a 0, bits to an interval)
FIXED, LONG_REFERENCE, ZERO_REFERENCE, ONE_OF_FOUR = "fixed", "long_reference", "zero_reference", "one_of_four"
PROTOCOLS = (FIXED, LONG_REFERENCE, ZERO_REFERENCE, ONE_OF_FOUR)

# Field clocks, typical values of tables 5-10 to 5-13: (0, 1, long reference)
NORMAL = dict(program="t55xx", base=24, step=16, reference=160)
FAST = dict(program="t55xx_fast", base=12, step=8, reference=144)


def msb_first(value, n):
    if not 0 <= value < 1 << n:
        raise ValueError("%d does not fit in %d bits" % (value, n))
    return [(value >> k) & 1 for k in range(n - 1, -1, -1)]


# ---- the commands, as bits in the order they are sent ---------------------------
def command_bits(kind, page=0, block=0, data=0, lock=0, password=None, padded=False):
    """The bits of a command. `padded`: the leading-zero-reference and
    1-of-4 protocols put two zeros between the opcode and the password
    (section 5.12.2 says so of the protected write; table 6-1 has 72, 40
    and 36 bits where the other protocols have 70, 38 and 34, so the
    direct access and the wake-up are given the same two zeros in the
    same place here, which the data sheet's text does not spell out)."""
    pad = [0, 0] if padded and password is not None else []
    pwd = msb_first(password, 32) if password is not None else []
    if kind == "reset":
        return [0, 0]
    op = [1, page & 1]
    if kind == "regular_read":
        return op
    if kind == "write":
        return op + pad + pwd + [lock & 1] + msb_first(data, 32) + msb_first(block, 3)
    if kind == "read":                                      # direct access
        return op + pad + pwd + [0] + msb_first(block, 3)
    if kind == "wake_up":                                   # AOR: the opcode, a password and nothing else
        if password is None:
            raise ValueError("the wake-up command is its password")
        return op + pad + pwd
    raise ValueError(kind)


def intervals(bits, protocol=FIXED):
    """(REF, [s, ...]): the long reference, in the program's units, or 0,
    and the two-bit numbers of the intervals between the gaps."""
    if protocol in (FIXED, LONG_REFERENCE):
        return [2 * b for b in bits]                        # 24 and 56 (12 and 28)
    if protocol == ZERO_REFERENCE:
        return [0] + list(bits)                             # dref, then dref and dref + 16 (+ 8)
    if protocol == ONE_OF_FOUR:
        if len(bits) % 2:
            raise ValueError("1 of 4 sends bits in pairs")
        return [0] + [2 * a + b for a, b in zip(bits[0::2], bits[1::2])]   # dref, dref + 16 * pair
    raise ValueError(protocol)


def words(syms, ref=0):
    """The FIFO words of a command: 8 bits intervals - 1, 8 bits REF, then
    two bits an interval; the OSR shifts right."""
    if not 1 <= len(syms) <= 120:
        raise ValueError("1 to 120 intervals")
    value = (len(syms) - 1) | ref << 8
    for k, s in enumerate(syms):
        value |= s << (16 + 2 * k)
    n = (16 + 2 * len(syms) + 31) // 32
    return [(value >> (32 * k)) & 0xFFFFFFFF for k in range(n)]


class T55xxReader:
    """`pin`: the envelope's pad (1 = field on). With `carrier_sm` and
    `carrier_pin`, a second machine puts the field itself on a second pad,
    a square wave of `coil_hz` with the gaps in it; it reads the first pad
    back, which must then be one the chip can read while it drives it (a
    bidirectional pad, 0 to 7)."""

    def __init__(self, host, sm, progs, pin, clk_hz, coil_hz=125000, protocol=FIXED, fast=False,
                 carrier_sm=None, carrier_pin=None):
        if protocol not in PROTOCOLS:
            raise ValueError(protocol)
        self.host, self.sm, self.pin, self.protocol = host, sm, pin, protocol
        self.mode = FAST if fast else NORMAL
        prog = progs[self.mode["program"]]
        self.idle_pc = prog.public["idle"]
        host.load_program(prog, sm)
        c = SMConfig.for_program(prog)
        c.set_sideset_pins(pin)
        c.set_out_shift(True, True, 32)                     # shift right, autopull
        c.set_fifo_join("tx")
        half = round(clk_hz / coil_hz / 2 * 256)            # half a field clock, in 1/256 of a clock
        if carrier_sm is None:
            c.set_clkdiv(clk_hz / coil_hz)                  # a tick is a field clock
        else:
            c.set_clkdiv_int_frac(half >> 7, half << 1 & 0xFF)     # exactly two of the carrier's ticks
        host.sm_init(sm, c, initial_pc=prog.public["rest"])
        host.sm_set_pins(sm, 1 << pin, 1 << pin)            # the field on
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        mask = 1 << sm
        if carrier_sm is not None:
            cp = progs["t55xx_carrier"]
            host.load_program(cp, carrier_sm)
            cc = SMConfig.for_program(cp)
            cc.set_sideset_pins(carrier_pin).set_in_pins(pin)
            cc.set_clkdiv_int_frac(half >> 8, half & 0xFF)
            host.sm_init(carrier_sm, cc)
            host.sm_set_pins(carrier_sm, 0, 1 << carrier_pin)
            host.sm_set_pindirs(carrier_sm, 1 << carrier_pin, 1 << carrier_pin)
            mask |= 1 << carrier_sm
        host.enable_in_sync(mask)

    # ---- one command ----------------------------------------------------------
    def idle(self):
        """Waiting for a command, the rest after the last one over."""
        h, sm = self.host, self.sm
        return h.tx_empty(sm) and h.bus.read(R.sm_reg(sm, R.SM_ADDR)) == self.idle_pc

    def wait_idle(self, timeout=10_000_000):
        for _ in range(timeout):
            if self.idle():
                return
        raise TimeoutError("the command before did not end")

    def stream(self, bits):
        ref = self.mode["reference"] // 8 if self.protocol == LONG_REFERENCE else 0
        return words(intervals(bits, self.protocol), ref)

    def send_bits(self, bits):
        """Any row of bits as one command (start gap, the bits, the rest)."""
        ws = self.stream(bits)
        self.wait_idle()
        self.host.set_enabled(1 << self.sm, False)          # the field stays on
        for w in ws:
            self.host.put(self.sm, w)
        self.host.set_enabled(1 << self.sm)

    def _command(self, kind, **kw):
        bits = command_bits(kind, padded=self.protocol in (ZERO_REFERENCE, ONE_OF_FOUR), **kw)
        self.send_bits(bits)
        return bits

    # ---- the commands of the data sheet -----------------------------------------
    def write(self, block, data, lock=0, page=0, password=None):
        return self._command("write", page=page, block=block, data=data, lock=lock, password=password)

    def read(self, block, page=0, password=None):
        return self._command("read", page=page, block=block, password=password)

    def wake_up(self, password, page=0):
        return self._command("wake_up", page=page, password=password)

    def regular_read(self, page=0):
        return self._command("regular_read", page=page)

    def reset(self):
        return self._command("reset")


class T55xxTag:
    """The other side: the chip hears a reader. `field_pin`: where the
    field comes in (a square wave of the coil's frequency, low in a gap).
    `envelope_pin`: a pad the gap detector drives and the receiver reads
    back (a bidirectional pad, 0 to 7). Commands of the fixed-bit-length
    protocol, normal downlink mode."""

    def __init__(self, host, sm_gap, sm_rx, progs, field_pin, envelope_pin, clk_hz, coil_hz=125000):
        self.host, self.sm = host, sm_rx
        g = progs["t55xx_gapdet"]
        host.load_program(g, sm_gap)
        c = SMConfig.for_program(g)
        c.set_in_pins(field_pin).set_sideset_pins(envelope_pin)
        c.set_watchdog(g.public["gap"], 3)
        c.set_clkdiv(clk_hz / coil_hz / 8)                  # a tick is an eighth of a field clock
        host.sm_init(sm_gap, c, initial_pc=g.public["gap"])
        host.sm_set_pindirs(sm_gap, 1 << envelope_pin, 1 << envelope_pin)
        r = progs["t55xx_rx"]
        host.load_program(r, sm_rx)
        c = SMConfig.for_program(r)
        c.set_in_pins(envelope_pin).set_jmp_pin(envelope_pin)
        c.set_in_shift(False, True, 32)                     # shift left, autopush
        c.set_fifo_join("rx")
        c.set_watchdog(r.public["over"], 5)
        c.set_clkdiv(clk_hz / coil_hz)                      # a tick is a field clock
        self.begin = r.public["begin"]
        host.sm_init(sm_rx, c, initial_pc=self.begin)
        host.set_enabled(1 << sm_gap | 1 << sm_rx)

    def poll(self):
        """The commands that have arrived since the last call, each a list
        of bits. The number of bits is the last word of each, so the words
        are read from the end, and only while the machine waits for a
        start gap (while a command is coming in, nothing is returned and
        the words stay in the FIFO, which holds 8: two of the longest
        commands)."""
        if self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) not in (self.begin, self.begin + 1):
            return []
        ws = []
        while not self.host.rx_empty(self.sm):
            ws.append(self.host.get(self.sm))
        out = []
        while ws:
            n = ws.pop()
            full = n // 32
            if n > 8 * 32 or len(ws) < full + 1:
                raise ValueError("not a whole command in the FIFO")
            part = ws.pop()
            bits = [(part >> k) & 1 for k in range(n % 32 - 1, -1, -1)]
            for _ in range(full):
                w = ws.pop()
                bits = [(w >> k) & 1 for k in range(31, -1, -1)] + bits
            out.insert(0, bits)
        return out


def parse(bits, password_mode=False):
    """What a tag makes of a command's bits (table 6-1: the number of bits
    and the tag's password mode say which command it is). None: not a
    command of the fixed-bit-length protocol."""
    def num(b):
        return int("".join(map(str, b)), 2)
    n = len(bits)
    if n == 2 and bits == [0, 0]:
        return dict(kind="reset")
    if n < 2 or bits[0] != 1:
        return None
    page = bits[1]
    if n == 2:
        return dict(kind="regular_read", page=page)
    if not password_mode:
        if n == 38:
            return dict(kind="write", page=page, lock=bits[2], data=num(bits[3:35]), block=num(bits[35:]))
        if n == 6 and bits[2] == 0:
            return dict(kind="read", page=page, block=num(bits[3:]))
        return None
    if n == 70:
        return dict(kind="write", page=page, password=num(bits[2:34]), lock=bits[34], data=num(bits[35:67]),
                    block=num(bits[67:]))
    if n == 38 and bits[34] == 0:
        return dict(kind="read", page=page, password=num(bits[2:34]), block=num(bits[35:]))
    if n == 34:
        return dict(kind="wake_up", page=page, password=num(bits[2:]))
    return None
