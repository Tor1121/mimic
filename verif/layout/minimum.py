"""Select register D pins needing a delay cell from extracted hold reports."""

from collections import defaultdict
import json
import re

if __package__:
    from .electrical import cells, report
else:
    from electrical import cells, report

DELAY = "sg13cmos5l_dlygate4sd3_1"
# Routing again moves short paths by some tens of picoseconds, and a layout needs
# 0.15 ns to be considered. Delay every register input with less slack than this
# once one repair is needed. With 0.12 four layouts ended at 0.02 to 0.11 ns,
# and wires that move cost some more.
MARGIN = .200
# A delay cell takes up to 0.9 ns at the slow corner, and a layout needs 0.5 ns
# of setup slack there. An input with less than this gets a cell only if it fails.
SPARE = 1.500


def delayable(port, kind):
    """Inputs that may wait: the data of a flip-flop, a latch or the memory, and
    the enable of a clock gate, which must also hold until the clock has moved."""
    if kind == "sg13cmos5l_lgcp_1":
        return port == "GATE"
    if re.fullmatch(r"sg13cmos5l_(dfrbpq_[12]|dlhr?q_1)", kind):
        return port == "D"
    return kind.startswith("RM_IHPSG13_") and bool(re.fullmatch(r"A_(ADDR|DIN|BM)\[\d+\]", port))


def short_paths(checks):
    """Yield slacks and D pins, including paths with less than MARGIN to spare."""
    for path in checks.split("Startpoint: ")[1:]:
        result = re.search(r"^\s*([-+.\d]+)\s+slack \((MET|VIOLATED)\)", path, re.M)
        if not result or float(result[1]) >= MARGIN:
            continue
        body = path.partition("data arrival time")[0]
        endpoint = re.search(r"^Endpoint: (\S+)", body, re.M)
        last = re.findall(r" (\S+)/(\S+) \((\w+)\)\s*$", body, re.M)
        if not endpoint or not last or last[-1][0] != endpoint[1] or not delayable(*last[-1][1:]):
            if result[2] == "VIOLATED":
                raise ValueError("Expected a register D pin on the short path, saw "
                                 f"{last[-1] if last else endpoint}")
            continue
        yield "/".join(last[-1][:2]), result[2] == "VIOLATED"


def long_paths(checks):
    """The registers whose longest path has too little time left for a delay cell.
    The report also lists paths that pass by several nanoseconds."""
    ends = set()
    for path in checks.split("Startpoint: ")[1:]:
        endpoint = re.search(r"^Endpoint: (\S+)", path, re.M)
        slack = re.search(r"^\s*([-+.\d]+)\s+slack \((?:MET|VIOLATED)\)", path, re.M)
        if endpoint and (not slack or float(slack[1]) < SPARE):
            ends.add(endpoint[1])
    return ends


def group_receivers(netlist, pins):
    """Share a delay cell among short paths ending on the same net."""
    groups = defaultdict(list)
    todo = set(pins)
    for name, kind, ports in cells(netlist):
        for port, net in ports.items():
            pin = f"{name}/{port}"
            if pin in todo:
                if not delayable(port, kind) or not net:
                    raise ValueError(f"Not a register data input at {pin}")
                groups[net].append(pin)
                todo.remove(pin)
    if todo:
        raise ValueError(f"Missing data pins: {sorted(todo)}")
    return dict(sorted(groups.items()))


def with_room(netlist, groups, failing):
    """Leave out the inputs that pass and that one delay cell could not serve.
    The cell drives up to 8 inputs, and so does the signal it hangs on."""
    loads = defaultdict(int)
    for _, _, ports in cells(netlist):
        for net in ports.values():
            loads[net] += 1
    kept = {}
    for net, pins in groups.items():
        others = loads[net] - 1 - len(pins)  # all but the driver and these
        if (len(pins) > 8 or others + 1 > 8) and not failing.intersection(pins):
            print(f"No room for a delay cell on {net}, which passes")
        else:
            kept[net] = pins
    return kept


def choose_delays(build):
    run = build / "runs/wokwi"
    stage, = run.glob("*-openroad-stapostpnr")
    metrics = json.loads((stage / "state_out.json").read_text())["metrics"]
    if not metrics["timing__hold_vio__count"] and metrics.get("timing__hold__ws", MARGIN) >= MARGIN:
        return {}
    selected, failing = set(), set()
    # Do not slow down an input that is already on a long path, at any corner.
    long = set().union(*(long_paths(report(folder / "max.rpt")) for folder in stage.glob("nom_*")))
    for folder in sorted(stage.glob("nom_*")):
        pairs = list(short_paths(report(folder / "min.rpt")))
        failures = {pin for pin, bad in pairs if bad}
        pairs = [(pin, bad) for pin, bad in pairs if bad or pin.rpartition("/")[0] not in long]
        count = metrics[f"timing__hold_vio__count__corner:{folder.name}"]
        if count != len(failures):
            raise ValueError(f"Expected {count} failing endpoints at {folder.name}")
        selected.update(pin for pin, _ in pairs)
        failing |= failures
    if not selected:
        if metrics["timing__hold_vio__count"]:
            raise ValueError("The reported hold failures do not appear in the timing paths")
        return {}
    netlist, = (run / "final/nl").glob("*.nl.v")
    text = report(netlist)
    return with_room(text, group_receivers(text, selected), failing)
