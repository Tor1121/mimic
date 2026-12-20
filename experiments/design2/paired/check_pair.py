"""Put one complete ping reply on the wire while a different ping arrives."""
import random
from zlib import crc32

import pytest

from mimic import regs
from mimic.peers_eth import Cable
from mimic.sim import Sim
from pair48 import Pair48
from send import bursts, decode
from test_eth_ping import echo_request, eth_ping
from util import EXAMPLES


class Watch:
    """Record the controller's decisions, excluding the host's read-ahead."""
    def __init__(self, sim):
        self.sim = sim
        self.reads = []
        self.writes = []
        self.requests = []
        self.plan = sim.model._plan
        sim.model._plan = self.observe

    def observe(self, bus):
        decisions = self.plan(bus)
        fetch = decisions[4]
        clock = len(self.sim.out)
        if bus:
            self.requests.append((clock, bus))
        if fetch:
            kind, addr = fetch
            assert kind in ("tx", "rx_store")
            queue = self.reads if kind == "tx" else self.writes
            queue.append((addr, clock))
        return decisions

    def check_launch(self):
        at, = [t for t, bus in self.requests if bus == ("w", regs.IRQ_FORCE, 0x30)]
        tx, = [t for t, (op, addr, *_) in self.requests if op == "w" and addr == regs.STREAM_TX]
        assert at - tx >= 13
        assert self.reads[1][1] < at
        addresses = {regs.IRQ, regs.sm_reg(0, regs.SM_ADDR), regs.sm_reg(3, regs.SM_ADDR)}
        last = at
        for t, bus in self.requests:
            if at < t <= self.writes[-1][1]:
                assert bus[0] == "r" and bus[1] in addresses
                assert t - last >= 4
                last = t


def run_pair(tx, rx, *, spi=False, early=False, ppm=100, seed=1, bad=False, phase=0):
    line = Cable(sample_ns=500 / 48, seed=seed)

    def sample():
        return line.sample() << 6

    sim = Sim(spi=spi, mid=sample, pads=sample)
    watch = Watch(sim)
    sim.run(phase)
    pair = Pair48(sim.host, tx, examples=EXAMPLES)
    sent = tx.ljust(60, b"\0")
    assert pair.frame == sent
    with pytest.raises(RuntimeError, match="Start both"):
        pair.poll()
    start = len(sim.out)
    crc = (crc32(rx) ^ 1).to_bytes(4, "little") if bad else None
    line.send(rx, gap=3500 if spi else 0, bit_ns=100 / (1 + ppm / 1e6), jitter=5, crc=crc)
    if early:
        # Deliberately violate the contract on the bus. Keep both machines intact.
        write = sim.bus.write

        def split(address, word):
            assert address == regs.IRQ_FORCE and word == 0x30
            write(address, 0x20)
            sim.run(24000)
            write(address, 0x10)
            sim.bus.write = write

        sim.bus.write = split
    pair.start()
    with pytest.raises(RuntimeError, match="Reset"):
        pair.start()
    for _ in range(24000):
        got = pair.poll()
        if got is not None:
            break
        assert len(sim.out) - start < 90000
    else:
        pytest.fail("A transfer never completed")
    assert got == (rx, not bad)
    assert pair.poll() is None
    assert sim.host.stream_left() == (0, False)
    (_, wave), = bursts(sim, start)
    first = 1024 - (len(sent) + 13) // 2
    assert [a for a, _ in watch.reads] == list(range(first, 1024))
    times = dict(watch.reads)
    assert [a for a, _ in watch.writes] == list(range((len(rx) + 4) // 2 + 2))
    shared = [(t - times[a], a) for a, t in watch.writes if a >= first]
    if early:
        assert min(shared)[0] < 0
        with pytest.raises(AssertionError):
            decode(wave)
    else:
        watch.check_launch()
        assert decode(wave) == sent
        if shared:
            assert min(shared)[0] >= 18608
    return shared


@pytest.mark.parametrize("spi", [False, True])
def test_full(spi):
    tx = eth_ping.answer(echo_request(11, size=1472))
    rx = echo_request(12, size=1472)
    assert len(tx) == len(rx) == 1514
    times = run_pair(tx, rx, spi=spi, ppm=-100 if spi else 100)
    assert len(times) == 500
    print("Minimum observed gap, address", spi, min(times))


@pytest.mark.parametrize("a,b", [(0, 60), (514, 1514), (515, 1514), (1514, 60),
                                 (1513, 1513), (1514, 1514)])
def test_lengths(a, b):
    rng = random.Random(16 * a + b)
    times = run_pair(rng.randbytes(a), rng.randbytes(b), seed=b, bad=(a == b))
    assert len(times) == max(0, (max(a, 60) + 13) // 2 + (b + 4) // 2 + 2 - 1024)


def test_early_receive_overwrites_the_send():
    run_pair(bytes([170]) * 1514, bytes([85]) * 1514, early=True)


def test_bad_arguments_do_not_touch_memory():
    sim = Sim()
    for frame, kw in [(bytes(1515), {}), (bytes(60), {"rd": None}),
                      (bytes(60), {"rd": 5})]:
        with pytest.raises(ValueError):
            Pair48(sim.host, frame, examples=EXAMPLES, **kw)
    assert not sim.out
