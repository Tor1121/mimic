"""An LPC peripheral for the bench, written from the specification (Intel
LPC interface specification rev. 1.1, sections 4.2 and 5), independently of
the program under test: it looks at the wires only.

It takes LFRAME# and LAD[3:0] on every rising edge of LCLK and changes what
it drives just after that edge, as a PCI-style synchronous device does. It
answers I/O and memory target cycles for the addresses `responds` accepts,
from two byte stores, with the wait states `waits` chooses."""

SYNC_READY, SYNC_SHORT_WAIT, SYNC_LONG_WAIT, SYNC_ERROR = 0b0000, 0b0101, 0b0110, 0b1010


class Peripheral:
    def __init__(self, lad=0, clk=4, waits=None, responds=None, sync=SYNC_READY):
        self.lad, self.clk, self.frame = lad, clk, clk + 1
        self.waits = waits or (lambda: [])        # the wait SYNCs of the next cycle
        self.responds = responds or (lambda kind, addr: True)
        self.sync = sync                          # the SYNC that ends the wait
        self.io, self.mem = {}, {}
        self.sim = None                           # set by the bench
        self.state, self.drive, self.queue = "idle", None, []
        self.start = None
        self.log = []                             # (kind, addr, data) of every cycle answered
        self.aborts = 0                           # START = 1111 seen (stop/abort)
        self.contention = 0                       # clocks with both sides driving LAD
        self.edges = 0

    # ---- the wires ---------------------------------------------------------------
    def _level(self, k, pin):
        """A pad the chip may drive, at sample k: its level, or the pull-up."""
        return (self.sim.out[k] >> pin) & 1 if (self.sim.oe[k] >> pin) & 1 else 1

    def pads(self):
        """The 16 pad inputs for the coming clock: called by the bench
        before every clock. What the peripheral does about a rising edge
        the chip made in the last clock is on the wires in this one."""
        s = self.sim
        n = len(s.out)
        if n >= 2 and self._level(n - 1, self.clk) and not self._level(n - 2, self.clk):
            k = n - 2                             # the wires as they were when the edge came
            lad = 0
            for b in range(4):
                if (s.oe[k] >> (self.lad + b)) & 1:
                    lad |= ((s.out[k] >> (self.lad + b)) & 1) << b
                elif self.drive is not None:
                    lad |= ((self.drive >> b) & 1) << b
                else:
                    lad |= 1 << b                 # pull-up
            if self.drive is not None and (s.oe[k] >> self.lad) & 15:
                self.contention += 1
            self.edges += 1
            self._edge(self._level(k, self.frame), lad)
        v = 0xFFFF
        if n:
            oe, out = s.oe[-1], s.out[-1]
            v = (v & ~oe) | (out & oe)            # a pad the chip drives reads as driven
            if self.drive is not None:
                if oe & (15 << self.lad):
                    self.contention += 1
                else:
                    v = (v & ~(15 << self.lad)) | (self.drive << self.lad)
        return v & 0xFFFF

    # ---- one rising edge of LCLK ---------------------------------------------------
    def _edge(self, lframe, lad):
        if not lframe:                            # stop driving; START is the value of the last clock it is low
            self.start, self.state, self.drive, self.queue = lad, "start", None, []
            return
        st = self.state
        if st == "start":
            if self.start == 0b1111:
                self.aborts += 1
            ctype = lad >> 2
            if self.start != 0 or ctype > 1:      # only target I/O and memory cycles
                self.state = "idle"
                return
            self.kind = ("io", "mem")[ctype] + ("_write" if lad & 2 else "_read")
            self.need, self.addr = (4, 8)[ctype], 0
            self.state = "addr"
        elif st == "addr":
            self.addr = (self.addr << 4) | lad    # most significant nibble first
            self.need -= 1
            if not self.need:
                self.state = "wdata0" if self.kind.endswith("write") else "tar1"
        elif st == "wdata0":
            self.data = lad                       # low nibble first
            self.state = "wdata1"
        elif st == "wdata1":
            self.data |= lad << 4
            self.state = "tar1"
        elif st == "tar1":
            self.tar = lad                        # the host drives 1111
            self.state = "tar2"
        elif st == "tar2":                        # the host has let go: ours from here
            if not self.responds(self.kind, self.addr):
                self.state = "idle"
                return
            store = self.io if self.kind.startswith("io") else self.mem
            q = list(self.waits()) + [self.sync]
            if self.kind.endswith("write"):
                if self.sync == SYNC_READY:
                    store[self.addr] = self.data
            else:
                self.data = store.get(self.addr, 0xFF)
                q += [self.data & 15, self.data >> 4]
            q += [0b1111]                         # TAR: 1111 for a clock, then released
            self.log.append((self.kind, self.addr, self.data))
            self.queue, self.state = q, "drive"
            self.drive = self.queue.pop(0)
        elif st == "drive":
            self.drive = self.queue.pop(0) if self.queue else None
            if self.drive is None:
                self.state = "idle"


class HostModel:
    """An LPC host for the bench, from the same specification: it makes
    LCLK (a period of `period` chip clocks, high for the first half), drives
    LFRAME# and LAD from the falling edge of LCLK and takes LAD on the
    rising edge. LFRAME# goes high again `frame_hold` chip clocks after the
    rising edge that START is taken on. Queue I/O cycles in `todo` as
    ("io_read", addr) or ("io_write", addr, byte); what came of them is in
    `done` as (kind, addr, byte, SYNC, the two TAR nibbles of the
    peripheral)."""

    def __init__(self, period=16, lad=0, clk=4, frame_hold=1):
        self.period, self.lad, self.clk, self.frame = period, lad, clk, clk + 1
        self.frame_hold = frame_hold
        self.sim = None
        self.todo, self.done = [], []
        self.gen = None
        self.drive, self.lframe = None, 1         # what the host has on LAD (None: released), LFRAME#
        self.sampled = 15
        self.contention = 0
        self.t = 0

    def _cycle(self, kind, addr, byte=None):
        write = kind == "io_write"
        yield 0, 0b0000                           # START
        yield 1, 0b0010 if write else 0b0000      # CYCTYPE + DIR: I/O
        for k in (3, 2, 1, 0):
            yield 1, (addr >> (4 * k)) & 15
        if write:
            yield 1, byte & 15
            yield 1, byte >> 4
        yield 1, 0b1111                           # TAR
        yield 1, None
        waited = 0
        while True:
            sync = yield 1, None
            if sync not in (0b0101, 0b0110) or waited == 16:
                break
            waited += 1
        if not write:
            lo = yield 1, None
            hi = yield 1, None
            byte = lo | (hi << 4)
        tar = [(yield 1, None), (yield 1, None)]
        self.done.append((kind, addr, byte, sync, tar))
        yield 1, None

    def pads(self):
        s, P = self.sim, self.period
        phase = self.t % P
        self.t += 1
        if phase == 0 and s.out:                  # rising edge: LAD as it was until now
            oe, out = s.oe[-1], s.out[-1]
            v = 0
            for b in range(4):
                p = self.lad + b
                if (oe >> p) & 1:
                    v |= ((out >> p) & 1) << b
                elif self.drive is not None:
                    v |= ((self.drive >> b) & 1) << b
                else:
                    v |= 1 << b
            self.sampled = v
        if phase == self.frame_hold:
            self.lframe = 1
        if phase == P // 2:                       # falling edge: the next clock's levels
            if self.gen is None and self.todo:
                self.gen = self._cycle(*self.todo.pop(0))
                step = next(self.gen)
            elif self.gen is not None:
                try:
                    step = self.gen.send(self.sampled)
                except StopIteration:
                    self.gen, step = None, (1, None)
            else:
                step = (1, None)
            self.lframe, self.drive = (0 if step[0] == 0 else self.lframe), step[1]
        v = 0xFFFF
        if s.out:
            oe = s.oe[-1]
            v = (v & ~oe) | (s.out[-1] & oe)
            if self.drive is not None and oe & (15 << self.lad):
                self.contention += 1
        if self.drive is not None:
            v = (v & ~(15 << self.lad)) | (self.drive << self.lad)
        v = (v & ~(1 << self.clk)) | ((1 if phase < P // 2 else 0) << self.clk)
        v = (v & ~(1 << self.frame)) | (self.lframe << self.frame)
        return v & 0xFFFF
