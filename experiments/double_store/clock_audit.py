# SPDX-License-Identifier: Apache-2.0
"""Diagnose clock candidates from saved dev4 mid-route reports, without a layout.

Run in the original pilot build with PYTHONPATH=. and pass a fresh directory
for the lists. The files contain candidate names for an independent ODB
cross-check. They are never read by the layout flow.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from verif.layout.electrical import connections, failures
from verif.layout.minimum import group_receivers, short_paths
from verif.layout.repair import settings


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def audit(stage, out):
    state = read(stage / "state_in.json")
    metrics = read(stage / "state_out.json")["metrics"]
    netlist = Path(state["nl"]).read_text()
    pins, _ = connections(netlist)
    placement = Path(state["def"]).read_text()
    nets = placement.split("\nNETS ")[1].split("END NETS")[0]
    uses = {net.replace("\\", ""): kind for net, kind in re.findall(
        r"\n\s*- (\S+) [^;]*?\+ USE (\w+)", nets)}
    if len(uses) != int(nets.split()[0]):
        raise ValueError("Incomplete or ambiguous DEF net types")

    # These are single-corner observations. Use the pin mapping and ordering
    # of electrical.explain without inventing missing extraction reports.
    checks = stage / "checks.rpt"
    text = checks.read_text()
    corner, = set(re.findall(r"(nom_\w+) Corner", text))
    priority = {"fanout": 0, "slew": 1, "cap": 2}
    candidates, counts = {}, Counter()
    fanout = {}
    for kind, pin, limit, actual in failures(text):
        net = pins.get(pin.removeprefix("\\"), pin)
        counts[kind] += 1
        candidates[net] = min(priority[kind], candidates.get(net, 3))
        if kind == "fanout":
            fanout[net] = (pin, limit, actual)
    for kind in priority:
        if counts[kind] != metrics[f"design__max_{kind}_violation__count__corner:{corner}"]:
            raise ValueError((stage, kind))
    selected = sorted(candidates, key=lambda net: (candidates[net], net))
    print(stage.name, corner, "DEF clocks", Counter(uses.values())["CLOCK"])
    print("checks", digest(checks), "netlist", digest(Path(state["nl"])))
    print("DEF", digest(Path(state["def"])), "ODB", digest(Path(state["odb"])))
    print("violating pins", dict(counts), "electrical nets", dict(Counter(uses[n] for n in selected)))
    delays = {}
    if stage.name.startswith("46-"):
        # The planner reserves 185 ps for selected data and enable inputs.
        paths = list(short_paths((stage / "min.rpt").read_text(), .185))
        if len({p for p, bad in paths if bad}) != metrics[f"timing__hold_vio__count__corner:{corner}"]:
            raise ValueError("Hold violation count mismatch")
        delays = group_receivers(netlist, {p for p, _ in paths})
        if set(delays) & candidates.keys():
            raise ValueError("Overlapping delay and electrical candidates")
        print("hold nets", dict(Counter(uses[n] for n in delays)))
    names = settings(selected + list(delays), delays=delays)["MIMIC_REPAIR_NETS"]
    clocks = [n for n in names if uses[n] == "CLOCK"]
    if clocks:
        print("first clock", clocks[0], "pin, limit, actual", fanout.get(clocks[0]))
        print("clock fanout distribution", dict(sorted(Counter(fanout[n][2] for n in clocks if n in fanout).items())))
    path = out / (stage.name[:2] + ".txt")
    path.write_text("".join(n + "\n" for n in clocks))
    print("ordered clock list", digest(path))
    return clocks


if __name__ == "__main__":
    run = Path("runs/wokwi")
    config = read(run / "resolved.json")
    print(config["meta"]["librelane_version"], config["CTS_APPLY_NDR"], config["GRT_OVERFLOW_ITERS"])
    out = Path(sys.argv[1])
    out.mkdir()
    lists = []
    for number in ("38", "40", "46"):
        stage, = run.glob(number + "-openroad-stamidpnr-*")
        lists.append(audit(stage, out))
    print("identical clock lists", lists[0] == lists[1] == lists[2])
