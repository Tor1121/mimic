# SPDX-License-Identifier: Apache-2.0
"""Trace every register clock leaf from global routing through the final netlist."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys

from clock_rule import need, settings, sha


DIODE = "sg13cmos5l_antennanp"
BUF = "sg13cmos5l_buf_4"
REG = "sg13cmos5l_dfrbpq_1"
LEAF = re.compile(r"clknet_leaf_(\d+)_clk_regs")


def read(path, cells):
    result = {}
    for name, kind, ports in cells(path.read_text()):
        need(name not in result, "Repeated instance " + name)
        result[name] = (kind, ports)
    need(result, "Empty netlist")
    return result


def pins(netlist, nets):
    groups = defaultdict(set)
    for inst, (_, ports) in netlist.items():
        for pin, net in ports.items():
            if net in nets:
                groups[net].add((inst, pin))
    need(set(groups) == set(nets), "Absent clock net")
    return groups


def endpoints(netlist, sources):
    """Undo the extra buffer level and count every sequential clock pin."""
    result = {}
    for name, (kind, wires) in netlist.items():
        for pin in ("CLK", "GCLK", "A_CLK", "A_BIST_CLK"):
            if pin in wires:
                net = wires[pin]
                result[name, pin] = (kind, sources.get(net, net))
    return result


def falling_edge(netlist, name):
    kind, ports = netlist[name]
    need(re.fullmatch(r"sg13cmos5l_inv_\d+", kind) and set(ports) == {"A", "Y"},
         "Unexpected clock inverter")
    net = ports["Y"]
    sinks = [(n, pin) for n, (_, wires) in netlist.items()
             for pin, conn in wires.items() if n != name and conn == net]
    need(len(sinks) == 1 and sinks[0][1] == "CLK", "Wrong inverted clock loads")
    reg = sinks[0][0]
    cell, wires = netlist[reg]
    need(cell == REG and wires["Q"] == "u_core.u_mrx.n0", "Different falling-edge register")
    return net, reg


def track(before, repaired, routed, plan):
    """Include the unsplit leaves, balancing loads and every diode in fanout."""
    leaves = {n for _, w in before.values() for n in w.values() if LEAF.fullmatch(n)}
    old = pins(before, leaves)
    drivers = {}
    for net in sorted(leaves):
        name = 'clkbuf_leaf_' + LEAF.fullmatch(net)[1] + '_clk_regs'
        need(before[name] == repaired[name] == routed[name] and
             before[name][0] == "sg13cmos5l_buf_8" and before[name][1]["X"] == net,
             "Changed leaf driver " + name)
        old[net].remove((name, "X"))
        drivers[net] = name
    branches = {net: (len(loads) + 7) // 8 for net, loads in old.items() if len(loads) > 8}
    need(branches and {n: v for n, v in Counter(plan).items() if v > 1 or n in leaves} == branches,
         "Wrong register clock plan")
    sources = {}
    buffers = {}
    for name, (cell, wires) in repaired.items():
        if name in before or wires.get("A") not in branches:
            continue
        need(cell == BUF and set(wires) == {"A", "X"} and routed.get(name) == (cell, wires),
             "Changed branch buffer " + name)
        key = wires["X"]
        need(key not in leaves and key not in buffers, "Shared branch output " + key)
        buffers[key] = name
        sources[key] = wires["A"]
    need(Counter(sources.values()) == branches, "Missing branch")
    clocks = endpoints(before, {})
    need(clocks == endpoints(repaired, sources) == endpoints(routed, sources), "Sequential clock changed")
    nets = leaves | set(buffers)
    targets = defaultdict(set)
    for name, parent in sources.items():
        targets[parent].add((buffers[name], "A"))
    classes = Counter()
    for net, loads in old.items():
        for name, pin in loads:
            cell = before[name][0]
            if cell == REG and pin == "CLK":
                family = "register"
            elif re.fullmatch(r"clkload\d+", name) and pin == "A" and set(before[name][1]) == {"A"}:
                family = "balance"
            elif cell.startswith("sg13cmos5l_inv_") and pin == "A":
                need(falling_edge(before, name) == falling_edge(repaired, name) == falling_edge(routed, name),
                     "Changed negative-edge path")
                family = "inverter"
            elif cell == DIODE and pin == "A":
                family = "diode"
            else:
                raise ValueError("Unknown receiver " + name + "/" + pin)
            need(repaired[name][0] == routed[name][0] == cell, "Changed receiver " + name)
            output = repaired[name][1][pin]
            need(output == routed[name][1][pin] and
                 (sources.get(output) == net if net in branches else output == net), "Moved load " + name)
            targets[output].add((name, pin))
            classes[("buffered_" if net in branches else "direct_") + family] += 1
    group_sizes = defaultdict(list)
    for out, parent in sources.items():
        group_sizes[parent].append(len(targets[out]))
    for parent, sizes in group_sizes.items():
        need(1 <= min(sizes) <= max(sizes) <= 8 and max(sizes) - min(sizes) <= 1, "Bad grouping " + parent)
    additions = Counter()
    fanouts = {}
    outputs = drivers | buffers
    for net, terms in pins(routed, nets).items():
        terms.remove((outputs[net], "X"))
        need(targets[net] <= terms, "Disconnected clock loads")
        for name, pin in terms - targets[net]:
            need(name not in before and routed[name] == (DIODE, {"A": net}) and pin == "A",
                 "Unexpected extra load " + name)
            additions["child" if net in buffers else "parent"] += 1
        need(0 < len(terms) <= 8, "Clock fanout " + net)
        fanouts[net] = len(terms)
    receivers = {n: sorted(i + "/" + p for i, p in targets[n]) for n in buffers}
    return dict(original_leaves=len(leaves), split_leaves=len(branches), buffers=len(buffers),
                checked_clock_ports=dict(sorted(Counter(kind + "/" + pin
                                                       for (_, pin), (kind, _) in clocks.items()).items())),
                original_receivers=dict(sorted(classes.items())), new_clock_diodes=dict(sorted(additions.items())),
                parent_loads=dict(sorted(Counter(fanouts[n] for n in leaves).items())),
                child_loads=dict(sorted(Counter(fanouts[n] for n in buffers).items())),
                pins_sha256=hashlib.sha256(json.dumps(receivers, sort_keys=True).encode()).hexdigest())


def inspect(work, final):
    chip = work / "chip"
    run = chip / "runs/wokwi"
    step, = run.glob("*-project-repairrouting")
    sys.path.insert(0, str(chip / "verif/layout"))
    from electrical import cells, failures
    files = {key: Path(json.loads((step / ("state_" + mode + ".json")).read_bytes())["nl"])
             for key, mode in (("before", "in"), ("repaired", "out"))}
    before, repaired = (read(path, cells) for path in files.values())
    electrical = {}
    routed = repaired
    if final:
        files["routed"], = (run / "final/nl").glob("*.nl.v")
        sta, = run.glob("*-openroad-stapostpnr")
        timing = json.loads((sta / "state_out.json").read_bytes())
        need(sha(Path(timing["nl"])) == sha(files["routed"]), "Timing netlist differs")
        routed = read(files["routed"], cells)
        corners = json.loads((run / "resolved.json").read_bytes())["STA_CORNERS"]
        need(len(set(corners)) == len(corners) == 3, "Three STA corners required")
        for corner in corners:
            report = sta / corner / "checks.rpt"
            values = Counter(row[0] for row in failures(report.read_text()))
            need(all(values[k] == timing["metrics"][f"design__max_{k}_violation__count__corner:{corner}"] == 0
                     for k in ("cap", "slew", "fanout")), "Electrical violations in " + corner)
            electrical[corner] = sha(report)
    files["plan"] = step / "repairs.json"
    plan = json.loads(files["plan"].read_bytes())["MIMIC_REPAIR_NETS"]
    record = track(before, repaired, routed, plan)
    need(sum(n for k, n in record["original_receivers"].items() if k.endswith("_inverter")) == 1,
         "One falling-edge clock required")
    return dict(scope="final" if final else "before outer routing", settings=settings(work),
                density=json.loads((run / "resolved.json").read_bytes())["PL_TARGET_DENSITY_PCT"],
                **record, sha256={k: sha(p) for k, p in files.items()}, checked_reports=electrical)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--before-outer", action="store_true")
    args = parser.parse_args()
    print(json.dumps(inspect(args.work.resolve(), not args.before_outer), indent=2))
