# SPDX-License-Identifier: Apache-2.0
"""Bind a second data repair to one completed, measured parent route."""
from collections import Counter
from contextlib import redirect_stdout
import json
from pathlib import Path
import re
import sys

import detailed
from physical import HERE, digest, load, require
import hold_paths
from size_data import drivers, SLOW


def reserve(early, late):
    """Try 30 ps above the preferred limit on D pins with room for a delay."""
    pins = []
    for pin, (ns, cell) in early.items():
        if ns >= .330 or not re.fullmatch(r"_[0-9]+_/D", pin):
            continue
        require(cell == "sg13cmos5l_dfrbpq_1", "Unexpected data input")
        # No setup slack is inferred for an unprinted endpoint. Recheck all
        # slacks on the next extraction, including paths outside these lists.
        if pin in late and late[pin][0] < 1.45:
            continue
        pins.append(pin)
    return sorted(pins)


def paths(sta):
    timed = load(sta / "state_out.json")["metrics"]
    tables, hashes = {}, {}
    for mode, key in hold_paths.SPECS:
        by_corner = []
        for c in hold_paths.CORNERS:
            path = sta / c / (mode + ".rpt")
            key_ns = "timing__" + key.removesuffix("_ns") + "__ws__corner:" + c
            rows, _ = hold_paths.scan(path.read_bytes(), c, mode, timed[key_ns])
            hashes[path.relative_to(sta).as_posix()] = digest(path)
            by_corner.append(rows)
        tables[mode] = hold_paths.combine(by_corner)
    return reserve(tables["min"], tables["max"]), hashes


def data_cells(sizing, cells, count):
    """Allow only a single doubling of an existing combinational master."""
    require(len(sizing["stronger"]) <= min(144, sizing["attempts"]) and sizing["attempts"] <= 576,
            "Search bounds")
    isolated = set()
    for net, row in sizing["sources"].items():
        name, pin = row["pin"].split("/")
        kind, wires = cells[name]
        require(kind == row["master"] and wires[pin] == net and count[net] == row["fanout"] + 1,
                "Different data branch " + net)
        isolated.add(name)
    for name, (old, new) in sizing["stronger"].items():
        require(name not in isolated and
                re.fullmatch(r"_[0-9]+_|(?:place|wire|max_cap|max_slew)[0-9]+", name),
                "Not a data instance " + name)
        pair = re.fullmatch(r"(sg13cmos5l_(?:buf|inv|mux[24]|[ao][0-9]+[oa]i?|n?(?:and|or)[2-4]b?|xn?or2))_([1248])", old)
        require(pair and cells[name][0] == old and new == pair[1] + "_" + str(2 * int(pair[2])),
                "Invalid drive change at " + name)


def prepare(work, sizing):
    """All three electrical reports plus the original hold selection stay mandatory."""
    chip = work / "chip"
    run = chip / "runs/wokwi"
    sta, = run.glob("*-openroad-stapostpnr")
    drt, = run.glob("*-openroad-detailedrouting")
    code = int((work / "evidence/exit.code").read_text())
    measured = detailed.record(work)
    require(measured["settings"] == {"CTS_APPLY_NDR": "none", "GRT_OVERFLOW_ITERS": 50},
            "Keep the clock-rule trial separate")
    require(measured["routing"]["route__drc_errors"] == 0, "Unfinished detailed routing")
    state = load(sta / "state_out.json")
    final = load(run / "final/metrics.json")
    for c in hold_paths.CORNERS:
        for which in ("setup", "hold"):
            key = f"timing__{which}__ws__corner:" + c
            require(final[key] == state["metrics"][key], "Different final timing")
    require(sizing["reference_ns"] == final["timing__setup__ws__corner:" + SLOW], "Wrong reference")
    for key in ("nl", "spef"):
        require(sizing["inputs"][key] == measured["inputs"][key], "Different measured " + key)
    max_path = sta / SLOW / "max.rpt"
    require(sizing["inputs"]["paths"] == digest(max_path) and
            sizing["inputs"]["sta"] == measured["sta_sha256"] and
            sizing["inputs"]["follow"] == digest(chip / "verif/layout/follow.tcl") and
            drivers(max_path.read_text()) == sizing["sources"], "Search input changed")
    sys.path.insert(0, str(chip / "verif/layout"))
    import electrical
    import minimum
    import repair
    timed = Path(state["nl"])
    netlist, = (run / "final/nl").glob("*.nl.v")
    require(digest(netlist) == digest(timed), "Different final netlist")
    raw = netlist.read_text()
    cells = {name: (kind, pins) for name, kind, pins in electrical.cells(raw)}
    count = Counter(n for _, pins in cells.values() for n in pins.values())
    data_cells(sizing, cells, count)
    with redirect_stdout(sys.stderr):
        mandatory = electrical.explain(chip)
    original = minimum.choose_delays(chip, reserve=True)
    extra, reports = paths(sta)
    required = {pin for group in original.values() for pin in group}
    nets = list(dict.fromkeys(mandatory + list(sizing["sources"])))
    delays = minimum.group_receivers(raw, required | set(extra))
    require(not set(delays).intersection(nets), "Same wire needs buffering and delay")
    require(all(not n.startswith(("clk", "delaynet_")) and 2 <= count[n] <= 16 for n in nets),
            "Unexpected data wire")
    require(all(1 <= len(pins) <= 8 and 1 <= count[n] - len(pins) <= 8 for n, pins in delays.items()),
            "Unrepairable delay fanout")
    options = repair.settings(nets + list(delays), sizing["stronger"], delays)
    require(nets or delays or sizing["stronger"], "Nothing to repair")
    routed = load(drt / "state_out.json")
    require(digest(drt / "state_out.json") == measured["routing"]["state_sha256"], "Route changed")
    views = {k: digest(Path(routed[k])) for k in ("nl", "pnl", "odb", "def", "sdc")}
    return dict(parent=measured, parent_exit=code, resolved=digest(run / "resolved.json"), pre_fill=views,
                drive=load(HERE / "drive.json"), sizing=sizing, electrical=mandatory,
                hold_required=sorted(required), hold_reserve=extra, reports=reports, delays=delays, options=options)


if __name__ == "__main__":
    root, data = sys.argv[1:]
    print(json.dumps(prepare(Path(root).resolve(), load(Path(data))), indent=2, allow_nan=False))
