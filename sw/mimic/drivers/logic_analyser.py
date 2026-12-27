"""Logic analyser: the chip records its own pins. No hardware was added for
it; it is a program of one instruction and the FIFO links.

One machine samples: `in pins, N` again and again, a sample a tick, with
autopush. Its words go through the machines after it (each runs the
two-instruction `relay`), so their FIFOs are one long queue. When the queue
is full the sampling machine stops by itself, and the host reads the words
out at its own pace.

    la = LogicAnalyser(host, first_pin=0, pins=2)
    la.arm("falling", 0)            # start at a falling edge of pin 0
    ...
    if la.done():
        samples = la.read()         # a list of numbers, N bits each

`sw/examples/logic_analyser.pio` shows the program in the usual form. The
driver builds it from the settings (the trigger changes it), so nothing has
to be assembled on the board.

The pins it can watch are the ones a program can read: pads 0 to 15, the
IRQ flags (16 to 23) and the CRC unit and line coder (24 to 27). With
`SYSCFG.LOOPBACK` set, a pad reads what the chip itself drives.

Limits of LogicAnalyser. It uses just the FIFOs: 8 words with no relay, 18, 28 or
38 words with one, two or three (1,216 samples of one pin; 38 samples of all
32). A relay passes a word every two clocks, so with relays a word may be
filled every two clocks at the fastest: sixteen pins or fewer at every
clock, more pins at every second clock. Nothing before the trigger is kept.
The machines used are busy until the words have been read.

StoreAnalyser below uses one machine and the store to keep up to 1,024
samples, including those before the trigger, at one sample every five
clocks.
"""
from .. import isa
from .. import regs as R
from ..host import SMConfig
from ..program import Program

TRIGGERS = (None, "high", "low", "rising", "falling")


def program(pins=1, trigger=None, trigger_pin=0):
    """The sampling program for these settings."""
    if not 1 <= pins <= 32:
        raise ValueError("1 to 32 pins")
    if trigger not in TRIGGERS:
        raise ValueError("trigger: one of %r" % (TRIGGERS,))
    if not 0 <= trigger_pin <= 31:
        raise ValueError("trigger pin: 0 to 31")
    level = 1 if trigger in ("high", "rising") else 0
    code = []
    if trigger in ("rising", "falling"):
        code.append(isa.encode_wait(1 - level, isa.WAIT_GPIO, trigger_pin))
    if trigger is not None:
        code.append(isa.encode_wait(level, isa.WAIT_GPIO, trigger_pin))
    loop = len(code)
    code.append(isa.encode_in(isa.SRC_PINS, pins))          # (32 is written as 0)
    return Program("logic_analyser", code, wrap_target=loop, wrap=loop)


RELAY = Program("relay", [isa.encode_out(isa.OUT_ISR, 32), isa.encode_push(False, True)],
                wrap_target=0, wrap=1)


def words_deep(relays):
    """How many words the queue holds: the sampling machine's two FIFOs as
    one (8), and ten in every relay (its two FIFOs and its two shift
    registers)."""
    return 8 + 10 * relays


class LogicAnalyser:
    def __init__(self, host, first_pin=0, pins=1, sm=0, relays=None, div=1):
        """first_pin, pins: what to record (a pin number above 31 wraps to
        0). sm: the machine that samples. relays: how many machines after it
        lengthen the queue (None: all of them, as far as machine 3).
        div: clocks per sample, a whole number or one with a fraction, as
        for any machine's clock divider."""
        if relays is None:
            relays = host.n_sm - 1 - sm
        if not 1 <= pins <= 32:
            raise ValueError("1 to 32 pins")
        if not (0 <= sm and 0 <= relays and sm + relays < host.n_sm):
            raise ValueError("machine %d and %d relays: the chain ends at machine %d"
                             % (sm, relays, host.n_sm - 1))
        self.host, self.sm, self.relays = host, sm, relays
        self.first_pin, self.pins, self.div = first_pin, pins, div
        self.per_word = 32 // pins                  # samples in a word
        self.bits = self.per_word * pins            # bits of a word that are used
        if relays and div * self.per_word < 2:
            raise ValueError("more than 16 pins at every clock fill a word a clock and a "
                             "relay passes one every two: use div=2, or relays=0 for %d samples"
                             % words_deep(0))
        self.words = words_deep(relays)
        self.samples = self.words * self.per_word
        self.last = sm + relays                     # the machine the host reads
        self.armed = False

    def arm(self, trigger=None, trigger_pin=0):
        """Start. Sampling begins at once, or when the trigger pin has the
        level asked for ("high", "low"), or after it has changed to it
        ("rising", "falling"). At a sample a clock, the first sample shows
        the pins as they were one clock after the trigger pin changed."""
        h = self.host
        prog = program(self.pins, trigger, trigger_pin)
        self._loop = prog.wrap
        every = sum(1 << m for m in range(self.sm, self.last + 1))
        h.set_enabled(every, False)
        for m in range(self.sm + 1, self.last + 1):
            h.load_program(RELAY, m)
            c = SMConfig.for_program(RELAY)
            c.set_out_shift(True, True, 32).set_in_shift(True, False, 32)
            c.set_tx_link(True).set_clkdiv_int_frac(1)
            h.sm_init(m, c)
        h.load_program(prog, self.sm)
        c = SMConfig.for_program(prog)
        c.set_in_pins(self.first_pin).set_in_shift(True, True, self.bits)
        c.set_fifo_join("rx").set_clkdiv(self.div)
        h.sm_init(self.sm, c)                       # (clears this machine's RXSTALL flag too)
        h.set_enabled(every & ~(1 << self.sm))
        h.set_enabled(1 << self.sm)                 # the sampler last: the relays are waiting
        self.armed = True

    def triggered(self):
        """Has sampling begun? (Always, without a trigger.)"""
        return self.armed and (self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) & 31) == self._loop

    def done(self):
        """Is the queue full? The sampling machine then waits for room, and
        the chip notes that in FDEBUG."""
        return self.armed and bool((self.host.bus.read(R.FDEBUG) >> (R.FDEBUG_RXSTALL_LSB + self.sm)) & 1)

    def read(self):
        """The samples, oldest first. Call it when `done()`. The sampling
        machine is stopped first, so that no later sample slips into the
        room that reading makes."""
        if not self.done():
            raise RuntimeError("the queue is not full yet")
        h = self.host
        h.set_enabled(1 << self.sm, False)
        out = []
        mask = (1 << self.pins) - 1
        for _ in range(self.words):
            w = h.get_blocking(self.last) >> (32 - self.bits)
            for k in range(self.per_word):
                out.append((w >> (k * self.pins)) & mask)
        h.set_enabled(sum(1 << m for m in range(self.sm, self.last + 1)), False)
        self.armed = False
        return out

    def stop(self):
        """Give the machines back without reading."""
        self.host.set_enabled(sum(1 << m for m in range(self.sm, self.last + 1)), False)
        self.armed = False


class PadAnalyser(LogicAnalyser):
    """Capture a list of distinct physical pads, first one in bit zero.
    Depth is set by the span, including skipped pads. A trigger dictionary
    reserves PIN_MATCH until read or stop. At div=1 the registered match
    and WAIT put the first sample two clocks after a matching pattern.
    """

    def __init__(self, host, pads, sm=0, relays=None, div=1):
        pads = tuple(pads)
        if not pads or len(set(pads)) != len(pads) or min(pads) < 0 or max(pads) >= R.N_PADS:
            raise ValueError("choose distinct pads in 0..15")
        self.offsets = [p - min(pads) for p in pads]
        self._match = False
        super().__init__(host, min(pads), max(pads) - min(pads) + 1, sm, relays, div)

    def arm(self, trigger=None, trigger_pin=0):
        if self.armed:
            raise RuntimeError("stop or read before rearming")
        if isinstance(trigger, dict):
            if not trigger or any(v not in (0, 1) for v in trigger.values()):
                raise ValueError("give at least one pad and a binary level")
            if self.host.bus.read(R.PIN_MATCH):
                raise RuntimeError("PIN_MATCH already in use")
            self.host.pin_match(trigger)
            self._match = True
            trigger, trigger_pin = "high", R.VPIN_MATCH
        super().arm(trigger, trigger_pin)

    def _release(self):
        if self._match:
            self.host.pin_match()
            self._match = False

    def stop(self):
        super().stop()
        self._release()

    def read(self):
        raw = super().read()
        self._release()
        return [sum(((v >> bit) & 1) << i for i, bit in enumerate(self.offsets)) for v in raw]


def _capture_program(after):
    # X counts down, so after stopping we can read consecutive locations
    # from the last sample back to the first. The high ones supply the
    # store's write flag (bit 26). Left-shifting IN autopushes at 26 bits.
    ones = isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_INVERT, isa.SRC_NULL)
    sample = isa.encode_in(isa.SRC_PINS, 16)
    return Program("store_analyser", [
        isa.encode_pull(),
        isa.encode_out(isa.OUT_X, 10),                  # 1023, the first address
        isa.encode_out(isa.OUT_Y, 22),                  # after - 1, leaving OSR zero
        ones,                                           # 3
        isa.encode_in(isa.SRC_X, 10),
        sample,                                         # 5
        isa.encode_jmp(isa.JMP_PIN, 10 if after else 15),  # match for the sample just taken
        isa.encode_jmp(isa.JMP_X_DEC, 3),
        # Zero decremented to all ones. Spend the same two ticks setting
        # a sticky full flag and taking the write bit from X itself.
        isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_INVERT, isa.SRC_NULL),
        isa.encode_in(isa.SRC_X, 11),                   # wraps to 5
        isa.encode_jmp(isa.JMP_X_DEC, 11),              # 10, decrement even at zero
        ones,
        isa.encode_in(isa.SRC_X, 10),
        sample,
        isa.encode_jmp(isa.JMP_Y_DEC, 10),
        isa.encode_jmp(isa.JMP_ALWAYS, 15),
    ], wrap_target=5, wrap=9, public={"done": 15})


class StoreAnalyser:
    """Record the last 1,024 samples of all 16 pads, one every five clocks.

        scope = StoreAnalyser(host, sm=0)
        scope.arm({0: 0, 1: 1}, after=32)
        ...
        if scope.done():
            samples, trigger_index = scope.read()

    Triggers on the first sample with all the requested levels. Keeps
    `after` further samples and as much history as fits. Only sampled
    levels count, so pulses shorter than five clocks may be missed.

    Requires exclusive use of the store (overwrites the selected bank), the
    chosen machine, its FIFOs and PIN_MATCH. Keep other machines from
    feeding or draining these FIFOs. A host that monopolises the core
    bus can stall sampling. read() reports a gap in that case.
    """
    def __init__(self, host, sm=0):
        if not 0 <= sm < host.n_sm:
            raise ValueError("no such machine")
        self.host, self.sm = host, sm
        self.armed = False

    def arm(self, levels, after=0):
        if not levels:
            raise ValueError("name at least one pad to match")
        if not 0 <= after < 1024:
            raise ValueError("after must be 0 to 1023")
        if self.armed:
            self.stop()
        h, sm = self.host, self.sm
        p = _capture_program(after)
        c = SMConfig.for_program(p).set_in_shift(False, True, 26)
        c.set_out_shift(True, False, 32).set_jmp_pin(R.VPIN_MATCH)
        h.pin_match(levels)
        h.set_enabled(1 << sm, False)
        h.load_program(p, sm)
        h.sm_init(sm, c)
        h.put(sm, 1023 | (max(0, after - 1) << 10))
        h.bus.write(R.STREAM_RX, (1 << 31) | (sm << 28) | (1 << R.STREAM_LOOK_LSB)
                    | (1 << R.STREAM_WRITES_LSB))
        self.after, self._done = after, p.public["done"]
        self.armed = True
        h.set_enabled(1 << sm)

    def done(self):
        if not self.armed:
            return False
        # Leave room for the store even if the host polls every clock.
        self.host.bus.idle(2)
        return self.host.bus.read(R.sm_reg(self.sm, R.SM_ADDR)) & 31 == self._done

    def stop(self):
        if self.armed:
            self.host.set_enabled(1 << self.sm, False)
            # A word in progress and up to four queued writes, including
            # one possible refresh of the host's read-ahead word.
            self.host.bus.idle(16)
            self.host.bus.write(R.STREAM_RX, 0)
            self.host.pin_match()
            self.armed = False

    def read(self):
        """Return (samples oldest first, index of the matching sample)."""
        if not self.done():
            raise RuntimeError("capture has not finished")
        self.stop()
        bus = self.host.bus
        if bus.read(R.FDEBUG) & (1 << (R.FDEBUG_RXSTALL_LSB + self.sm)):
            raise RuntimeError("sampling stalled")
        x = bus.read(R.sm_reg(self.sm, R.SM_DBG_X))
        full = bus.read(R.sm_reg(self.sm, R.SM_DBG_OSR))
        # A first wrap during the post-trigger tail underflows X without
        # setting the flag. A first wrap before the trigger sets it for
        # good, even if the machine runs for over 2**32 samples.
        count = 1024 if full or x >= 1024 else 1024 - x
        bus.write(R.STORE_PTR, x & 1023)
        samples = [bus.read(R.STORE_DATA) & 0xFFFF for _ in range(count)]
        samples.reverse()
        return samples, count - self.after - 1


def to_vcd(samples, pins=1, period_ns=20, names=None, first_pin=0):
    """The samples as the text of a VCD file, which GTKWave, Surfer,
    PulseView and sigrok open. period_ns: time between two samples (the
    clock period times `div`)."""
    names = dict(names or {})
    ids = "!#$%&'()*+,-./:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    lines = ["$timescale 1ns $end", "$scope module mimic $end"]
    for k in range(pins):
        p = (first_pin + k) & 31
        lines.append("$var wire 1 %s %s $end" % (ids[k], names.get(p, "pin%d" % p)))
    lines += ["$upscope $end", "$enddefinitions $end"]
    before = None
    for n, s in enumerate(samples):
        if s != before:
            lines.append("#%d" % (n * period_ns))
            for k in range(pins):
                if before is None or ((s ^ before) >> k) & 1:
                    lines.append("%d%s" % ((s >> k) & 1, ids[k]))
            before = s
    lines.append("#%d" % (len(samples) * period_ns))
    return "\n".join(lines) + "\n"
