"""Measure the provisional route before antenna repair, even if the reroute fails."""
import argparse
import json
from pathlib import Path
import re

from congestion import shared
from prepare import TRIALS


def first_route(log):
    # The next invocation of detailed_route can print the same counters.
    # Mixing its last wire length with the first set of shorts is misleading.
    command = "+ detailed_route -droute_end_iter "
    _, start, route = log.partition(command)
    route = route.partition(command)[0]
    if not start or "+ check_antennas" not in route:
        raise ValueError("No completed first route with antenna check")
    rounds = re.findall(r"DRT-0195\] Start (\d+)\w+ "
                        r"(?:optimization|guides tiles|stubborn tiles) iteration", route)
    counts = [int(n) for n in re.findall(r"DRT-0199\]\s+Number of violations = (\d+)\.", route)]
    if not counts or list(map(int, rounds)) != list(range(len(counts))):
        raise ValueError("Missing iteration")
    last = route.rsplit("DRT-0199]", 1)[1]
    table = {}
    if counts[-1]:
        rows = last.partition("Viol/Layer")[2].strip().splitlines()
        if not rows:
            raise ValueError("Missing final violation table")
        layers = rows[0].split()
        for line in rows[1:]:
            if not line.strip() or line.startswith("["):
                break
            name, *values = line.rsplit(None, len(layers))
            table[name] = dict(zip(layers, map(int, values), strict=True))
    if sum(sum(row.values()) for row in table.values()) != counts[-1]:
        raise ValueError("Final violation total differs")

    def last_value(pattern):
        results = re.findall(pattern, last)
        if not results:
            raise ValueError("Missing counter " + pattern)
        return int(results[-1])

    by_layer = {layer: int(length) for layer, length in re.findall(
        r"Total wire length on LAYER (\w+) = (\d+) um\.", last)}
    length = last_value(r"Total wire length = (\d+) um\.")
    # Each printed length is rounded to a whole micrometre.
    if not by_layer or abs(length - sum(by_layer.values())) > len(by_layer):
        raise ValueError("Wire lengths disagree")
    return dict(violations_by_iteration=counts, final_violations=table,
                wire_um=length, by_layer_um=by_layer,
                vias=last_value(r"Total number of vias = (\d+)\."),
                antenna_nets=last_value(r"ANT-0002\] Found (\d+) net violations\."),
                antenna_pins=last_value(r"ANT-0001\] Found (\d+) pin violations\."))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", choices=["store", "fifth"])
    parser.add_argument("runs", nargs=3, type=Path, help="Three runs/wokwi directories")
    parser.add_argument("log", type=Path, help="Complete flow output from the 40% run")
    parser.add_argument("status", type=int, help="Exit status of the 40% build")
    args = parser.parse_args()
    record = shared(args.runs)
    record.update(src=TRIALS[args.trial]["source"], exit_code_40=args.status,
                  before_antenna_repair=first_route(args.log.read_text()))
    print(json.dumps(record, indent=2))
