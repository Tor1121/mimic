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


def cells(netlist):
    # OpenROAD emits a flattened netlist with named connections.
    for cell, inst, ports in re.findall(
            r"^\s*((?:sg13cmos5l|RM_IHPSG13)_\w+)\s+(\S+)\s*\((.*?)\);",
            netlist, re.M | re.S):
        pins = {pin: " ".join(signal.split()).lstrip("\\")
                for pin, signal in re.findall(r"\.(\w+)\s*\(([^)]*)\)", ports)}
        if len(pins) != ports.count("("):
            raise ValueError(f"Unknown connection format for {inst}")
        # The timing report names one SRAM pin. OpenROAD writes the
        # address and data buses as concatenations, most significant
        # bit first. The connection check needs the same per-bit view.
        ram = re.fullmatch(r"RM_IHPSG13_1P_1024x(16|32)_c2_bm_bist", cell)
        if ram:
            for port, width in (("A_ADDR", 10), ("A_DIN", int(ram[1]))):
                if port not in pins:
                    continue
                bus = re.fullmatch(r"\{([^{}]+)\}", pins.pop(port))
                names = [v.strip().removeprefix("\\") for v in bus[1].split(",")] if bus else []
                if len(names) != width or any(not re.fullmatch(r"[\w.$\[\]]+", n) for n in names):
                    raise ValueError(f"Expected {width} individual wires for {inst}/{port}")
                for i, wire in enumerate(reversed(names)):
                    pins[f"{port}[{i}]"] = wire
        yield inst, cell, pins


def connections(netlist):
    pins, diodes = {}, Counter()
    for inst, cell, ports in cells(netlist):
        inst = inst.removeprefix("\\")
        for pin, net in ports.items():
            pins[inst + "/" + pin] = net
            if cell == "sg13cmos5l_antennanp":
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
    # Handle the largest branches first, independently of report order.
    priority = {"fanout": 0, "slew": 1, "cap": 2}
    affected = {}
    corners = sorted(stage.glob("nom_*"))
    if len(corners) != 3:
        raise ValueError("Expected the three extracted corners")
    for corner in corners:
        nets = defaultdict(list)
        total = Counter()
        for kind, pin, limit, actual in failures(report(corner / "checks.rpt")):
            nets[kind, pins.get(pin.removeprefix("\\"), pin)].append((actual, limit, pin))
            total[kind] += 1
        print(corner.name, end="")
        for kind in ("slew", "cap", "fanout"):
            key = f"design__max_{kind}_violation__count__corner:{corner.name}"
            if total[kind] != metrics[key]:
                raise ValueError(f"Count for {key} differs from the flow")
            print(f"  {total[kind]} {kind}", end="")
        print()
        for (kind, net), hits in sorted(nets.items()):
            affected[net] = min(priority[kind], affected.get(net, 3))
            actual, limit, _ = max(hits, key=lambda x: x[0] - x[1])
            unit = {"slew": " ns", "cap": " pF", "fanout": ""}[kind]
            where = ", ".join(h[2] for h in hits)
            print(f"  {kind} {net}  {lengths.get(net, '?')}  "
                  f"{actual:g}/{limit:g}{unit}  {diodes[net]} diodes  {where}")
    return sorted(affected, key=lambda name: (affected[name], name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    explain(parser.parse_args().build)
