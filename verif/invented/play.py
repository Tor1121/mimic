"""For the writer of a program: let your own requester talk to it.

    from play import play
    trace, end = play(requester, "candidate.py", "AB")

`requester` is an object with step(now_ns, changes, wake) -> (drive, next_ns),
as INTERFACE.txt describes it. `trace` is a list of (ns, {wire: level}), what an
instrument on the wires would record. `phase` moves the chip's clock edges by 0
to 20 ns. Set INVENTED_VERILOG=1 to run the chip's Verilog as well.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import Child  # noqa: E402

QUIET = 1_000_000


class Script:
    """A requester that only sends: edges is a list of (ns, {wire: 0 or None})."""

    def __init__(self, edges):
        self.edges = sorted(edges, key=lambda e: e[0])

    def step(self, now, changes, wake):
        drive = {}
        while wake and self.edges and self.edges[0][0] <= now:
            drive.update(self.edges.pop(0)[1])
        return drive, self.edges[0][0] if self.edges else None


def play(requester, candidate, wires, phase=0, limit=20_000_000):
    child = Child(Path(candidate).resolve(strict=True), phase, wires)
    sides, due = (requester, child), [0, 0]
    pulls, level, trace = ({}, {}), dict.fromkeys(wires, 1), []
    try:
        for _ in range(limit):
            alarms = [t for t in due if t is not None]
            if not alarms:
                if child.close():
                    raise RuntimeError("the candidate ended with an error")
                return trace, (trace[-1][0] if trace else 0) + QUIET
            now, changes = min(alarms), {}
            for i in [i for i in (0, 1) if due[i] == now]:
                drive, due[i] = sides[i].step(now, {}, True)
                if due[i] is not None and due[i] <= now:
                    raise ValueError("the next time must be later than now")
                pulls[i].update(drive)
            for wire in wires:
                new = int(pulls[0].get(wire) is None and pulls[1].get(wire) is None)
                if new != level[wire]:
                    changes[wire] = level[wire] = new
            if changes:
                trace.append((now, changes))
                for i in (0, 1):
                    drive, due[i] = sides[i].step(now, dict(changes), False)
                    if drive:
                        raise ValueError("a change is only answered at an alarm")
        raise RuntimeError("no end after %d events" % limit)
    finally:
        if child.process.poll() is None:
            child.process.kill()
