"""Allow room for antenna diodes by splitting an overloaded net on the next run."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import sys

if __package__:
    from . import stage, verify
else:
    import stage
    import verify


def choose(driver, loads, positions, diodes, limit):
    """Reserve the observed number of diode sites on each new branch."""
    if diodes == 0 or len(loads) > limit or len(loads) + diodes <= limit:
        raise ValueError("Expected a fanout failure caused by antenna diodes")
    keep = limit - diodes
    move = min((len(loads) + diodes + 1) // 2, keep)
    if move < 1 or len(loads) - move + 1 > keep:
        raise ValueError("One branch cannot fit the load")

    def point(pin):
        kind, _, x, y, _ = positions[pin.rsplit("/", 1)[0]]
        if not kind.startswith("sg13cmos5l_"):
            raise ValueError("Not a standard cell")
        return int(x), int(y)

    x, y = point(driver)

    def distance(pin):
        u, v = point(pin)
        return abs(x - u) + abs(y - v)

    return sorted(loads, key=lambda pin: (-distance(pin), pin))[:move]


def extend(work, earlier, run, selection, original):
    """Run on the unmodified selection for this placement. No signal list is an input."""
    if json.loads((earlier / "selection.json").read_text()) != selection:
        raise ValueError("Different placement or hold settings")
    for filename in ("reserve.json", "reserve.tcl", "librelane_plugin_reserve.py", "reserve-pins.txt"):
        if stage.sha(work / filename) != stage.sha(earlier / filename):
            raise ValueError(f"Different repair input {filename}")
    sys.path.insert(0, str(work / "verif/layout"))
    from electrical import cells, failures

    sta, = run.glob("*-openroad-stapostpnr")
    state = json.loads(stage.read(sta / "state_out.json"))
    nl = run / "final/nl" / Path(state["nl"]).name
    after = stage.read(nl)
    key = str(state["nl"]).split("/runs/wokwi/")[-1]
    if (run.parent / "raw-checksums").exists():
        raw = {f: h for h, f in (line.split("  ", 1) for line in
               (run.parent / "raw-checksums").read_text().splitlines())}
        expected = raw["runs/wokwi/" + key]
    else:
        expected = stage.sha(run / key)
    if hashlib.sha256(after).hexdigest() != expected:
        raise ValueError("Different netlist at timing")
    violations = set()
    reports = {}
    for corner in sorted(sta.glob("nom_*")):
        report = stage.read(corner / "checks.rpt")
        reports[corner.name] = hashlib.sha256(report).hexdigest()
        entries = list(failures(report.decode()))
        count = state["metrics"]["design__max_fanout_violation__count__corner:" + corner.name]
        if any(kind != "fanout" for kind, *_ in entries) or len(entries) != count:
            raise ValueError("Unexpected electrical report")
        violations.update(entries)
    if set(reports) != {"nom_fast_1p32V_m40C", "nom_slow_1p08V_125C", "nom_typ_1p20V_25C"}:
        raise ValueError("Missing corner")
    if not violations:
        raise ValueError("No fanout violation to repair")

    def read_view(key):
        file, = (work / "inputs" / key).iterdir()
        if stage.sha(file) != selection["inputs_sha256"][key]:
            raise ValueError("Expected the original routed input")
        return file.read_text()

    def pins(rows):
        return {pin: signal for inst, kind, ports in rows if kind != verify.DIODE
                for pin, signal in verify.ports(inst.lstrip(chr(92)), ports)}

    positions = verify.components(read_view("def"))
    first = pins(cells(read_view("nl")))
    current = pins(cells(after.decode()))
    result = dict(original)
    groups = []
    for _, driver, limit, actual in sorted(violations):
        signal = current[driver]
        loads = {pin for pin, net in current.items() if net == signal} - {driver}
        if first.get(driver) != signal or loads != {p for p, n in first.items() if n == signal} - {driver}:
            raise ValueError("The changes to this signal are not confined to diodes")
        if any(p in result for p in loads):
            raise ValueError("Overlapping branches")
        diodes = sum(kind == verify.DIODE and ports["A"] == signal for _, kind, ports in cells(after.decode()))
        if actual != len(loads) + diodes or int(limit) != limit:
            raise ValueError("The extra loads are not all diodes")
        group = choose(driver, loads, positions, diodes, int(limit))
        for pin in group:
            result[pin] = "small"
        groups.append(dict(loads=len(loads), diodes=diodes, limit=int(limit), moved=len(group)))
    record = dict(selection)
    record["retry"] = dict(previous_nl_sha256=expected, previous_selection_sha256=selection["selection_sha256"],
                           checks_sha256=reports, groups=groups)
    record["selected"] = len(result)
    record["ports"] = dict(Counter(p.split("/")[-1].split("[")[0] for p in result))
    record["delay_types"] = dict(Counter(result.values()))
    return result, record


def reroute(work, earlier, run):
    if work.resolve() == earlier.resolve() or any((work / "runs").glob("*/*-project-holdreserve")):
        raise ValueError("Use a fresh copy of the same hold trial")
    output = work / "reserve-pins.txt"
    selection = json.loads((work / "selection.json").read_text())
    if stage.sha(output) != selection["selection_sha256"]:
        raise ValueError("Selection changed")
    pins = dict(line.split() for line in output.read_text().splitlines())
    result, record = extend(work, earlier, run, selection, pins)
    output.write_text("".join(f"{pin} {result[pin]}\n" for pin in sorted(result)))
    record["selection_sha256"] = stage.sha(output)
    stage.dump(work / "selection.json", record)
    return record


if __name__ == "__main__":
    fresh, previous, layout = map(Path, sys.argv[1:])
    print(json.dumps(reroute(fresh, previous, layout), indent=2))
