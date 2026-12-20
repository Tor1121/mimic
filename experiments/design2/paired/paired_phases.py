"""Vary the time of the launch relative to the sender and the arriving data."""
from mimic.peers_eth import Cable
from mimic.sim import Sim
from check_pair import Watch
from pair48 import Pair48
from send import bursts, decode
from test_eth_ping import echo_request, eth_ping
from util import EXAMPLES


def exercise(phase, late):
    line = Cable(sample_ns=500 / 48, seed=phase + 1)

    def sample():
        return line.sample() << 6

    sim = Sim(pads=sample, mid=sample)
    watch = Watch(sim)
    outgoing = eth_ping.answer(echo_request(phase, size=1472))
    incoming = echo_request(phase + 1, size=1472)
    pair = Pair48(sim.host, outgoing, examples=EXAMPLES)
    sim.run(phase)
    start = len(sim.out)
    pair.start()
    if late:
        sim.run(72000)
        assert pair.poll() is None
    # Change phase at the input as well. Use both allowed frequency extremes.
    gap = (phase + 0.5) * (1000 / 48) / 24
    ppm = 100 if phase % 2 == 0 else -100
    line.send(incoming, gap=gap, bit_ns=100 / (1 + ppm * 1e-6), jitter=5)
    if phase % 3:
        sim.run(60000)
    else:
        # Frequent polling while the store is still in use.
        for _ in range(1000):
            assert pair.poll() is None
        sim.run(60000)
    assert pair.poll() == (incoming, True)
    (at, wave), = bursts(sim, start)
    assert decode(wave) == outgoing
    watch.check_launch()
    assert [a for a, _ in watch.reads] == list(range(261, 1024))
    assert [a for a, _ in watch.writes] == list(range(761))
    fetched = dict(watch.reads)
    gaps = [t - fetched[a] for a, t in watch.writes if a >= 261]
    assert len(gaps) == 500
    assert min(gaps) >= 18608
    return start, at + 2, min(gaps)


def test_both_directions_at_each_launch_phase():
    results = [exercise(phase, False) for phase in range(24)]
    assert {start % 24 for start, _, _ in results} == set(range(24))
    assert len({at % 24 for _, at, _ in results}) == 1
    assert len({at - start for start, at, _ in results}) == 24
    print("Minimum gap, all phases", min(gap for _, _, gap in results))


def test_the_receiver_can_wait_for_its_packet():
    exercise(0, True)
