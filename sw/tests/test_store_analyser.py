"""A pre-trigger recording using only the existing store and pin matcher."""
import pytest

from mimic import regs as R
from mimic.drivers.logic_analyser import StoreAnalyser
from mimic.sim import Sim


@pytest.mark.parametrize("before,after", [(0, 0), (0, 1023), (1, 1), (513, 767),
                                          (1023, 0), (1023, 1), (1024, 0), (1025, 17),
                                          (3062, 1023), (4096, 100)])
def test_single_sample_trigger_across_wrap(before, after):
    # Change every pad between samples. Match exactly once, for one clock.
    # Also match *between* samples to detect testing one tick too early.
    t0 = -10**9

    def pads():
        t = sim.model.cycle - t0
        hit = t in (-1, 5 * before)
        return (0x8000 if hit else 1) | ((t * 257) & 0x7FFE)

    sim = Sim(pads=pads)
    sim.bus.write(R.INPUT_SYNC_BYPASS, 65535)
    scope = StoreAnalyser(sim.host, (before + after) % 4)
    scope.arm({15: 1, 0: 0}, after=after)
    t0 = sim.model.cycle + 5       # PULL, two OUTs, MOV, IN X
    sim.run(5 * (before + after + 2))
    assert scope.done()
    samples, trigger = scope.read()
    first = max(0, before + 1 + after - 1024)
    assert samples == [sim.inp[t0 + 5 * i] for i in range(first, before + 1 + after)]
    assert trigger == before - first and samples[trigger] & 0x8001 == 0x8000
    assert not scope.done()
    assert sim.bus.read(R.STREAM_RX) == sim.bus.read(R.PIN_MATCH) == 0
    assert sim.model.sm_enable == 0


def test_poll_cancel_and_arm_again():
    sim = Sim()
    scope = StoreAnalyser(sim.host, 1)
    with pytest.raises(RuntimeError):
        scope.read()
    with pytest.raises(ValueError):
        scope.arm({})
    for bad in (-1, 1024):
        with pytest.raises(ValueError):
            scope.arm({3: 1}, after=bad)
    scope.arm({3: 1}, after=20)
    assert not any(scope.done() for _ in range(40))
    scope.stop()
    assert not scope.done()
    scope.arm({3: 1}, after=1)
    sim.run(27)
    sim.pads_in = 8
    assert any(scope.done() for _ in range(10))
    assert scope.read() == ([0] * 5 + [8, 8], 5)


def test_detect_a_gap_if_another_bus_user_holds_off_the_store():
    sim = Sim()
    scope = StoreAnalyser(sim.host)
    scope.arm({2: 1})
    for _ in range(40):
        sim.bus.read(R.ID)
    sim.pads_in = 4
    sim.run(25)
    with pytest.raises(RuntimeError, match="stalled"):
        scope.read()
    assert not scope.armed
