"""Constrained-random stimulus for lockstep verification.

Produces random configurations, random programs (including reserved and
nonsensical encodings: both sides must agree on those too) and, cycle by cycle,
random pad values and host bus traffic. Pure Python with no simulator
dependency, so the same stream can drive the model alone, the RTL, or a
gate-level netlist.
"""

import random

from mimic import isa
from mimic import regs as R

N_SM = 4
IMEM = 32


PROFILES = ["mixed", "crc", "fifo", "eth", "irq", "mixed", "link", "crc", "exec", "eth"]


class Stimulus:
    def __init__(self, seed, n_sm=N_SM, imem=IMEM, profile=None):
        self.rng = random.Random(seed)
        self.n_sm = n_sm
        self.imem = imem
        self.pads = 0
        # each seed leans a different way so the whole run covers more ground
        r = self.rng
        self.p_bus = r.choice([0.15, 0.3, 0.5, 0.8])
        self.p_pad = r.choice([0.02, 0.1, 0.4])
        self.fast_clk = r.random() < 0.8
        # ... and every profile gets its share of the seeds, whatever their number
        self.profile = profile or PROFILES[seed % len(PROFILES)]
        if self.profile == "link":
            self.p_bus = 0.15            # leave the FIFOs to the links most of the time
        # the Manchester receiver's line: a pad of its own, and what is on it,
        # one level per half clock
        self.eth_pad = r.randrange(16)
        self.eth_line = self.manchester() if self.profile == "eth" else None
        self.p_mid = r.choice([0.0, 0.0, 0.05, 0.3])     # pads that move between the two edges of a clock

    # ----------------------------------------------------------- instructions
    def instr(self):
        r = self.rng
        if r.random() < 0.1:
            return r.getrandbits(16)                    # anything at all
        op = r.choice([0, 0, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 7])
        if self.profile == "fifo":
            op = r.choice([2, 3, 4, 4, 5, 0, 7])
        elif self.profile == "irq":
            op = r.choice([6, 6, 1, 1, 0, 7, 5])
        elif self.profile == "exec":
            op = r.choice([3, 5, 7, 0, 4, 2])
        elif self.profile == "link":
            op = r.choice([4, 4, 4, 4, 2, 3, 5, 0])     # machines that mostly push and pull
        elif self.profile == "crc":
            op = r.choice([2, 2, 3, 3, 3, 7, 7, 0, 5, 4])
        ds = r.choice([0, 0, 0, 0, 1, 2, r.getrandbits(5), r.getrandbits(5)])
        arg = r.getrandbits(8)
        if op == isa.OP_WAIT and r.random() < 0.6:
            # prefer waits that something can satisfy
            src = r.choice([0, 0, 1, 2, 2, 3])
            idx = r.randrange(24) if src != 2 else r.choice([0, 1, 2, 3, 4, 5, 6, 7, 0x10, 0x11, 0x16])
            arg = (r.getrandbits(1) << 7) | (src << 5) | idx
        elif self.profile == "crc" and op in (isa.OP_IN, isa.OP_OUT, isa.OP_SET) and r.random() < 0.8:
            # one-bit shifts, which step the unit, and SETs of its control pins
            if op == isa.OP_SET:
                arg = r.choice([1, 1, 1, 3, 3, 5, 7, 0, r.getrandbits(5)])        # set pins
            else:
                arg = (r.choice([0, 0, 1, 2, r.getrandbits(3)]) << 5) | 1
            ds = r.choice([0, 0, 0, 1, r.getrandbits(5)])
        elif self.profile == "crc" and op == isa.OP_JMP and r.random() < 0.5:
            arg = (6 << 5) | (arg & 0x1F)                                         # jmp pin
        elif op in (isa.OP_IN, isa.OP_OUT) and r.random() < 0.7:
            arg = (r.getrandbits(3) << 5) | r.choice([1, 1, 2, 4, 8, 16, 0, r.getrandbits(5)])
        elif op == isa.OP_PUSHPULL and self.profile == "link" and r.random() < 0.9:
            arg = r.choice([0x20, 0x20, 0xA0, 0xA0, 0x00, 0x80])   # push and pull, mostly blocking
        elif op == isa.OP_PUSHPULL and r.random() < 0.9:
            arg &= 0xE0
        elif op == isa.OP_IRQ and r.random() < 0.9:
            arg &= 0x7F
        elif op == isa.OP_MOV and self.profile == "exec" and r.random() < 0.3:
            arg = (r.choice([4, 5]) << 5) | (arg & 0x1F)
        return isa.encode(op, arg, ds)

    def manchester(self):
        """Levels on a 10BASE-T line, sample by sample (eight to a bit, give
        or take): frames with a preamble (now and then too short a one),
        their bits, their end; quiet, noise and link pulses in between.
        Edges wander by a sample, and the sender's clock is a little off."""
        r = self.rng
        level = 0
        while True:
            for _ in range(r.choice([0, 0, 1, 3])):                 # quiet, with something in it
                for _ in range(r.randrange(4, 60)):
                    yield level
                level ^= r.random() < 0.5
            pre = r.choice([62, 30, 12, 8, 7, 6, 5, 3])
            bits = [1, 0] * (pre // 2) + [1] * (pre % 2) + [1, 1]
            bits += [r.getrandbits(1) for _ in range(r.choice([3, 8, 20, 64, 200]))]
            wobble = r.choice([0.0, 0.0, 0.1, 0.3])                 # how often an edge is a sample out
            slow = r.choice([0, 0, 0, 40, -40])                     # a bit in so many is a sample longer (or shorter)
            late = 0                                                # this bit's middle edge was moved by so much
            for k, b in enumerate(bits):
                half = [4, 4]
                if slow and k % abs(slow) == 0:
                    half[1] += 1 if slow > 0 else -1
                move = r.choice([-1, 1]) if r.random() < wobble else 0
                half[0] += move - late
                half[1] -= move
                late = 0
                for _ in range(max(1, half[0])):
                    yield 1 - b
                for _ in range(max(1, half[1])):
                    yield b
            level = 1                                               # end of frame: high, then rest
            for _ in range(r.choice([24, 24, 9, 2])):
                yield level
            level = r.choice([0, 0, 1])

    def mrx_user(self):
        """A machine that takes bits from the Manchester receiver: a loop of
        `in pins, 1` and a jump, as the receiving program is."""
        r = self.rng
        body = [self.instr() for _ in range(r.randrange(0, 3))]
        top = len(body)
        body.append(isa.encode(isa.OP_IN, 1, r.choice([0, 0, 0, 1])))                       # in pins, 1
        if r.random() < 0.2:
            body.append(self.instr())
        body.append(isa.encode(isa.OP_JMP, (r.choice([0, 0, 2, 4, 6]) << 5) | top, 0))
        return body + [self.instr() for _ in range(self.imem - len(body))]

    def program(self):
        if self.profile == "eth" and self.rng.random() < 0.7:
            return self.mrx_user()
        if self.profile == "link" and self.rng.random() < 0.7:
            return self.pipeline_stage()
        if self.profile == "crc" and self.rng.random() < 0.5:
            return self.crc_user() if self.rng.random() < 0.6 else self.bit_loop()
        return [self.instr() for _ in range(self.imem)]

    def crc_user(self):
        """A machine that switches the CRC unit on, shifts bits through it,
        takes bits from it and switches it off: the unit's whole cycle, so
        that ownership, data steps and send mode occur in every such run."""
        r = self.rng
        one = lambda op, hi: isa.encode(op, (hi << 5) | 1, 0)                   # a one-bit shift
        body = [isa.encode(isa.OP_SET, r.choice([1, 5]), 0)]                    # set pins: EN, or EN and set B
        for _ in range(r.randrange(1, 6)):
            body.append(r.choice([one(isa.OP_IN, r.choice([0, 1, 2])),
                                  one(isa.OP_OUT, r.choice([0, 1, 3])), self.instr()]))
        body.append(isa.encode(isa.OP_SET, r.choice([3, 7]), 0))                # send mode
        for _ in range(r.randrange(1, 5)):
            body.append(one(isa.OP_OUT, r.choice([0, 1, 3])))
        body.append(isa.encode(isa.OP_SET, 0, 0))                               # off
        return body + [self.instr() for _ in range(self.imem - len(body))]

    def bit_loop(self):
        """The loop the line coder is for: a one-bit shift and a counting
        jump, so that stuff bits come due with a counting jump next."""
        r = self.rng
        body = [isa.encode(isa.OP_SET, (r.choice([1, 2]) << 5) | r.randrange(3, 32), 0)]    # set x or y
        top = len(body)
        shift = r.choice([isa.OP_IN, isa.OP_IN, isa.OP_OUT])
        body.append(isa.encode(shift, 1, r.choice([0, 0, 1])))                              # in pins, 1 / out pins, 1
        if r.random() < 0.3:
            body.append(self.instr())
        body.append(isa.encode(isa.OP_JMP, (r.choice([2, 4]) << 5) | top, r.choice([0, 0, 1])))
        return body + [self.instr() for _ in range(self.imem - len(body))]

    def pipeline_stage(self):
        """A short loop that takes words from the TX FIFO and puts words into
        the RX FIFO, with random instructions in between: what machines on a
        FIFO link do, so that the links carry traffic."""
        r = self.rng
        body = []
        for _ in range(r.randrange(2, 7)):
            body.append(r.choice([
                isa.encode(isa.OP_PUSHPULL, 0xA0, 0),               # pull block
                isa.encode(isa.OP_PUSHPULL, 0x20, 0),               # push block
                isa.encode(isa.OP_PUSHPULL, 0x80, 0),               # pull noblock
                isa.encode(isa.OP_MOV, (6 << 5) | 7, 0),            # mov isr, osr
                isa.encode(isa.OP_IN, (r.choice([1, 2, 7]) << 5) | r.choice([0, 8, 16]), 0),
                isa.encode(isa.OP_OUT, (r.choice([1, 2, 3]) << 5) | r.choice([0, 8, 16]), 0),
                self.instr()]))
        body.append(isa.encode(isa.OP_JMP, 0, r.choice([0, 0, 1])))  # back to the start
        return body + [self.instr() for _ in range(self.imem - len(body))]

    # ----------------------------------------------------------- configuration
    def shiftctrl(self):
        r = self.rng
        th = lambda: r.choice([0, 1, 2, 5, 8, 16, 31, r.getrandbits(5)])
        v = (r.getrandbits(1) << 16) | (r.getrandbits(1) << 17) | (r.getrandbits(1) << 18) \
            | (r.getrandbits(1) << 19) | (th() << 20) | (th() << 25)
        j = r.random()
        if j < 0.08:
            v |= 1 << 30
        elif j < 0.16:
            v |= 1 << 31
        elif j < 0.18:
            v |= 3 << 30
        return v

    def pin_match(self):
        """A value for PIN_MATCH: mostly one to three pads that count, so that
        the match comes and goes; sometimes none, sometimes anything."""
        r = self.rng
        k = r.random()
        if k < 0.1:
            return r.getrandbits(16)                    # no pad counts: pin 26 stays 0
        if k < 0.2:
            return r.getrandbits(32)
        mask = 0
        for _ in range(r.choice([1, 1, 2, 3])):
            mask |= 1 << r.randrange(16)
        return (mask << 16) | r.getrandbits(16)

    def pinctrl(self):
        r = self.rng
        base = lambda: r.choice([r.randrange(16), r.randrange(16), r.getrandbits(5), R.VPIN_MATCH])
        if self.profile == "crc":
            # mostly around the CRC unit's virtual pins (24 and up)
            base = lambda: r.choice([24, 24, 24, 25, 26, 27, 23, r.randrange(16), r.getrandbits(5)])
        out_count = r.choice([0, 1, 2, 4, 8, 16, 32, r.getrandbits(6)])
        return base() | (base() << 5) | (base() << 10) | (base() << 15) | (out_count << 20) \
            | (r.choice([0, 1, 2, 5, r.getrandbits(3)]) << 26) \
            | (r.choice([0, 0, 1, 2, 3, r.getrandbits(3)]) << 29)

    def execctrl(self):
        r = self.rng
        lo, hi = sorted((r.getrandbits(5), r.getrandbits(5)))
        if r.random() < 0.1:
            lo, hi = hi, lo
        return r.getrandbits(4) | (r.getrandbits(1) << 4) | (lo << 7) | (hi << 12) \
            | ((r.choice([24, 24, 25]) if self.profile == "crc" and r.random() < 0.7
                else 27 if self.profile == "eth" and r.random() < 0.7
                else r.choice([r.randrange(24), r.getrandbits(5), R.VPIN_MATCH])) << 24) \
            | (r.getrandbits(1) << 29) | (r.getrandbits(1) << 30) \
            | (r.getrandbits(7) << 17)        # unimplemented bits: must read as 0

    def clkdiv(self):
        r = self.rng
        if self.fast_clk:
            i = r.choice([1, 1, 1, 1, 2, 3])
        else:
            i = r.choice([1, 2, 3, 5, 9, 0 if r.random() < 0.05 else 4])
        f = r.choice([0, 0, r.getrandbits(8)]) if i else 0
        return (i << 16) | (f << 8) | r.getrandbits(8)   # low byte must read as 0

    def extctrl(self):
        r = self.rng
        v = r.getrandbits(6) | (r.getrandbits(2) << 8)
        if self.profile == "eth" and r.random() < 0.7:
            v |= (1 << 16) | (r.getrandbits(5) << 17) | (r.choice([2, 3, 3, 4]) << 24)   # a watchdog of a few bit times
        elif r.random() < 0.4:
            v |= (1 << 16) | (r.getrandbits(5) << 17) | (r.choice([0, 1, 2, 3, 4, 6, 9, 31]) << 24)
        else:
            v |= (r.getrandbits(5) << 17) | (r.getrandbits(5) << 24)
        if r.random() < (0.9 if self.profile == "link" else 0.3):
            v |= 1 << R.EXTCTRL_TXLINK_LSB                # TX FIFO fed by the machine before
        if r.random() < (0.85 if self.profile == "crc" else 0.3):
            v |= 1 << R.EXTCTRL_CRC_LSB                   # attached to the CRC unit
        if r.random() < 0.3:
            v |= 1 << R.EXTCTRL_EDGESYNC_LSB              # divider follows the first IN pin
        if r.random() < (0.7 if self.profile == "crc" else 0.85 if self.profile == "eth" else 0.3):
            v |= 1 << R.EXTCTRL_CODER_LSB                 # one-bit shifts through the line coder
        if r.random() < 0.3:
            v |= 1 << R.EXTCTRL_STATIRQ_LSB               # STATUS also follows an IRQ flag ...
        return v | (r.getrandbits(2) << R.EXTCTRL_STATIRQ_SEL_LSB)   # ... one of flags 4 to 7

    def crc_write(self, coder=False):
        """A write to one of the CRC unit's registers, or to the line coder's
        (coder: to the line coder's)."""
        r = self.rng
        reg = r.choice([R.CRC_POLY_A, R.CRC_POLY_B, R.CRC_RES_A, R.CRC_RES_B, R.CRC_CTRL, R.CODER_CTRL])
        if coder:
            reg = R.CODER_CTRL
        if self.profile == "eth" and r.random() < 0.8:
            # the Manchester receiver on, on the pad that has the line; now and then with stuffing
            return ("w", R.CODER_CTRL, (1 << R.CODER_MANCH_LSB) | (1 << R.CODER_PAIR_EN_LSB)
                    | (self.eth_pad << R.CODER_PAIR_LSB) | (r.choice([0, 0, 0, 0, 2]) << R.CODER_STUFF_LSB))
        if reg == R.CODER_CTRL:
            # short stuff lengths, so that random data reaches them
            v = (r.getrandbits(1) | (r.choice([0, 1, 1, 2, 2, 3, 6, 7]) << R.CODER_STUFF_LSB)
                 | (r.getrandbits(1) << R.CODER_IDLE_LSB) | (r.getrandbits(1) << R.CODER_PAIR_EN_LSB)
                 | (r.getrandbits(4) << R.CODER_PAIR_LSB)
                 | ((r.random() < 0.3) << R.CODER_MANCH_LSB))
            if r.random() < 0.45:
                # stuffing on levels: mostly as it is meant to be used (no NRZI,
                # no Manchester, a stuff length), sometimes on top of anything
                v |= 1 << R.CODER_LEVELS_LSB
                if r.random() < 0.8:
                    v &= ~((1 << R.CODER_NRZI_LSB) | (1 << R.CODER_MANCH_LSB) | (7 << R.CODER_STUFF_LSB))
                    v |= r.choice([1, 1, 2, 2, 3, 4]) << R.CODER_STUFF_LSB
            return ("w", reg, v if r.random() < 0.9 else r.getrandbits(32))
        if reg == R.CRC_CTRL:
            return ("w", reg, r.getrandbits(32) if r.random() < 0.3 else r.choice([0, 1, 0x101, 0x303, 0x200, 0x102]))
        width = r.choice([1, 5, 7, 8, 15, 16, 16, 32, 32, r.randrange(1, 33)])
        top = lambda v: (v << (32 - width)) & 0xFFFFFFFF
        if reg in (R.CRC_POLY_A, R.CRC_POLY_B):
            # a polynomial of that width (constant term 1), now and then anything, zero included
            v = top(r.getrandbits(width) | 1)
            return ("w", reg, r.choice([v, v, v, v, r.getrandbits(32), 0]))
        # a residue the register can actually reach: its start value, or a short value
        return ("w", reg, r.choice([0, 0, top((1 << width) - 1), top(r.getrandbits(2)),
                                    r.getrandbits(32)]))

    def config_write(self):
        r = self.rng
        sm = r.randrange(self.n_sm)
        off, gen = r.choice([(R.SM_CLKDIV, self.clkdiv), (R.SM_EXECCTRL, self.execctrl),
                             (R.SM_SHIFTCTRL, self.shiftctrl), (R.SM_PINCTRL, self.pinctrl),
                             (R.SM_EXTCTRL, self.extctrl)])
        return ("w", R.sm_reg(sm, off), gen())

    def setup(self):
        """Bus operations that load a random program and configuration."""
        # a different random program in each machine's memory; a memory write
        # needs two clocks before the next one, as it has over SPI
        ops = []
        for sm in range(self.n_sm):
            ops.append(("w", R.IMEM_PTR, (1 << sm) << R.IMEM_PTR_MASK_LSB))
            for w in self.program():
                ops.append(("w", R.IMEM_DATA, w))
        for sm in range(self.n_sm):
            ops.append(("w", R.sm_reg(sm, R.SM_CLKDIV), self.clkdiv()))
            ops.append(("w", R.sm_reg(sm, R.SM_EXECCTRL), self.execctrl()))
            ops.append(("w", R.sm_reg(sm, R.SM_SHIFTCTRL), self.shiftctrl()))
            ops.append(("w", R.sm_reg(sm, R.SM_PINCTRL), self.pinctrl()))
            ops.append(("w", R.sm_reg(sm, R.SM_EXTCTRL), self.extctrl()))
        if self.rng.random() < 0.3:
            ops.append(("w", R.SYSCFG, self.rng.getrandbits(2)))
        if self.rng.random() < 0.5:
            ops.append(("w", R.INPUT_SYNC_BYPASS, self.rng.getrandbits(16)))
        if self.rng.random() < 0.3:
            for reg in (R.PAD_OUT_INV, R.PAD_OE_INV, R.PAD_IN_INV):
                ops.append(("w", reg, self.rng.getrandbits(16) & self.rng.getrandbits(16)))
        if self.rng.random() < 0.5:
            ops.append(("w", R.PIN_MATCH, self.pin_match()))
        if self.rng.random() < (1.0 if self.profile in ("crc", "eth") else 0.3):
            for _ in range(self.rng.choice([2, 5, 8])):
                ops.append(self.crc_write())
            ops.append(self.crc_write(coder=True))      # the line coder set to something, always
        ops.append(("w", R.INTE, self.rng.getrandbits(16)))
        mask = (1 << self.n_sm) - 1
        ops.append(("w", R.CTRL, mask | (mask << 8)))
        # a sequenced register needs two clocks before the next such write,
        # as it has over SPI (the random traffic later does not respect this,
        # so ignored writes are covered too)
        spaced = []
        for op in ops:
            spaced.append(op)
            if op[0] == "w" and R.is_sequenced(op[1]):
                spaced += [("r", R.ID), ("r", R.ID)]
        return spaced

    # ------------------------------------------------------------- per cycle
    def cycle(self):
        """Returns (pads_in, bus_op or None, peek_addr, pads at the falling
        edge before or None for "as they were")."""
        r = self.rng
        mid = None
        if r.random() < self.p_mid:
            mid = self.pads ^ (r.getrandbits(16) & r.getrandbits(16))
        if r.random() < self.p_pad:
            self.pads ^= r.getrandbits(16) & r.getrandbits(16)
        if self.eth_line is not None:
            bit = 1 << self.eth_pad
            mid = ((self.pads if mid is None else mid) & ~bit) | (next(self.eth_line) << self.eth_pad)
            self.pads = (self.pads & ~bit) | (next(self.eth_line) << self.eth_pad)
        bus = None
        if r.random() < self.p_bus:
            k = r.random()
            sm = r.randrange(self.n_sm)
            if k < 0.25:
                bus = ("w", R.sm_reg(sm, R.SM_TXF),
                       r.choice([r.getrandbits(32), r.getrandbits(32), self.instr(), 0, 0xFFFFFFFF]))
            elif k < 0.50:
                bus = ("r", R.sm_reg(sm, R.SM_RXF))
            elif k < 0.58:
                bus = ("w", R.sm_reg(sm, R.SM_INSTR), self.instr())
            elif k < 0.63:
                mask = (1 << self.n_sm) - 1
                en = mask if r.random() < 0.7 else r.getrandbits(self.n_sm)
                rst = r.getrandbits(self.n_sm) if r.random() < 0.4 else 0
                drst = r.getrandbits(self.n_sm) if r.random() < 0.3 else 0
                bus = ("w", R.CTRL, en | (rst << 4) | (drst << 8))
            elif k < 0.68:
                bus = ("w", R.IRQ_FORCE, 1 << r.randrange(8) if r.random() < 0.8 else r.getrandbits(8))
            elif k < 0.73:
                bus = ("w", R.IRQ, 1 << r.randrange(8) if r.random() < 0.8 else r.getrandbits(8))
            elif k < 0.75:
                bus = ("w", R.FDEBUG, r.getrandbits(32))
            elif k < 0.80:
                bus = self.config_write()
            elif k < 0.83:
                bus = ("w", r.choice([R.IMEM_PTR, R.IMEM_DATA, R.IMEM_DATA]),
                       self.instr() if r.random() < 0.7 else r.getrandbits(32))
            elif k < 0.85:
                bus = ("w", r.choice([R.SYSCFG, R.INPUT_SYNC_BYPASS, R.INTE, R.PAD_OUT_INV,
                                      R.PAD_OE_INV, R.PAD_IN_INV]), r.getrandbits(32))
                if r.random() < 0.3:
                    bus = ("w", R.PIN_MATCH, self.pin_match())
                if r.random() < (0.7 if self.profile == "crc" else 0.3 if self.profile == "eth" else 0.2):
                    bus = self.crc_write()
            elif k < 0.93:
                bus = ("r", r.randrange(128))
            else:
                bus = ("w", r.randrange(128), r.getrandbits(32))
        return self.pads, bus, r.randrange(128), mid
