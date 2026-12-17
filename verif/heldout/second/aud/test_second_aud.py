"""Non-blind AUD second attempt, SH7058 section 20.3."""
import pytest

from mimic.sim import Sim
from verif.heldout.second.previous import bench_module
from verif.heldout.second.aud.driver import SOURCE, encode, transmit

first = bench_module("runs", "aud")


def burst(branches, divider=8, edge="rising", source=SOURCE):
    sim = Sim()
    length = transmit(sim.host, branches, divider, edge, source)
    sim.run((length + 16) * 2 * divider)
    return sim


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("edge", ["falling", "rising"])
def test_uninterrupted(seed, edge):
    addresses = first.contents(seed)
    sim = burst(enumerate_at_intervals(addresses), divider=1, edge=edge)
    if edge == "falling":
        first.check(sim, addresses)
    else:
        assert first.judge(sim) == addresses
        assert first.frames(first.units(sim)) == first.on_the_wire(addresses)
        check_rising(sim, 2)


def check_rising(sim, period):
    # SH7058 figure 20.3 aligns transitions with rising AUDCK.
    wires = first.wires(sim)
    clock = wires["ck"]
    start = clock.index(1)
    for i in range(start, len(clock)):
        assert clock[i] == ((i - start) % period < period // 2)
        if (i - start) % period:
            assert (sim.out[i] ^ sim.out[i - 1]) & 0x2F00 == 0


def enumerate_at_intervals(addresses):
    return [(2 + 10 * i, address) for i, address in enumerate(addresses)]


@pytest.mark.parametrize("seed", [1, 2, 3])
@pytest.mark.parametrize("edge", ["falling", "rising"])
def test_interrupted(seed, edge):
    addresses = first.contents(seed, n=80)
    pads, whole = first.manual_wave(addresses, clocks=16, seed=seed, gaps=(0, 2), cuts=0.3)
    # Give the driver only the branch times and original addresses. Compare
    # every unit, including discarded fragments, to the round's manual wave.
    expected = [(p >> first.SYNC & 1, p >> first.DATA & 15) for p in pads[::16]]
    times = [i for i, (sync, u) in enumerate(expected) if sync and u != 3]
    assert len(times) == len(addresses)
    sim = burst(zip(times, addresses), edge=edge)
    assert len(whole) < len(addresses)
    if edge == "falling":
        first.clock_is_steady(sim, 16)
    else:
        check_rising(sim, 16)
    assert first.units(sim)[:len(expected)] == expected
    assert first.judge(sim) == whole
    assert first.listen(sim.out) == whole


def test_figure_20_3():
    sim = burst([(60, 0x12345678), (71, 0x87654321), (74, 0x1234ABCD)], divider=4)
    assert first.units(sim)[71:79] == [(1, 11), (0, 1), (0, 2), (1, 10),
                                       (0, 13), (0, 12), (0, 11), (0, 10)]
    assert first.judge(sim) == first.listen(sim.out) == [0x12345678, 0x1234ABCD]


def test_missing_sync():
    addresses = first.contents(1)
    sim = burst(enumerate_at_intervals(addresses), source=SOURCE.replace("out pins, 8", "out pins, 4"))
    assert first.judge(sim) != addresses


@pytest.mark.parametrize("edge", ["falling", "rising"])
def test_store_limit(edge):
    # A header, eight data units and one idle fill the last ten slots.
    addresses = [0xFFFFFFFF, 0, 0x12345678]
    sim = burst(zip([2, 11, 2036], addresses), divider=1, edge=edge)
    assert first.judge(sim) == addresses
    assert first.frames(first.units(sim)) == first.on_the_wire(addresses)
    with pytest.raises(ValueError, match="capacity"):
        encode([(2037, addresses[-1])])
