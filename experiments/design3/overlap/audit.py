# SPDX-License-Identifier: Apache-2.0
"""Memory order and host silence. The controller is observed, never driven."""
from mimic.store import WORDS


class BusAudit:
    def __init__(self, sim):
        self.sim = sim
        self.reads, self.writes, self.requests = [], [], []
        self.plan = sim.model._plan
        sim.model._plan = self.observe

    def observe(self, bus):
        result = self.plan(bus)
        stamp = len(self.sim.out)
        if bus is not None:
            self.requests.append(stamp)
        memory = result[4]
        if memory:
            kind, address = memory
            assert kind in ("tx", "rx_store")
            record = self.reads if kind == "tx" else self.writes
            record.append((address, stamp))
        return result

    def check(self, start, cycles, words, rx_bytes):
        """Check every address, including both unconditional RX pushes."""
        end = start + cycles
        assert not any(start <= t < end for t in self.requests)
        assert sum(t < start for a, t in self.reads) >= 2
        assert self.reads[-1][1] < end and start < self.writes[0][1] < self.writes[-1][1] < end
        assert [a for a, _ in self.writes] == list(range(rx_bytes // 2 + 2))
        first = self.reads[0][0]
        assert [a for a, _ in self.reads] == list(range(first, first + words))
        assert first + words <= WORDS
        when = dict(self.reads)
        return [(t - when[a], a) for a, t in self.writes if a in when]
