# SPDX-License-Identifier: Apache-2.0
"""Clock the Ethernet line on both edges, USB and the SPI idle check once."""
from hashlib import sha256

from mimic.sim import Sim
from traffic import DP, HALF, RD


class Bench:
    """No register transaction may occur between the first and last trial."""

    def __init__(self, driver, *args, capture=False, offer_words=7, **kwargs):
        self.offer_words = offer_words
        self.flags = bytearray() if capture else None
        self.trial = None
        self.published = []
        self._ready = False
        digest = sha256()
        sim = self.sim = Sim(pads=self._pads, mid=self._line)
        self._plan = sim.model._plan

        def setup(bus):
            digest.update((repr(bus) + "\n").encode())
            return self._plan(bus)

        sim.model._plan = setup
        self.port = driver(sim.host, *args, **kwargs)
        sim.run(24)
        self.setup = digest.hexdigest()
        self.start = len(sim.out)
        sim.model._plan = self._observe

    def _observe(self, bus):
        assert bus is None, "host intervened"
        core = self.sim.model.core
        flags = core.irq
        if self.flags is not None:
            self.flags.append(flags)
        if flags & 64 and not self._ready:
            if self.offer_words is not None:
                assert len(core.fifo[2].tx) == self.offer_words
            self.published.append((self.clocks, (flags >> 1) & 1, bool(flags & 16)))
        self._ready = bool(flags & 64)
        return self._plan(bus)

    @property
    def clocks(self):
        return len(self.sim.out) - self.start

    def _line(self):
        if self.trial is None:
            return 0
        while self.event and self.event[0] <= self.t:
            _, self.level = self.event
            self.event = next(self.wire, None)
        self.t += HALF
        return self.level << RD

    def _pads(self):
        if self.trial is None:
            return 1 << DP
        model = self.sim.model
        return self.trial.pads(model.pads_out, model.pads_oe) | self._line()

    def run(self, trial):
        self.trial = trial
        self.wire = iter(trial.events)
        self.t = self.level = 0
        self.event = next(self.wire, None)
        self.sim.run(trial.cycles)
        assert not self.event and self.level == 0

    def finish(self):
        self.trial = None
        self.sim.model._plan = self._plan
        return self.port
