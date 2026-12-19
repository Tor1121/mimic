"""Check the real watchdog interval and the sensitivity of the peer."""
import pytest

from exercise import bursts, peer
from line48 import sample_frame


def test_default_link_pulse():
    sim, _, _ = peer()
    start = len(sim.out)
    sim.run(768020)
    (at, pulse), = bursts(sim, start)
    assert 768000 <= at - start <= 768003
    assert pulse == [1] * 5


def test_peer_rejects_bad_data_and_moved_midpoints():
    sim, _, port = peer()
    start = len(sim.out)
    port.send(bytes(60))
    sim.run(4000)
    (_, wave), = bursts(sim, start)
    assert sample_frame(wave) == bytes(60)

    moved = wave.copy()
    moved[3] = moved[2]  # one clock late at the first midpoint
    with pytest.raises(AssertionError):
        sample_frame(moved)

    # The centre of bit 80 carries the opposite data, correctly timed.
    # A peer which did not check the checksum could accept this.
    wrong = wave.copy()
    for clock in range(1 + 16 * 24, 1 + 16 * 24 + 5):
        wrong[clock] ^= 3
    with pytest.raises(AssertionError):
        sample_frame(wrong)
