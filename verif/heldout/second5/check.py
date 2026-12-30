"""Run from second5 with PYTHONPATH=../../../sw, one family per process."""
from itertools import groupby
from pathlib import Path
import sys

from mimic.sim import Sim


def listen(wire, wrong=False):
    samples = iter(())
    sim = Sim(store=True, pads=lambda: next(samples, 0))
    driver.arm(sim, wrong)
    start = len(sim.oe)
    samples = iter(wire)
    got = driver.receive(sim, len(wire))
    assert len(sim.oe) == start + len(wire) + driver.DRAIN
    assert not any(sim.oe)
    return got


def pairs(rows):
    return bytes(level for high, low in rows for level, us in ((1, high), (0, low))
                 for _ in range(round(us * driver.RX_HZ / 1e6)))


def stretch(wire, scale):
    return b''.join(bytes([level]) * round(len(list(run)) * scale)
                    for level, run in groupby(wire))


def check(good, bad, expected, partial=None):
    if partial is None:
        partial = good[len(good.rstrip(b'\0')) // 2:]
    for scale in (1, .96, 1.04):
        got = listen(stretch(good, scale))
        assert got == expected, (scale, got, expected)
    assert listen(good, True) != expected
    assert listen(bad) == []
    for prefix in (partial, bad):
        got = listen(prefix + good)
        assert got == expected, (got, expected)
    print(name, 'passed', expected, 'DRAIN', driver.DRAIN)


if __name__ == '__main__':
    name = sys.argv[1]
    sys.path.insert(0, str(Path(__file__).parent / name))
    import driver
    import cases
    cases.run(check, pairs, listen)
