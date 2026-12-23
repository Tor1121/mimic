"""Select data and enable pins needing a delay cell from extracted hold reports."""

from collections import defaultdict
import json
import re

if __package__:
    from .electrical import cells, report
else:
    from electrical import cells, report

DELAY = "sg13cmos5l_dlygate4sd3_1"


GATE = "sg13cmos5l_lgcp_1"


def target(body):
    """Return the pin for a delay. Leave clocks and macro pins untouched."""
    end = re.search(r"^Endpoint: (\S+)\s+\(([^)]*)\)", body, re.M)
    rows = body.splitlines()[:-1]  # the last line is the arrival time
    pin = re.search(r"(\S+)/(\S+) \((\w+)\)$", rows[-1]) if rows else None
    if not end or not pin or pin[1] != end[1]:
        return
    if end[2].startswith("rising clock gating-check end-point "):
        if pin[2] == "GATE" and pin[3] == GATE:
            return pin[1] + "/GATE"
        return
    if not end[2].startswith("rising edge-triggered flip-flop "):
        return
    if pin[2] == "D" and pin[3] == "sg13cmos5l_dfrbpq_1" and re.fullmatch(r"_\d+_", pin[1]):
        return pin[1] + "/D"

    # The last delay cell must feed just this one memory input. Split
    # its input instead, so the wire to the SRAM stays exactly as drawn.
    ram = re.fullmatch(r"RM_IHPSG13_1P_1024x(16|32)_c2_bm_bist", pin[3])
    port = re.fullmatch(r"A_(ADDR|DIN)\[(\d+)\]", pin[2])
    if not ram:
        return
    if port:
        if int(port[2]) >= (10 if port[1] == "ADDR" else int(ram[1])):
            return
    elif pin[2] not in ("A_REN", "A_WEN", "A_MEN"):
        return
    if len(rows) < 4 or not rows[-2].endswith(" (net)"):
        return
    driver = re.fullmatch(rf"\s*1\s+.*\s(hold\d+)/X \({DELAY}\)", rows[-3])
    if driver and rows[-4].endswith(f" {driver[1]}/A ({DELAY})"):
        return driver[1] + "/A"


def short_paths(checks, limit=.020):
    """Yield pins and failure flags, including paths below the requested slack."""
    for path in checks.split("Startpoint: ")[1:]:
        result = re.search(r"^\s*([-+.\d]+)\s+slack \((MET|VIOLATED)\)", path, re.M)
        if not result or float(result[1]) >= limit:
            continue
        body = path.partition("data arrival time")[0]
        selected = target(body)
        if not selected:
            if result[2] == "VIOLATED":
                raise ValueError("Expected a register D pin, enable or delayed SRAM input")
            continue
        yield selected, result[2] == "VIOLATED"


def group_receivers(netlist, pins):
    """Share a delay cell among short paths ending on the same net."""
    groups = defaultdict(list)
    todo = set(pins)
    for name, kind, ports in cells(netlist):
        inst = name.removeprefix("\\")
        for port, required in (("D", "sg13cmos5l_dfrbpq_1"), ("GATE", GATE), ("A", DELAY)):
            pin = inst + "/" + port
            if pin in todo:
                if kind != required or not ports.get(port):
                    raise ValueError(f"Not a supported delay input at {pin}")
                groups[ports[port]].append(pin)
                todo.remove(pin)
    if todo:
        raise ValueError(f"Missing data pins: {sorted(todo)}")
    return dict(sorted(groups.items()))


def choose_delays(build, *, reserve=False):
    """Leave another 35 ps for rerouting on top of the 150 ps hold target."""
    limit = .185 if reserve else .020
    run = build / "runs/wokwi"
    stage, = run.glob("*-openroad-stapostpnr")
    metrics = json.loads((stage / "state_out.json").read_text())["metrics"]
    if not reserve and not metrics["timing__hold_vio__count"]:
        return {}
    selected = set()
    for folder in sorted(stage.glob("nom_*")):
        pairs = list(short_paths(report(folder / "min.rpt"), limit))
        failures = {pin for pin, bad in pairs if bad}
        count = metrics[f"timing__hold_vio__count__corner:{folder.name}"]
        if count != len(failures):
            raise ValueError(f"Expected {count} failing endpoints at {folder.name}")
        selected.update(pin for pin, _ in pairs)
    if not selected:
        if metrics["timing__hold_vio__count"]:
            raise ValueError("The reported hold failures do not appear in the timing paths")
        return {}
    netlist, = (run / "final/nl").glob("*.nl.v")
    return group_receivers(report(netlist), selected)
