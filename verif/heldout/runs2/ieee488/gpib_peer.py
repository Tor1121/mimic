"""The rest of a GPIB bus, for the bench: one device that listens or talks.

Written from the same primer as the program (Keithley 501-904-01, chapter
7), and separately from it. It is on the wires of `mimic.sim.Sim` through
the `pads` callable, sees the chip's pads one clock late, as a real device
would at best, and keeps a list of everything the chip did that the
handshake does not allow.

Wires are levels: 1 is high, which is "let go"; the bus is wired-AND.
"""
DIO, EOI, ATN, IFC, REN, DAV, NRFD, NDAC, SRQ = 0, 8, 9, 10, 11, 12, 13, 14, 15


class Peer:
    def __init__(self, delays=(2, 3, 2, 3), settle=3, seed=None):
        """`delays`: clocks from DAV low to NRFD low, from there to NDAC high,
        from DAV high to NDAC low, from there to NRFD high. `settle`: clocks
        from data to DAV when it talks. With `seed`, every delay is drawn
        anew for every byte, between 1 and 12 clocks."""
        self.sim = None
        self.delays, self.settle = delays, settle
        self.rng = __import__("random").Random(seed) if seed is not None else None
        self.drive = 0xFFFF            # what the peer puts on the wires (0: pulls low)
        self.log = []                  # the same, one entry per clock
        self.mode = "off"              # "listen", "talk", "off"
        self.heard = []                # (byte, eoi, atn) accepted as a Listener
        self.queue = []                # (byte, eoi, atn) to say as a Talker
        self.said = 0
        self.poll_line = None          # DIO line (1..8) to answer a parallel poll on
        self.answering = None
        self.also = []                 # more devices on the wires, stepped with this one
        self.violations = []
        self.state, self.timer, self.latched = "ready", 0, None

    # ---- wires -------------------------------------------------------------------------
    def chip(self):
        """Levels of the chip's side of the sixteen wires, as of the last clock."""
        if not self.sim.out:
            return 0xFFFF
        out, oe = self.sim.out[-1], self.sim.oe[-1]
        return ((out | ~oe) & 0xFF) | (out & 0xFF00)

    def pads(self):
        """Called by the bench once a clock, before the chip's step. Other
        devices on the same wires are in `self.also`."""
        wire = self.chip() & self._all()
        for dev in [self] + self.also:
            dev._step(wire)
        self.log.append(self._all())
        return self.chip() & self.log[-1]

    def _all(self):
        drive = self.drive
        for dev in self.also:
            drive &= dev.drive
        return drive

    def bus(self, start=0):
        """The sixteen wires, one number per clock: what an analyser sees."""
        s = self.sim
        return [(((o | ~e) & 0xFF) | (o & 0xFF00)) & p
                for o, e, p in list(zip(s.out, s.oe, self.log))[start:]]

    def _pull(self, pin, low):
        self.drive = (self.drive & ~(1 << pin)) | (0 if low else 1 << pin)

    def _d(self, k):
        return self.rng.randrange(1, 13) if self.rng else self.delays[k]

    # ---- roles -------------------------------------------------------------------------
    def listen(self):
        self.mode, self.state = "listen", "ready"
        self._pull(NRFD, False)
        self._pull(NDAC, True)

    def talk(self, items, then="off"):
        """`items`: (byte, eoi, atn) triples: with atn, the peer is the
        Controller sending a command. `then`: the role it takes when it
        has said them all and let its lines go."""
        self.mode, self.state, self.timer, self.then = "talk", "put", 0, then
        self.queue, self.said = list(items), 0
        self._pull(NRFD, False)
        self._pull(NDAC, False)

    def off(self):
        self.mode = "off"
        self.drive = 0xFFFF

    def _step(self, wire):
        low = lambda pin: not (wire >> pin) & 1
        # a parallel poll: EOI and ATN together; answer on one data line
        if self.mode != "talk":
            asked = low(EOI) and low(ATN)
            if asked and self.poll_line is not None and self.answering is None:
                self.answering = DIO + self.poll_line - 1
                self._pull(self.answering, True)
            elif not asked and self.answering is not None:
                self._pull(self.answering, False)
                self.answering = None
        if self.mode == "listen":
            self._listen(wire, low)
        elif self.mode == "talk":
            self._talk(wire, low)

    def _listen(self, wire, low):
        lines = wire & 0x03FF                       # DIO, EOI, ATN
        if self.state == "ready":
            if low(DAV):
                self.latched = lines
                self.state, self.timer = "busy", self._d(0)
        elif self.state in ("busy", "taking", "taken"):
            if low(DAV) and lines != self.latched:
                self.violations.append("the lines changed while DAV was asserted")
                self.latched = lines
            if self.state == "busy":
                self.timer -= 1
                if self.timer <= 0:
                    self._pull(NRFD, True)
                    self.state, self.timer = "taking", self._d(1)
            elif self.state == "taking":
                if not low(DAV):
                    self.violations.append("DAV was let go before NDAC")
                self.timer -= 1
                if self.timer <= 0:
                    v = ~self.latched
                    self.heard.append((v & 0xFF, bool(v >> EOI & 1), bool(v >> ATN & 1)))
                    self._pull(NDAC, False)
                    self.state = "taken"
            elif not low(DAV):
                self.state, self.timer = "closing", self._d(2)
        elif self.state == "closing":
            if low(DAV):
                self.violations.append("DAV was asserted while NRFD was")
            self.timer -= 1
            if self.timer <= 0:
                if not self.drive >> NDAC & 1:      # (NDAC already pulled by me: NRFD's turn)
                    self._pull(NRFD, False)
                    self.state = "ready"
                else:
                    self._pull(NDAC, True)
                    self.timer = self._d(3)

    def _talk(self, wire, low):
        if self.state == "put":
            if self.said == len(self.queue):
                self.drive |= 0x13FF                # the data lines, EOI, ATN and DAV let go
                if self.then == "listen":
                    self.listen()
                else:
                    self.mode = "off"
                return
            byte, eoi, atn = self.queue[self.said]
            self.drive = ((self.drive & ~0x3FF) | (~byte & 0xFF)
                          | (0 if eoi else 1 << EOI) | (0 if atn else 1 << ATN))
            self.state, self.timer = "settle", self.rng.randrange(1, 13) if self.rng else self.settle
        elif self.state == "settle":
            self.timer -= 1
            if self.timer <= 0 and not low(NRFD) and low(NDAC):
                self._pull(DAV, True)
                self.state = "valid"
        elif self.state == "valid":
            if not low(NDAC):
                self._pull(DAV, False)
                self.said += 1
                self.state = "put"
