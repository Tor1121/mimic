# SPDX-License-Identifier: Apache-2.0
"""Predict timing coverage from a flat routed netlist and the corner library."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re


RAM = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
RAM_INPUTS = dict.fromkeys("A_CLK A_REN A_WEN A_MEN A_DLY A_BIST_EN A_BIST_CLK A_BIST_REN "
                           "A_BIST_WEN A_BIST_MEN".split(), 1)
RAM_INPUTS.update(A_ADDR=10, A_BIST_ADDR=10, A_BIST_BM=16, A_BIST_DIN=16, A_BM=16, A_DIN=16)
CORNERS = {"slow": "slow_1p08V_125C", "fast": "fast_1p32V_m40C"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    if path.suffix == ".gz":
        return gzip.open(path, "rb")
    return path.open("rb")


@dataclass
class Cell:
    inputs: dict
    outputs: dict
    paths: set
    conditions: Counter
    checked: bool


def library(text, used):
    """Read the pinned library's cell, pin and timing groups at their own depths."""
    cells = {}
    for name, body in re.findall(r"^  cell \((\w+)\) \{\n(.*?)^  }", text, re.M | re.S):
        if name not in used:
            continue
        require(name not in cells, f"Duplicate library cell {name}")
        cell = cells[name] = Cell({}, {}, set(), Counter(), False)
        for pin, desc in re.findall(r"^    pin \((\w+)\) \{\n(.*?)^    }", body, re.M | re.S):
            direction, = re.findall(r'^      direction : "?(\w+)"?;', desc, re.M)
            if direction == "internal":
                continue
            timing = re.findall(r"^      timing \(\) \{\n(.*?)^      }", desc, re.M | re.S)
            require(len(timing) == desc.count("      timing () {"), f"Malformed timing {name}.{pin}")
            if direction == "input":
                cell.inputs[pin] = 1
                cell.checked |= bool(timing)
                continue
            require(direction == "output", f"Unsupported port {name}.{pin}")
            cell.outputs[pin] = 1
            for arc in timing:
                src, = re.findall(r'^        related_pin : "(\w+)";', arc, re.M)
                if "sdf_cond :" in arc:
                    cell.conditions[src, pin] += 1
                else:
                    cell.paths.add((src, pin))
        require(cell.conditions.keys() <= cell.paths, f"Missing unconditional arc in {name}")
        require(all(src in cell.inputs for src, _ in cell.paths), f"Unknown arc source in {name}")
    require(set(cells) == used, f"Missing library cells {sorted(used - cells.keys())}")
    # The raw SRAM output arcs are expanded below. The simulation uses one envelope.
    cells[RAM] = Cell(RAM_INPUTS, {"A_DOUT": 16}, {("A_CLK", "A_DOUT")}, Counter(), False)
    return cells


def bits(name, width):
    if width == 1:
        return [name]
    return [f"{name}[{n}]" for n in reversed(range(width))]


@dataclass
class Inventory:
    kinds: dict
    aliases: dict
    wires: dict
    paths: set
    conditions: Counter
    checks: set
    ram: str

    def totals(self):
        return dict(wire_delays=len(self.wires), paths_checked=len(self.paths),
                    ignored_conditions=self.conditions.total(), ignored_check_blocks=len(self.checks),
                    extra_paths=1)


def predict(net, lib):
    """Resolve each sink to exactly one source, including the package and SRAM."""
    (top,) = re.findall(r"^module (\w+) \(", net, re.M)
    kinds, aliases, drivers, sinks = {"": top}, {}, {}, {}
    paths, conditions, checks = set(), Counter(), set()
    require("sdfinst" not in net and not re.search(r"^\s*assign\b", net, re.M), "Need a raw flat netlist")
    for direction, msb, name in re.findall(r"^ (input|output) (?:\[(\d+):0\] )?(\w+);", net, re.M):
        for bit in bits(name, int(msb or 0) + 1):
            (drivers if direction == "input" else sinks)[bit] = bit
    require(len(drivers) == 19 and len(sinks) == 24, "Unexpected package ports")
    used = set(re.findall(r"^ (sg13cmos5l_\w+) ", net, re.M))
    cells = library(lib, used)
    instances = re.finditer(r"^ (\w+) (\S+) +\(([^;]*)\);", net, re.M)
    for match in instances:
        kind, label, body = match.groups()
        name = label.removeprefix("\\")
        require(kind in cells and name not in kinds, f"Unexpected {kind} {name}")
        kinds[name] = kind
        if label.startswith("\\"):
            aliases[f"sdfinst{len(aliases)}"] = name
        cell = cells[kind]
        connected = re.findall(r"\.(\w+)\(([^()]*)\)", body)
        pins = cell.inputs | cell.outputs
        # The clock tree adds buffers and inverters as loads. The output
        # pin is absent in Verilog but its library propagation arc remains.
        if re.fullmatch(r"clkload\d+", name) and re.fullmatch(r"sg13cmos5l_(buf|inv)_\d+", kind):
            pins = cell.inputs
        require(len(connected) == len(pins) and {k for k, _ in connected} == pins.keys(),
                f"Unexpected pin list for {name}")
        for pin, payload in connected:
            nets = payload.strip().removeprefix("{").removesuffix("}").split(",")
            require(len(nets) == pins[pin], f"Wrong width at {name}.{pin}")
            for bit, netname in zip(bits(pin, pins[pin]), nets):
                wire = netname.strip()
                port = name + "." + bit
                require(wire, f"Disconnected {port}")
                if pin in cell.inputs:
                    sinks[port] = wire
                else:
                    require(wire not in drivers, f"Multiple drivers of {wire}")
                    drivers[wire] = port
        paths.update((name, a, b) for a, b in cell.paths)
        for (a, b), n in cell.conditions.items():
            conditions[name, a, b] = n
        if cell.checked:
            checks.add(name)
    require(len(kinds) - 1 == len(re.findall(r"^\s*(?:sg13cmos5l_|RM_)", net, re.M)),
            "Unparsed instance")
    (ram,) = [name for name, kind in kinds.items() if kind == RAM]
    require(checks and conditions, "Missing propagation or timing checks")
    missing = set(sinks.values()) - drivers.keys()
    require(not missing, f"Missing drivers {sorted(missing)[:3]}")
    wires = {pin: drivers[netname] for pin, netname in sinks.items()}
    return Inventory(kinds, aliases, wires, paths, conditions, checks, ram)


def raw_sdf(stream, inv, corner, audit=None):
    """Compare every raw SDF wire and arc to the independently derived multiset."""
    voltage, temp = {"slow": ("1.080", "125.000"), "fast": ("1.320", "-40.000")}[corner]
    headers = {"(DESIGN": f'(DESIGN "{inv.kinds[""]}")', "(DIVIDER": "(DIVIDER .)",
               "(VOLTAGE": f"(VOLTAGE {voltage}::{voltage})",
               "(TEMPERATURE": f"(TEMPERATURE {temp}::{temp})", "(TIMESCALE": "(TIMESCALE 1ns)"}
    missing_headers = set(headers)
    wires, paths = inv.wires.copy(), inv.paths.copy()
    checks, conditions = inv.checks | {inv.ram}, inv.conditions.copy()
    paths.remove((inv.ram, "A_CLK", "A_DOUT"))
    paths.update((inv.ram, "A_CLK", bit) for bit in bits("A_DOUT", 16))
    cell = kind = None
    seen, digest = set(), sha256()
    pending = False
    for number, data in enumerate(stream, 1):
        digest.update(data)
        line = data.decode().replace("\\", "").strip()
        if not line.startswith("("):
            continue
        fields = line.split()
        tag = fields[0]
        if pending:
            require(tag == "(IOPATH", f"Missing conditional path at {number}")
        if tag in headers:
            require(tag in missing_headers and line == headers[tag], f"Wrong SDF header at {number}")
            missing_headers.remove(tag)
        elif tag == "(CELLTYPE":
            kind = fields[1].strip('")')
        elif tag in ("(INSTANCE", "(INSTANCE)"):
            cell = "" if tag == "(INSTANCE)" else fields[1].rstrip(")")
            require(cell not in seen and inv.kinds.get(cell) == kind, f"Wrong instance at {number}")
            seen.add(cell)
        elif tag == "(INTERCONNECT":
            src, dst = fields[1:3]
            require(cell == "" and wires.pop(dst, None) == src, f"Unexpected wire at {number} to {dst}")
            if audit is not None:
                audit.wire(number, src, dst, fields[3:])
        elif tag == "(COND":
            pending = True
        elif tag == "(IOPATH":
            key = cell, fields[1], fields[2]
            if pending:
                require(conditions[key] > 0, f"Unexpected conditional arc {key}")
                conditions[key] -= 1
                pending = False
            else:
                require(key in paths, f"Unexpected path {key}")
                paths.remove(key)
        elif tag == "(TIMINGCHECK":
            require(cell in checks, f"Unexpected check at {number}")
            checks.remove(cell)
    require(not missing_headers, f"Missing SDF headers {sorted(missing_headers)}")
    require(not pending and not wires and not paths and not checks and not conditions.total(),
            f"Missing {len(wires)} wires, {len(paths)} paths, {len(checks)} checks, "
            f"{conditions.total()} conditions")
    return digest.hexdigest()


def vpi(stream, inv):
    """Some specify arcs are repeated for different edges. Count unique pin pairs."""
    observed, digest = set(), sha256()
    for data in stream:
        digest.update(data)
        name, src, dst, rise, fall = data.decode().split()
        require(rise.isdigit() and fall.isdigit(), "Malformed VPI delay")
        observed.add((inv.aliases.get(name, name), src, dst))
    expected = inv.paths | {(inv.ram, "A_BIST_CLK", "A_DOUT")}
    require(observed == expected, f"Different VPI paths, {len(expected - observed)} missing, "
            f"{len(observed - expected)} extra")
    return digest.hexdigest()


def compare(record, prediction):
    candidates = record if isinstance(record, list) else [record]
    matches = [r for r in candidates if r["nl_sha256"] == prediction["nl_sha256"]
               and r["timing"]["corner"] == prediction["corner"]]
    require(len(matches) == 1, "Need one receipt for this netlist and corner")
    row = matches[0]
    require(row.get("corner", prediction["corner"]) == prediction["corner"], "Mismatched receipt corner")
    for key in ("sdf_sha256", "paths_sha256", "log_sha256"):
        if key in prediction:
            require(row[key] == prediction[key], "Mismatched " + key)
    for key, value in prediction["timing"].items():
        require(row["timing"][key] == value, "Different " + key)
    require(row["macro"]["warnings"] == prediction["warnings"], "Different warning count")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("netlist", type=Path)
    p.add_argument("corner", choices=CORNERS)
    p.add_argument("--sdf", type=Path, help="raw route delay file, before SRAM adaptation")
    p.add_argument("--paths", type=Path, help="saved simulator paths.txt")
    p.add_argument("--log", type=Path, help="verbose simulator run.log, requires --sdf")
    p.add_argument("--receipt", type=Path, help="timed result.json or reference list")
    args = p.parse_args()
    if args.log and not args.sdf:
        p.error("--log requires --sdf")
    folder = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib"
    lib = (folder / f"sg13cmos5l_stdcell_{CORNERS[args.corner]}.lib").read_bytes()
    with read(args.netlist) as stream:
        netlist = stream.read()
    inv = predict(netlist.decode(), lib.decode())
    out = dict(corner=args.corner, nl_sha256=sha256(netlist).hexdigest(), lib_sha256=sha256(lib).hexdigest(),
               timing=inv.totals(), warnings=len(inv.checks) + inv.conditions.total())
    if args.log:
        from wirelog import WireLog
        with read(args.log) as log, read(args.sdf) as stream:
            audit = WireLog(log, inv.aliases, args.corner)
            out["sdf_sha256"] = raw_sdf(stream, inv, args.corner, audit)
            out["log_sha256"] = audit.finish()
            out["wire_assignments"] = audit.assignments
    elif args.sdf:
        with read(args.sdf) as stream:
            out["sdf_sha256"] = raw_sdf(stream, inv, args.corner)
    if args.paths:
        with read(args.paths) as stream:
            out["paths_sha256"] = vpi(stream, inv)
    if args.receipt:
        raw = args.receipt.read_bytes()
        compare(json.loads(raw), out)
        out["receipt_sha256"] = sha256(raw).hexdigest()
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
