"""The bench keeps the chip's time: python3 -m pytest -q verif/invented/test_bench.py"""
from pathlib import Path
import sys

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bench  # noqa: E402


def play(edges, phase, candidate="pulse.py"):
    """Send edges on A at whole nanoseconds. Returns the chip's edges on B."""
    child, got = bench.Child(HERE / candidate, phase, "AB"), []
    now, due, wake = 0, 0, True
    edges = list(edges)
    drive, due = child.step(0, {}, True)
    try:
        for _ in range(2_000_000):
            nxt = [t for t in (due, edges[0][0] if edges else None) if t is not None]
            if not nxt:
                assert child.close() == 0
                return got, now
            now = min(nxt)
            changes = {}
            if due == now:
                drive, due = child.step(now, {}, True)
                assert due is None or due > now
                for wire, level in drive.items():
                    changes[wire] = 1 if level is None else level
                    got.append((now, wire, changes[wire]))
            if edges and edges[0][0] == now:
                changes["A"] = edges.pop(0)[1]
            if changes:
                none, due = child.step(now, changes, False)
                assert none == {}
        raise AssertionError("never quiet")
    finally:
        child.process.kill()


@pytest.mark.parametrize("phase", [0, 7, 14, 20])
def test_pulse(phase):
    rises = [100_500, 200_001, 3_300_017]      # the last one after the chip fell asleep
    got, _ = play([e for r in rises for e in ((r - 500, 0), (r, 1))], phase)
    assert [(w, v) for _, w, v in got] == [("B", 0), ("B", 1)] * 3
    for rise, (fall, _, _), (up, _, _) in zip(rises, got[::2], got[1::2]):
        assert up - fall in (208, 209)                         # ten clocks at 48 MHz
        assert any(phase + k * 125 // 6 == fall for k in range(fall * 6 // 125 - 2, fall * 6 // 125 + 2))
        delay = fall - rise
        assert 62 <= delay <= 125, delay                       # synchroniser, wait, set, pad


def test_play():
    """The tool the writers get sees what the bench sees."""
    from play import Script, play
    trace, _ = play(Script([(50_000, {"A": 0}), (51_000, {"A": None})]), HERE / "pulse.py", "AB", 7)
    assert [c for _, c in trace] == [{"A": 0}, {"A": 1}, {"B": 0}, {"B": 1}]
    assert 62 <= trace[2][0] - 51_000 <= 125 and trace[3][0] - trace[2][0] in (208, 209)


def test_the_last_requests_of_practice_lane():
    """The rehearsal through the writers' tool: every answer is what the sheet asks for."""
    sys.path.insert(0, str(HERE / "practice" / "hidden"))
    import batch1  # noqa: F401
    import link
    from engine import decode, specs
    from play import play
    spec, start = specs[1], 36
    requester = link.Requester(spec, 5)
    requester.index = start
    trace, _ = play(requester, HERE / "rehearsal" / "lane.py", "A", 3)
    assert requester.index == 40
    frames, runs, last, level = [], [], None, 1
    for at, change in trace:                    # an idle time ends an exchange
        if last is not None and level and at - last >= spec.quiet:
            frames, runs = frames + [runs], []
        elif last is not None:
            runs.append((int(not level), at - last))
        last, level = at, change["A"]
    frames.append(runs)
    assert len(frames) == 40 - start
    for runs, (_, _, expected) in zip(frames, requester.cases[start:]):
        end = next((i + 1 for i, run in enumerate(runs) if link.terminal(spec, run)), len(runs))
        assert (decode(spec, runs[end + 1:], 1) if runs[end:] else None) == expected
