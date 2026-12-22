"""Compare two IR report states from a rerun in the same directory."""
import argparse
import json
import math
from pathlib import Path


RUN_TIMES = {"global_route__fastroute__" + task + "_s" for task in (
    "congestion_rsmt", "finalization", "initial_rsmt", "monotonic",
    "new_route_l", "overflow_iterations", "route_l", "route_z", "spiral")}


def compare(left, right):
    a, b = dict(left), dict(right)
    first, second = a.pop("metrics"), b.pop("metrics")
    if a != b or first.keys() != second.keys():
        raise ValueError("Changed inputs, paths or measurement list")
    elapsed = {}
    for key in sorted(first):
        values = [first[key], second[key]]
        if key in RUN_TIMES:
            if any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in values):
                raise ValueError("Invalid elapsed time")
        if values[0] != values[1]:
            if key not in RUN_TIMES:
                raise ValueError("Changed measurement " + key)
            elapsed[key] = values
    return {"metrics": len(first), "time_s": elapsed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("states", nargs=2, type=Path)
    files = parser.parse_args().states
    print(json.dumps(compare(*(json.loads(p.read_bytes()) for p in files)), indent=2))
