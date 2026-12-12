"""An SDA 2506-5 for the bench, written from the data sheet and not from
the program under test: it looks at the three wires only, once a chip
clock, and drives D as an open-drain output.

It also holds the controller to the data sheet's times and keeps a list
of what was not kept (`faults`), and a list of what it was made to do
(`log`).

What it takes from the data sheet:
- CE high: every trailing (falling) edge of PHI shifts the level of D into
  the shift register. D must be steady tHD before and after that edge.
- CE falls. The last bit entered is CB. CB = 0: read. CB = 1: reprogram;
  the level of D at that moment says erase (1) or write (0), and it must
  stay until the trailing edge of the start pulse.
- read: the trailing edge of the k-th pulse puts bit D(k-1) on D, tDD
  later at the latest (the model changes D exactly tDD later, the worst
  case). CE high: D is let go.
- reprogram: the trailing edge of the one start pulse starts it, CE's
  rising edge ends it; shorter than the least programming time it does
  not count. Erase makes FF, write makes zeros where the register has
  them. The register keeps its content, so a write can follow an erase
  with nothing entered.
"""


class Memory:
    def __init__(self, sim=None, pin_d=0, pin_clk=1, clk_hz=40e6, content=None):
        us = clk_hz / 1e6
        self.sim, self.d, self.clk, self.ce = sim, pin_d, pin_clk, pin_clk + 1
        self.t_h = (round(2.5 * us), round(60 * us))
        self.t_l = round(5 * us)
        self.dt = round(2.5 * us)
        self.t_ce = round(5 * us)
        self.t_hd = round(2.5 * us)
        self.t_dd = round(2.5 * us)
        self.t_prog = (round(10e3 * us), round(20e3 * us))
        self.mem = list(content) if content is not None else [0xFF] * 128
        self.sr = []                      # the shift register: the bits entered, oldest first
        self.faults, self.log = [], []
        self.t = 0
        self.phi = 0
        self.cel = 1
        self.dl = 1
        self.t_phi_rise = self.t_phi_fall = self.t_ce_edge = self.t_d = -10**9
        self.mode = None                  # with CE low: "read", "erase", "write"
        self.pulses = 0
        self.out = 1                      # what the open-drain output lets D be
        self.pending = []                 # (time, level): changes of `out` still to come
        self.started = None
        self.contention = 0
        self.wire = []                    # D as it is on the wire, one sample a clock

    # ---- the bench calls this before every clock -------------------------------------
    def pads(self):
        s = self.sim
        if not s.out:
            return 0xFFFF & ~(1 << self.clk)
        out, oe = s.out[-1], s.oe[-1]
        phi = (out >> self.clk) & 1 if (oe >> self.clk) & 1 else 0      # PHI: pulled down until driven
        ce = (out >> self.ce) & 1 if (oe >> self.ce) & 1 else 1         # CE and D: pulled up
        driven = (oe >> self.d) & 1
        dm = (out >> self.d) & 1 if driven else 1
        while self.pending and self.pending[0][0] <= self.t:
            self.out = self.pending.pop(0)[1]
        if driven and dm and not self.out:
            self.contention += 1
        d = dm & self.out
        self.step(phi, ce, d, driven)
        self.wire.append(d)
        self.t += 1
        # what the chip's inputs see: PHI pulled down, CE pulled up, D as it is
        return (0xFFFF & ~(1 << self.d) & ~(1 << self.clk)) | (d << self.d) | (phi << self.clk)

    def fault(self, what):
        self.faults.append((self.t, what))

    def addr(self):
        return sum(b << i for i, b in enumerate(self.sr[-8:-1]))

    def data(self):
        return sum(b << i for i, b in enumerate(self.sr[-16:-8]))

    # ---- one sample of the wires -------------------------------------------------------
    def step(self, phi, ce, d, driven):
        t = self.t
        if d != self.dl and driven:                    # the controller changed D
            if t - self.t_ce_edge < self.dt and self.mode != "read":
                self.fault("D changes %d clocks after an edge of CE" % (t - self.t_ce_edge))
            if t - self.t_phi_fall < self.t_hd and (self.cel or self.mode in ("erase", "write")):
                self.fault("D changes %d clocks after PHI fell" % (t - self.t_phi_fall))
            self.t_d = t
        if ce != self.cel:
            if t - max(self.t_phi_rise, self.t_phi_fall) < self.t_ce:
                self.fault("CE changes %d clocks after an edge of PHI" % (t - max(self.t_phi_rise, self.t_phi_fall)))
            if phi:
                self.fault("CE changes while PHI is high")
            if not ce:                                 # chip enable
                self.pulses = 0
                self.started = None
                if len(self.sr) < 8:
                    self.fault("CE falls with fewer than eight bits entered")
                    self.mode = "none"
                elif self.sr[-1] == 0:
                    self.mode = "read"
                    self.word = self.mem[self.addr()]
                else:
                    self.mode = "erase" if d else "write"
                    if t - self.t_d < self.dt:
                        self.fault("CE falls %d clocks after D changed" % (t - self.t_d))
                    if self.mode == "write" and len(self.sr) < 16:
                        self.fault("write with fewer than sixteen bits entered")
            else:                                      # CE rises
                if self.mode == "read":
                    self.pending = [(t + 1, 1)]
                    self.log.append(("read", self.addr_read, self.word, self.pulses))
                    self.sr = []                       # the register held the word read
                elif self.mode in ("erase", "write"):
                    took = None if self.started is None else t - self.started
                    if took is None:
                        self.fault("no start pulse")
                    elif took < self.t_prog[0]:
                        self.fault("%s ended after %d clocks: too short" % (self.mode, took))
                    else:
                        if took > self.t_prog[1]:
                            self.fault("%s took %d clocks: longer than 20 ms" % (self.mode, took))
                        a = self.addr()
                        if self.mode == "erase":
                            self.mem[a] = 0xFF
                            self.log.append(("erase", a, None, took))
                        else:
                            self.mem[a] &= self.data()
                            self.log.append(("write", a, self.data(), took))
                self.mode = None
            self.t_ce_edge = t
        if phi != self.phi:
            if t - self.t_ce_edge < self.t_ce:
                self.fault("PHI changes %d clocks after an edge of CE" % (t - self.t_ce_edge))
            if phi:
                if t - self.t_phi_fall < self.t_l:
                    self.fault("PHI low for %d clocks" % (t - self.t_phi_fall))
                self.t_phi_rise = t
            else:
                high = t - self.t_phi_rise
                if not self.t_h[0] <= high <= self.t_h[1]:
                    self.fault("PHI high for %d clocks" % high)
                self.t_phi_fall = t
                self.trailing(d, driven)
        if self.mode in ("erase", "write") and self.started is None and d != (self.mode == "erase"):
            self.fault("D does not stay until the start pulse's trailing edge")
            self.mode = "none"
        self.phi, self.cel, self.dl = phi, ce, d

    def trailing(self, d, driven):
        """PHI's falling edge."""
        t = self.t
        if self.cel:                                   # control word input
            if t - self.t_d < self.t_hd:
                self.fault("D changed %d clocks before PHI fell" % (t - self.t_d))
            if not driven:
                self.fault("a bit entered from a D nobody drives")
            self.sr = (self.sr + [d])[-16:]
            return
        self.pulses += 1
        if self.mode == "read":
            if self.pulses == 1:
                self.addr_read = self.addr()
            if self.pulses > 8:
                self.fault("more than eight pulses in a read")
                return
            if driven:
                self.fault("the controller drives D in a read")
            bit = (self.word >> (self.pulses - 1)) & 1
            self.pending.append((t + self.t_dd, bit))  # open drain: 0 pulls low, 1 lets go
        elif self.mode in ("erase", "write"):
            if self.pulses == 1:
                self.started = t
            else:
                self.fault("a second pulse while reprogramming")
