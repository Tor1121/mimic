"""Compare the same strobes on two chips, with a second baseline using all four machines."""
import os
from collections import Counter

import pytest

from mimic import regs as R
from mimic.sim import Sim
from endpoints import arm, request, reply, scan, stimuli

TRIAL = os.environ["RECEIVE_BUILD"]
assert TRIAL in ("main40", "follow48")
assert hasattr(R, "PIN_MATCH_B") == (TRIAL == "follow48")
PROGRAMS = ["two", "poll", "three"] if TRIAL == "follow48" else ["poll", "three"]


def test_addresses():
    assert [n for n in range(128) if reply(n) == 1] == [42, 43, 46, 47]
    assert [n for n in range(128) if reply(n) == 2] == [84, 85, 86, 87]
    assert sum(reply(n) == 0 for n in range(128)) == 120


@pytest.mark.parametrize("program", PROGRAMS)
def test_probe(program):
    sim = Sim()
    sim.pads_in = 0x180
    used = arm(sim.host, program)
    assert used == {"two": [4, 4], "poll": [4, 7], "three": [4, 7, 7, 7]}[program]
    sim.run(24)
    for address in [42, 55, 84, 0, 47, 43, 87]:
        item = request(address, 3, 2, 1)
        wave = scan(sim, item)
        result = reply(address)
        first = 5 if program == "two" or result == 1 else 7
        if result:
            assert wave[0][0] == result
            assert wave[0][1] == (2 if result == 1 else 1)
            assert first <= wave[0][2] <= first + (2 if program == "poll" and result == 2 else 0)
        else:
            assert not wave


@pytest.mark.parametrize("program", PROGRAMS)
def test_same_start_times(program):
    sim = Sim()
    sim.pads_in = 0x180
    arm(sim.host, program)
    sim.run(24)
    totals = Counter()
    latencies = Counter()
    for item in stimuli():
        if item is None:
            sim.run(1)
            continue
        wave = scan(sim, item)
        code = reply(item.address)
        if not code:
            assert not wave
        elif not wave:
            assert program == "poll" and code == 2 and item.width <= 2
        else:
            expected = item.a if code == 1 else item.b
            assert all((sel, data) == (code, expected) for sel, data, _ in wave)
            assert [j for _, _, j in wave] == list(range(wave[0][2], wave[-1][2] + 1))
            latencies[code, wave[0][2]] += 1
        totals[code, item.width, bool(wave)] += 1
    for width in (1, 2, 3, 4, 5, 8):
        assert totals[0, width, False] == 2880
        assert totals[1, width, True] == 96
        expect = min(3, width) * 32 if program == "poll" else 96
        assert totals[2, width, True] == expect
        assert totals[2, width, False] == 96 - expect
    b = {"two": {5: 576}, "poll": {7: 192, 8: 160, 9: 128}, "three": {7: 576}}[program]
    assert dict(latencies) == {(1, 5): 576, **{(2, n): count for n, count in b.items()}}
