"""Check every store access, including the transfer after the last host bit."""
import math

import pytest

from eth_10base_t import edges
from mimic.drivers.ethernet import StoreEthernet
from test_ethernet_store_rx import RD, RX, TD, TX, packet
from util import Bench


class ObservedMemory(list):
    """A Python zero is no evidence that silicon has written this word."""

    def __init__(self, data):
        super().__init__(data)
        self.begin()

    def begin(self):
        self.writes = []
        self.reads = []
        self.early = []
        self.seen = set()

    def __getitem__(self, address):
        if address not in self.seen:
            self.early.append(address)
        self.reads.append(address)
        return super().__getitem__(address)

    def __setitem__(self, address, value):
        self.writes.append((address, value))
        self.seen.add(address)
        super().__setitem__(address, value)


class Wire:
    def __init__(self, clock):
        self.half = 500 / clock
        self.now = self.value = 0
        self.edge = None

    def send(self, raw, cut=None):
        assert self.edge is None
        changes = list(edges(raw, start=self.now + 503.7, cut=cut, ppm=100, jitter=5, seed=1))
        self.events = iter(changes)
        self.edge = next(self.events)
        return math.ceil((changes[-1][0] - self.now) / (2 * self.half))

    def sample(self):
        if self.edge and self.edge[0] <= self.now:
            _, self.value = self.edge
            self.edge = next(self.events, None)
        self.now += self.half
        return self.value << RD


# The replay tool deliberately omits instrumented stores. Exercise exactly
# the same host calls twice, once observing the memory and once with the
# stock list, so the second trace goes through the normal hardware replay.
@pytest.fixture(params=[True, False], ids=["observe", "replay"])
def observe(request):
    return request.param


def setup(clock, spi, driver, observe):
    line = Wire(clock)
    bench = Bench(spi=spi, pads=line.sample, mid=line.sample)
    mem = None
    if observe:
        mem = bench.model.mem = ObservedMemory(bench.model.mem)
    if clock == 48:
        bench.host.manchester_rx_clock(48, follow=True)
    port = driver(bench.host, TX, RX, TD, RD, pulse_log2=None)
    port.listen()
    assert port.poll_raw() is None
    return bench, line, mem, port


def drain(bench, line, port, raw, cut=None):
    bench.run(line.send(raw, cut))
    for _ in range(64):
        result = port.poll_raw()
        if result is not None:
            assert port.poll_raw() is None
            return result
    pytest.fail("receiver did not finish")


@pytest.mark.parametrize("clock", [40, 48])
def test_unwritten_next_word(clock, observe):
    bench, line, mem, port = setup(clock, False, StoreEthernet, observe)
    raw = packet(65)
    assert drain(bench, line, port, raw) == (raw, True)
    bench.run(3)
    if observe:
        assert [at for at, word in mem.writes] == list(range(34))
        assert mem.early == [34]


@pytest.mark.parametrize("clock,spi", [(40, False), (48, False), (48, True)])
def test_read_through_crc(clock, spi, observe):
    from guarded import GuardedEthernet

    original = RX["ethernet_store_rx"].instructions[:]
    bench, line, mem, port = setup(clock, spi, GuardedEthernet, observe)
    assert RX["ethernet_store_rx"].instructions == original
    assert port.WORDS == 762
    for case in ("bad", "cut", "over", "max", "odd", "even"):
        if spi and case in ("cut", "over", "max"):
            continue
        raw = packet({"cut": 156, "over": 1519, "max": 1518, "odd": 65}.get(case, 64))
        if case == "bad":
            raw = raw[:-1] + bytes([raw[-1] ^ 1])
        cut = 137 * 8 + 3 if case == "cut" else None
        n = min(cut or len(raw) * 8, 1518 * 8)
        count = n // 16 + 2
        good = case in ("max", "odd", "even")
        # The receiver also refreshes a cached word it overwrites.
        ptr = bench.model.ptr
        assert drain(bench, line, port, raw, cut) == (raw[:n // 8], good)
        bench.run(3)
        if observe:
            assert not mem.early
            assert [at for at, _ in mem.writes] == list(range(count + 1))
            assert mem.writes[-1] == (count, 0)
            refresh = [ptr] if ptr <= count else []
            assert mem.reads == refresh + list(range(count + 1))
            mem.begin()
        assert bench.host.rx_empty(0)
        assert not bench.host.stream_left(rx=True)[1]
        if case != "even":
            port.listen()
