"""The other end of the wires: a PDI as the XMEGA AU manual (8331A, chapter
32) describes it, written here from the manual for the test bench. It is
not the judge (that is sigrok's decoder); it is what answers, so that the
judge has both directions to read, and a second, strict reading of the
manual for what the chip sends.

It watches PDI_CLK and PDI_DATA clock by clock:
  - takes PDI_DATA where PDI_CLK rises, changes it where PDI_CLK falls;
  - a character: start bit low, eight data bits (bit 0 first), even parity,
    two stop bits high; a wrong parity bit or a low stop bit is recorded
    in `errors` and the PDI then ignores everything until a BREAK;
  - twelve low bits in a row are a BREAK and put it back at the start;
  - the instruction set of figure 32-14, on a memory that is a dictionary
    from address to byte, a 32-bit pointer and the three control and
    status registers (CTRL's GUARDTIME sets the IDLE bits before an
    answer: 128, 64, 32, 16, 8, 4, 2, 2);
  - it is not enabled until PDI_DATA has been high for 16 cycles of
    PDI_CLK (`enabled`);
  - it drives PDI_DATA only from the start bit of its first character to
    the second stop bit of its last; at other times a bus keeper holds the
    level nobody drives. `collisions` counts the clocks in which the chip
    and the PDI drove the pad at different levels.
"""

GUARD = (128, 64, 32, 16, 8, 4, 2, 2)


class PdiDevice:
    def __init__(self, sim, data=0, clk=1, guard=None, corrupt_answer_parity=False, fill=None, delay=1):
        self.sim, self.data, self.clk = sim, data, clk
        self.memory, self.ptr = {}, 0
        self.fill = fill or (lambda address: 0)     # what a byte holds that nobody has written
        self.pipe = [None] * (delay - 1)            # `delay` clocks of the chip from a fall of PDI_CLK on the pad to our bit on the pad
        self.cs = {0: 0, 1: 0, 2: 0}
        if guard is not None:
            self.cs[2] = GUARD.index(guard)
        self.corrupt = corrupt_answer_parity
        self.enabled, self.high_cycles = False, 0
        self.errors, self.collisions, self.breaks = [], 0, 0
        self.received = []              # every good character taken
        self.sent = []                  # every character sent
        self.log = []                   # ("LDS", address, [bytes]) and the like
        self.keys = []
        self.drive = []                 # per clock: None, or the level the PDI drives
        self.wire = 1                   # as the PDI sees it, a clock late
        self.prev_clk = 1
        self.seen = 0
        self.txq = []                   # bits to send, each at a fall of PDI_CLK
        self.driving = None             # what we mean to drive
        self.pad = None                 # what is on the pad (`delay`)
        self.lows = 0
        self.bits = None                # the character being taken
        self.dead = False               # after an error, until a BREAK
        self.repeat = 0
        self.more = False
        self._begin()

    # ---- the pads --------------------------------------------------------------
    def pads(self):
        sim = self.sim
        if sim.out:
            out, oe = sim.out[-1], sim.oe[-1]
            clk = (out >> self.clk) & 1 if self.clk >= 8 or (oe >> self.clk) & 1 else 1    # a pull-up on PDI_CLK
            ours = (oe >> self.data) & 1
            level = (out >> self.data) & 1
            if ours and self.pad is not None and level != self.pad:
                self.collisions += 1
            if ours:
                self.wire = level
            elif self.pad is not None:
                self.wire = self.pad
            if clk and not self.prev_clk:
                self._rise(self.wire)
            if self.prev_clk and not clk:
                self._fall()
            self.prev_clk = clk
            self.pipe.append(self.driving)
            self.pad = self.pipe.pop(0)
            if not ours and self.pad is not None:
                self.wire = self.pad
        self.drive.append(self.pad)
        return self.wire << self.data | (1 << self.clk if self.clk < 8 else 0)

    def peek(self, address):
        return self.memory[address] if address in self.memory else self.fill(address) & 0xFF

    def line(self):
        """PDI_DATA clock by clock, as an instrument on the wire sees it."""
        out, last = [], 1
        for o, e, d in zip(self.sim.out, self.sim.oe, self.drive[1:] + [self.pad]):
            if (e >> self.data) & 1:
                last = (o >> self.data) & 1
            elif d is not None:
                last = d
            out.append(last)
        return out

    # ---- the physical layer ----------------------------------------------------
    def _fall(self):
        if self.txq:
            bit = self.txq.pop(0)
            if bit is None:                 # guard time: not driven, the keeper holds it high
                self.driving = None
            else:
                self.driving = bit
        else:
            self.driving = None

    def _rise(self, bit):
        if not self.enabled:
            self.high_cycles = self.high_cycles + 1 if bit else 0
            self.enabled = self.high_cycles >= 16
            return
        if self.txq or self.driving is not None:
            return                          # sending: nothing is taken
        self.lows = 0 if bit else self.lows + 1
        if self.lows == 12:
            self.breaks += 1
            self.dead, self.bits = False, None
            self._begin()
            return
        if self.bits is None:
            if not bit:
                self.bits = []
            return
        self.bits.append(bit)
        if len(self.bits) < 11:
            return
        bits, self.bits = self.bits, None
        byte = sum(b << i for i, b in enumerate(bits[:8]))
        if not (bits[9] and bits[10]):
            if not any(bits):
                self.bits = None            # on the way to a BREAK
                return
            self.errors.append("frame error after %d characters" % len(self.received))
            self.dead = True
        elif bits[8] != bin(byte).count("1") & 1:
            self.errors.append("parity error after %d characters" % len(self.received))
            self.dead = True
        elif not self.dead:
            self.received.append(byte)
            self._char(byte)

    def _answer(self, data):
        guard = GUARD[self.cs[2] & 7]
        self.txq += [None] * guard
        for byte in data:
            p = bin(byte).count("1") & 1
            if self.corrupt:
                p ^= 1
            self.txq += [0] + [(byte >> i) & 1 for i in range(8)] + [p, 1, 1]
            self.sent.append(byte)

    # ---- the instruction set ---------------------------------------------------
    def _begin(self):
        self.need, self.args, self.op = 0, [], None

    def _char(self, byte):
        if self.op is None:
            self.op, self.args = byte, []
            cmd, a, b = byte >> 5, ((byte >> 2) & 3) + 1, (byte & 3) + 1
            self.need = {0: a, 1: 0, 2: a + b, 3: b, 4: 0, 5: b, 6: 1, 7: 8}[cmd]
        else:
            self.args.append(byte)
        if len(self.args) < self.need:
            return
        self._execute()

    def _execute(self):
        op, args = self.op, self.args
        cmd, a, b = op >> 5, ((op >> 2) & 3) + 1, (op & 3) + 1
        num = lambda bs: sum(v << (8 * i) for i, v in enumerate(bs))
        again = False
        if cmd == 0:                                            # LDS
            address = num(args)
            data = [self.peek(address + i) for i in range(b)]
            self.log.append(("LDS", address, data))
            self._answer(data)
        elif cmd == 2:                                          # STS
            address, data = num(args[:a]), args[a:]
            for i, v in enumerate(data):
                self.memory[address + i] = v
            self.log.append(("STS", address, data))
        elif cmd == 1:                                          # LD
            mode = (op >> 2) & 3
            data = []
            for _ in range(self.repeat + 1):
                if mode == 2:
                    data += [(self.ptr >> (8 * i)) & 0xFF for i in range(b)]
                else:
                    data += [self.peek(self.ptr + i) for i in range(b)]
                    if mode == 1:
                        self.ptr += b
            self.repeat = 0
            self.log.append(("LD", mode, data))
            self._answer(data)
        elif cmd == 3:                                          # ST
            mode = (op >> 2) & 3
            if mode == 2:
                for i, v in enumerate(args):
                    self.ptr = self.ptr & ~(0xFF << (8 * i)) | v << (8 * i)
            else:
                for i, v in enumerate(args):
                    self.memory[self.ptr + i] = v
                if mode == 1:
                    self.ptr += b
            if self.more:                                       # a repeated ST: one entry for all its data
                self.log[-1][2].extend(args)
            else:
                self.log.append(("ST", mode, list(args)))
            if self.repeat:
                self.repeat -= 1
                again = True
            self.more = again
        elif cmd == 4:                                          # LDCS
            data = [self.cs.get(op & 15, 0)]
            self.log.append(("LDCS", op & 15, data))
            self._answer(data)
        elif cmd == 6:                                          # STCS
            self.cs[op & 15] = args[0]
            self.log.append(("STCS", op & 15, list(args)))
        elif cmd == 5:                                          # REPEAT
            self.repeat = num(args)
            self.log.append(("REPEAT", self.repeat))
        else:                                                   # KEY
            self.keys.append(num(args))
            self.log.append(("KEY", num(args)))
        if again:
            self.args = []
        else:
            self._begin()


class PdiProgrammer:
    """For the chip's second role: a programmer as the manual describes one,
    on the chip's pads. It drives PDI_CLK all the time (`half` clocks of the
    chip low, `half` high), changes PDI_DATA where PDI_CLK falls, lets go of
    it at the first fall after its last stop bit, and takes the answer where
    PDI_CLK rises. Give it instructions with `queue(chars, answer)` and let
    the bench run; `answers` then has, for each, the characters that came
    back as (byte, parity is right, both stop bits high), and `guard` the
    IDLE bits that were before each answer."""

    def __init__(self, sim, data=0, clk=1, half=5, turn=1):
        self.sim, self.data, self.clk, self.half, self.turn = sim, data, clk, half, turn
        self.t = 0
        self.stall = 0
        self.ck = 1
        self.level = 1                  # what we drive, or None
        self.wire = 1
        self.todo = [1] * 20            # enabling: PDI_DATA high for 16 cycles and more
        self.jobs = []
        self.want = 0                   # characters of answer still to come
        self.bits = None
        self.idle_bits = 0
        self.answers, self.guard = [], []
        self.collisions = 0
        self.ck_wave, self.wire_wave = [], []

    def queue(self, chars, answer=0, gap=2):
        bits = []
        for c in chars:
            bits += [0] + [(c >> i) & 1 for i in range(8)] + [bin(c).count("1") & 1, 1, 1]
        self.jobs.append((bits + ([1] * gap if not answer else []), answer))

    def stop_clock(self, clocks):
        """PDI_CLK stays high for so many clocks of the chip, after what is queued."""
        self.jobs.append(("stop", clocks))

    def busy(self):
        return bool(self.jobs or self.todo or self.want or self.stall)

    def pads(self):
        sim = self.sim
        chip = None
        if sim.oe and (sim.oe[-1] >> self.data) & 1:
            chip = (sim.out[-1] >> self.data) & 1
        if self.stall:
            self.stall -= 1                         # PDI_CLK stopped, high
        else:
            if self.t % self.half == 0 and self.t:
                if self.ck and not self.todo and not self.want and self.jobs and self.jobs[0][0] == "stop":
                    self.stall = self.jobs.pop(0)[1]
                    self.t -= 1
                else:
                    self.ck ^= 1
                    if self.ck:
                        self._rise()
                    else:
                        self._fall()
            self.t += 1
        if self.level is not None and chip is not None and chip != self.level:
            self.collisions += 1
        if self.level is not None:
            self.wire = self.level
        elif chip is not None:
            self.wire = chip
        self.ck_wave.append(self.ck)
        self.wire_wave.append(self.wire)
        return self.wire << self.data | self.ck << self.clk

    def _fall(self):
        if self.want:
            self.level = None                       # the PDI's turn
            return
        if not self.todo and self.jobs:
            self.todo, answer = self.jobs.pop(0)
            self.todo = list(self.todo)
            self.after = answer
        if self.todo:
            self.level = self.todo.pop(0)
            if not self.todo and getattr(self, "after", 0):
                self.want, self.after = self.after, 0
                self.answers.append([])
                self.idle_bits, self.first = 0, True
        else:
            self.level = 1

    def _rise(self):
        if not self.want or self.level is not None:
            return
        bit = self.wire
        if self.bits is None:
            if bit:
                self.idle_bits += 1
            else:
                if self.first:
                    self.guard.append(self.idle_bits)
                    self.first = False
                self.bits = []
            return
        self.bits.append(bit)
        if len(self.bits) == 11:
            b, self.bits = self.bits, None
            byte = sum(v << i for i, v in enumerate(b[:8]))
            self.answers[-1].append((byte, b[8] == bin(byte).count("1") & 1, bool(b[9] and b[10])))
            self.want -= 1
            if not self.want:
                self.todo = [1] * self.turn         # "a single IDLE bit should be inserted" before we send again
