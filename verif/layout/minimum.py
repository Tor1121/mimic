"""Select register D pins needing a delay cell from extracted hold reports."""

from collections import defaultdict
import json
import re

if __package__:
    from .electrical import cells, report
else:
    from electrical import cells, report

DELAY = "sg13cmos5l_dlygate4sd3_1"


def short_paths(checks):
    """Yield slacks and D pins, including paths with less than 20 ps to spare."""
    for path in checks.split("Startpoint: ")[1:]:
        result = re.search(r"^\s*([-+.\d]+)\s+slack \((MET|VIOLATED)\)", path, re.M)
        if not result or float(result[1]) >= .020:
            continue
        body = path.partition("data arrival time")[0]
        endpoint = re.search(r"^Endpoint: (_\d+_) \(rising edge-triggered flip-flop ", body, re.M)
        if not endpoint or not re.search(rf" {endpoint[1]}/D \(sg13cmos5l_dfrbpq_1\)\s*$", body, re.M):
            if result[2] == "VIOLATED":
                raise ValueError("Expected a register D pin on the short path")
            continue
        yield endpoint[1] + "/D", result[2] == "VIOLATED"


def group_receivers(netlist, pins):
    """Share a delay cell among short paths ending on the same net."""
    groups = defaultdict(list)
    todo = set(pins)
    for name, kind, ports in cells(netlist):
        pin = name + "/D"
        if pin in todo:
            if kind != "sg13cmos5l_dfrbpq_1" or not ports.get("D"):
                raise ValueError(f"Not a register data input at {pin}")
            groups[ports["D"]].append(pin)
            todo.remove(pin)
    if todo:
        raise ValueError(f"Missing data pins: {sorted(todo)}")
    return dict(sorted(groups.items()))


def choose_delays(build):
    run = build / "runs/wokwi"
    stage, = run.glob("*-openroad-stapostpnr")
    metrics = json.loads((stage / "state_out.json").read_text())["metrics"]
    if not metrics["timing__hold_vio__count"]:
        return {}
    selected = set()
    for folder in sorted(stage.glob("nom_*")):
        pairs = list(short_paths(report(folder / "min.rpt")))
        failures = {pin for pin, bad in pairs if bad}
        count = metrics[f"timing__hold_vio__count__corner:{folder.name}"]
        if count != len(failures):
            raise ValueError(f"Expected {count} failing endpoints at {folder.name}")
        selected.update(pin for pin, _ in pairs)
    if not selected:
        raise ValueError("The reported hold failures do not appear in the timing paths")
    netlist, = (run / "final/nl").glob("*.nl.v")
    return group_receivers(report(netlist), selected)
