"""Long DCF77 checks. From sw after building verif/replay, run

    PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder ../verif/dcf77_duration.py

The first run exceeds the 102 minutes that fit as prepared frames.
The second checks one pulse with the production clock divider.
"""
from datetime import datetime, timedelta
import importlib.util
from pathlib import Path

from mimic.drivers.dcf77 import Dcf77Clock
from mimic.sim import Sim


def test_more_than_store():
    p = Path(__file__).resolve().parent / "heldout/runs2/dcf77/driver.py"
    spec = importlib.util.spec_from_file_location("heldout_dcf", p)
    dcf = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dcf)
    t = datetime(2039, 12, 31, 23, 5)
    sim = Sim()
    dev = Dcf77Clock(sim.host, 6, t.year, t.month, t.day, t.isoweekday(), t.hour, t.minute, 640)
    sim.run(640)
    start = sim.wave(6).index(1)
    overlap = len(sim.out) - start
    for _ in range(105):
        sim.run(640 * 60)
        wave = sim.wave(6)[start:start + 640 * 60]
        bits = dcf.frame(t.minute, t.hour, t.day, t.isoweekday(), t.month, t.year - 2000)
        for j, bit in enumerate(bits + [None]):
            high = 64 * (1 + bit) if bit is not None else 0
            assert wave[640 * j:640 * (j + 1)] == [1] * high + [0] * (640 - high), (t, j)
        assert all(oe == 64 for oe in sim.oe[start:])
        t += timedelta(minutes=1)
        # Keep only the overlap with the next minute. No access to the bus.
        for trace in (sim.inp, sim.oe, sim.out, sim.pc):
            del trace[:-overlap]
        start = 0
    dev.stop()
    assert not sim.oe[-1]


def test_first_mark_at_40_mhz():
    sim = Sim()
    dev = Dcf77Clock(sim.host, 6, 2024, 2, 28, 3, 23, 59)
    edges = []
    high = False
    for i in range(6_500_000):
        sim.model.step(0, None, None)
        mark = bool(sim.model.pads_out & 64)
        if mark != high:
            edges.append(i)
            high = mark
            if len(edges) == 2:
                break
    assert len(edges) == 2 and edges[1] - edges[0] == 4_000_000
    dev.stop()
