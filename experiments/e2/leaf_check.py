# SPDX-License-Identifier: Apache-2.0
"""Check the staged clock repair with synthetic and real routed netlists."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


LEAF = "clknet_leaf_0_clk_regs"


def fixture(count, sizes=(), move=False):
    text = [f"sg13cmos5l_buf_8 clkbuf_leaf_0_clk_regs (.A(clk), .X({LEAF}));"]
    endpoints = []
    for i, size in enumerate(sizes):
        text.append(f"sg13cmos5l_buf_4 bridge{i} (.A({LEAF}), .X(split{i}));")
        endpoints.extend([f"split{i}"] * size)
    if not sizes:
        endpoints = [LEAF] * count
    require(len(endpoints) == count, "Bad fixture")
    if move:
        endpoints[0] = "unrelated"
    for i, clock in enumerate(endpoints):
        text.append(f"sg13cmos5l_dfrbpq_1 reg{i} (.D(D{i}), .CLK({clock}), .Q(Q{i}));")
    return "\n".join(text)


def reject(fn, reason):
    try:
        fn()
    except ValueError as exc:
        require(reason in str(exc), str(exc))
        return
    raise AssertionError("Accepted " + reason)


def samples(chip, repair):
    code = r"""
source src/mimic_repair.tcl
for {set n 8} {$n <= 65} {incr n} {
    set loads {}
    for {set i 0} {$i < $n} {incr i} {
        lappend loads [list reg$i [expr {($i*19)%5}] [expr {($i*13)%7}] $i]
    }
    if {$n == 8 || $n == 65} {
        if {![catch {clock_groups $loads}]} {error "unexpected fanout"}
        puts "rejected $n"
        continue
    }
    set groups [clock_groups $loads]
    if {$groups ne [clock_groups [lreverse $loads]]} {error "unstable clustering"}
    set ids {}
    set sizes {}
    foreach group $groups {
        foreach load $group { lappend ids [lindex $load 3] }
        lappend sizes [llength $group]
    }
    if {[lsort -integer $ids] ne [lmap p $loads {lindex $p 3}]} {error "pin partition"}
    puts "$n $sizes"
}
"""
    result = subprocess.run(["tclsh"], input=code, text=True, capture_output=True, cwd=chip, check=True)
    require(not result.stderr, result.stderr)
    lines = result.stdout.splitlines()
    require(lines[0] == "rejected 8" and lines[-1] == "rejected 65", "Missing bounds")
    for count, line in enumerate(lines[1:-1], 9):
        n, *sizes = map(int, line.split())
        require(n == count and 1 <= min(sizes) <= max(sizes) <= 8, "Library limit")
        before = fixture(n)
        plan = repair.clock_plan(before, [LEAF])
        require(plan == [LEAF] * ((n + 7) // 8), "Buffer count")
        require(repair.verify_buffers(before, fixture(n, sizes), plan) == (n + 1, len(sizes)),
                "Connection check")
    require(len(lines) == 58, "Missing fanout")
    for n in (8, 65):
        reject(lambda: repair.clock_plan(fixture(n), [LEAF]), "overloaded")
    before = fixture(17)
    plan = repair.clock_plan(before, [LEAF])
    reject(lambda: repair.clock_plan(before, [LEAF, LEAF]), "Multiple requests")
    reject(lambda: repair.verify_buffers(before, fixture(17, [6, 6, 5], True), plan), "Connection changed")
    reject(lambda: repair.verify_buffers(before, fixture(17, [8, 9]), plan), "one new buffer")
    for sizes in ([4, 4, 9], [4, 5, 8]):
        reject(lambda: repair.verify_buffers(before, fixture(17, sizes), plan), "partition")
    print("All 56 legal fanouts passed. Both bounds, duplicate, wrong wire, branch count, load and spread rejected.")


def branches(work, repair, failures):
    chip = work / "chip"
    step = chip / "runs/wokwi/47-project-repairrouting"
    run, = step.glob("tmp*/runs/wokwi")
    first = run / "01-openroad-detailedrouting"
    stage = run / "09-openroad-stapostpnr"
    raw = json.loads((step / "repairs.json").read_bytes())
    original = json.loads((first / "state_out.json").read_bytes())
    fixed = json.loads((step / "state_out.json").read_bytes())
    before, after = (Path(p["nl"]).read_text() for p in (original, fixed))
    old = {inst: (cell, pins) for inst, cell, pins in repair.cells(before)}
    new = {inst: (cell, pins) for inst, cell, pins in repair.cells(after)}
    hits = {}
    for path in stage.glob("nom_*/checks.rpt"):
        found = {}
        for kind, pin, limit, value in failures(path.read_text()):
            if kind == "fanout":
                inst, port = pin.rsplit("/", 1)
                net = old[inst][1][port]
                require(limit == 8 and value > limit and net not in found, pin)
                found[net] = int(value)
        hits[path.parent.name] = found
    require(len(hits) == 3, "Three fanout checks required")
    selected = Counter(raw["MIMIC_REPAIR_NETS"])
    counts = Counter(n for _, pins in old.values() for n in pins.values())
    branches = {k: v for k, v in selected.items() if v > 1}
    require(branches, "No leaf repairs")
    for net, count in branches.items():
        require(any(corner.get(net) == counts[net] - 1 for corner in hits.values()), net)
        require(count == (counts[net] + 6) // 8, "Incorrect branch count")
    new_buf = {name: ports for name, (kind, ports) in new.items() if name not in old and
               kind == "sg13cmos5l_buf_4" and ports["A"] in branches}
    children = {p["X"]: p["A"] for p in new_buf.values()}
    require(Counter(children.values()) == Counter(branches), "Missing clock buffer")
    repair.verify_clock_loads(old, new, raw["MIMIC_REPAIR_NETS"], children)
    sinks = defaultdict(set)
    for name, (_, wires) in old.items():
        for pin, net in wires.items():
            if net in branches and pin != "X":
                changed = new[name][1][pin]
                require(children.get(changed) == net, "Wrong clock at " + name)
                sinks[changed].add(name + "/" + pin)
    logged = {}
    for line in (step / "apply/mimic-splitlongnets.log").read_text().splitlines():
        if line.startswith("Clock branch "):
            _, _, source, output, n, x, y, *pins = line.split()
            require(output not in logged and children[output] == source, "Wrong source")
            require(len(set(pins)) == len(pins) == int(n) and set(pins) == sinks[output], output)
            logged[output] = sorted(pins)
    require(set(logged) == set(children), "Unconfirmed children")
    cfg = json.loads((step.parent / "resolved.json").read_bytes())
    return dict(scope="After sizing and before the outer detailed route", density=cfg["PL_TARGET_DENSITY_PCT"],
                settings={k: cfg[k] for k in ("CTS_APPLY_NDR", "GRT_OVERFLOW_ITERS")},
                fanout_reports={k: len(v) for k, v in sorted(hits.items())}, affected_leaves=len(branches),
                new_clock_buffers=len(children), endpoint_count=sum(map(len, sinks.values())),
                child_loads=dict(sorted(Counter(map(len, sinks.values())).items())),
                signal_buffers=sum(v == 1 for v in selected.values()),
                hold_inputs=len(raw["MIMIC_HOLD_PINS"]), drive_changes=len(raw["MIMIC_REPAIR_SIZES"])//3,
                sha256=dict(before=hashlib.sha256(before.encode()).hexdigest(),
                            after=hashlib.sha256(after.encode()).hexdigest(),
                            pins=hashlib.sha256(json.dumps(logged, sort_keys=True).encode()).hexdigest()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("--routed", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.chip.resolve() / "verif/layout"))
    import repair
    from electrical import failures
    if args.routed:
        print(json.dumps(branches(args.chip.resolve().parent, repair, failures), indent=2))
    else:
        samples(args.chip.resolve(), repair)
