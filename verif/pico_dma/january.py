"""Export the exact host traffic and expected digital peer data from replay.

Run from the repository root with PYTHONPATH=sw. Reset between cases.
An exchange is one CS assertion. Model read values are for review, never
send them back to a live chip.
"""

import argparse
import json
from fractions import Fraction
from pathlib import Path

import vectors
from test_mimic import COST, exercise
from traffic import paths, plans


def clocks(job):
    """Map each Pico system MHz to the corresponding Mimic MHz (exact rationals).
    The RTL has no time unit. Scale each whole-clock trace to the PIO bit rate.
    """
    if job in ("eth", "ping"):
        ticks = 2 if job == "eth" else 4
        return {48: Fraction(48 * 64 * ticks, 307), 125: 10 * ticks}
    if job == "ls24":
        return {125: Fraction(125 * 64 * 16, 5333)}
    if job == "ls":
        return {48: 48}
    if job == "fs":
        return {48: 48, 125: Fraction(125 * 64 * 4, 667)}
    return dict.fromkeys((48, 125), 5 if job in ("record", "capacity") else 48)


def export(path):
    path.mkdir(exist_ok=True, parents=True)
    for name, data in vectors.images():
        (path / (name + ".bin")).write_bytes(bytes(data))
    for job in COST:
        result, phases = exercise(job)
        if result != COST[job]:
            raise ValueError(f"{job} changed, check the measurement before export")
        print(job, *result)
        (path / (job + ".json")).write_text(
            json.dumps(
                {
                    "job": job,
                    "mimic_MHz_by_pico_MHz": {f: str(v) for f, v in clocks(job).items()},
                    "setup": phases[0],
                    "messages": phases[1:],
                    "alternatives": {
                        route: [[t.export() for t in phase] for phase in plans(job, phases, route)]
                        for route in paths(job)
                        if route != "driver"
                    },
                },
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    export(parser.parse_args().directory)
