"""Explain the electrical checks on an IHP OpenROAD.STAPostPNR build.

    python3 verif/layout/electrical.py path/to/build

The flow counts pins, so one slow net can account for several violations.
Keep all antenna diodes in the fanout. They are real loads in this library.
"""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re


def report(path):
    if path.is_file():
        return path.read_text()
    with gzip.open(str(path) + ".gz", "rt") as f:
        return f.read()


def failures(text):
    sections = {"max slew": "slew", "max capacitance": "cap", "max fanout": "fanout"}
    kind = None
    for line in text.splitlines():
        line = line.strip()
        if line in sections:
            kind = sections[line]
        elif line.startswith("==="):
            kind = None
        elif kind and line.endswith("(VIOLATED)"):
            # OpenSTA may omit the slack column when the fanout exceeds
            # its limit by exactly one. Read the limit and measured value.
            pin, limit, actual, *_ = line.split()
            yield kind, pin, float(limit), float(actual)


def connections(netlist):
    # The flattened IHP netlist has named scalar port connections.
    pins, diodes = {}, Counter()
    for cell, inst, ports in re.findall(r"^\s*sg13cmos5l_(\S+)\s+(\S+)\s*\((.*?)\);",
                                        netlist, re.M | re.S):
        for pin, signal in re.findall(r"\.(\w+)\(([^)]+)\)", ports):
            net = signal.strip().lstrip("\\")
            pins[inst + "/" + pin] = net
            if cell == "antennanp":
                diodes[net] += 1
    return pins, diodes


def explain(build):
    run = build / "runs" / "wokwi"
    stage, = run.glob("*-openroad-stapostpnr")
    nl, = (run / "final/nl").glob("*.nl.v")
    csv_file, = run.glob("*-odb-reportwirelength/wire_lengths.csv")
    with csv_file.open() as f:
        lengths = {row["net"].replace("\\", ""): row["length_um"] for row in csv.DictReader(f)}
    pins, diodes = connections(report(nl))
    metrics = json.loads((stage / "state_out.json").read_text())["metrics"]
    for corner in sorted(stage.glob("nom_*")):
        nets = defaultdict(list)
        total = Counter()
        for kind, pin, limit, actual in failures(report(corner / "checks.rpt")):
            nets[kind, pins.get(pin, pin)].append((actual, limit, pin))
            total[kind] += 1
        print(corner.name, end="")
        for kind in ("slew", "cap", "fanout"):
            key = f"design__max_{kind}_violation__count__corner:{corner.name}"
            if total[kind] != metrics[key]:
                raise ValueError(f"Count for {key} differs from the flow")
            print(f"  {total[kind]} {kind}", end="")
        print()
        for (kind, net), hits in sorted(nets.items()):
            actual, limit, _ = max(hits, key=lambda x: x[0] - x[1])
            unit = {"slew": " ns", "cap": " pF", "fanout": ""}[kind]
            where = ", ".join(h[2] for h in hits)
            print(f"  {kind} {net}  {lengths.get(net, '?')}  "
                  f"{actual:g}/{limit:g}{unit}  {diodes[net]} diodes  {where}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    explain(parser.parse_args().build)
