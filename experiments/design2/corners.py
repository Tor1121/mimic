"""Account for every driver omitted from wire delay extraction at all three corners."""
import argparse
import ast
import hashlib
import json
import math
from pathlib import Path
import re

from measure import FAST, SLOW, TYP, read, settings, step

CORNERS = (SLOW, TYP, FAST)
COUNTERS = {
    "setup": "timing__setup_vio__count",
    "hold": "timing__hold_vio__count",
    "slew": "design__max_slew_violation__count",
    "cap": "design__max_cap_violation__count",
    "fanout": "design__max_fanout_violation__count",
    "unexplained": "timing__unannotated_net_filtered__count",
}


def unused(netlist, names):
    """The wrapper leaves ena open. Clock tree loads use only the input."""
    if len(set(names)) != len(names) or "ena" not in names:
        raise ValueError("Missing enable or duplicate driver")
    header, sep, rest = netlist.partition(";")
    if not sep or not re.search(r"\bena\b", header) or not re.search(r"\binput\s+ena\s*;", rest):
        raise ValueError("Missing enable input")
    if len(re.findall(r"\bena\b", netlist)) != 2:
        raise ValueError("Enable has a load")
    loads = re.findall(r"^\s*sg13cmos5l_(buf|inv)_\d+\s+(clkload\d+)\s*\(\s*"
                       r"\.A\(\w+\)\s*\);", rest, re.M)
    outputs = {inst + ("/Y" if kind == "inv" else "/X") for kind, inst in loads}
    if outputs != set(names) - {"ena"} or len(outputs) != len(loads):
        raise ValueError("A missing delay is not explained by an unused clock load output")
    return len(loads)


def timed_digest(run, path):
    """The local archive keeps checksums for large intermediate files."""
    original = Path("runs", run.name)
    prefix = str(original) + "/"
    relative = Path(path.split(prefix)[-1])
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Unexpected netlist location")
    source = run / relative
    if source.is_file() or Path(str(source) + ".gz").is_file():
        return hashlib.sha256(read(source)).hexdigest()
    checksums = (run.parent / "raw-checksums").read_text().splitlines()
    key = str(original / relative)
    digest, = (line.split("  ", 1)[0] for line in checksums if line.endswith("  " + key))
    return digest


def extract(run):
    settings(run)
    sta = step(run, "openroad-stapostpnr")
    raw = read(sta / "state_out.json")
    state = json.loads(raw)
    timed = state["metrics"]
    final = json.loads(read(run / "final/metrics.json"))
    nl, = (run / "final/nl").glob("*.nl.v*")
    netlist = read(Path(str(nl).removesuffix(".gz")))
    record = dict(sta_sha256=hashlib.sha256(raw).hexdigest(), nl_sha256=hashlib.sha256(netlist).hexdigest())
    if timed_digest(run, state["nl"]) != record["nl_sha256"]:
        raise ValueError("The final netlist differs from the timed netlist")
    names = None
    for corner in CORNERS:
        folder = sta / corner

        def metric(key):
            field = key + "__corner:" + corner
            if timed[field] != final[field]:
                raise ValueError(f"Timing and final layout disagree on {field}")
            return timed[field]

        row = {key: metric(counter) for key, counter in COUNTERS.items()}
        for name, mode in (("setup", "max"), ("hold", "min")):
            slack = metric(f"timing__{name}__ws")
            report = read(folder / f"ws.{mode}.rpt").decode().strip().splitlines()
            label, value = report[-1].split(": ")
            if label != corner or float(value) != slack:
                raise ValueError(f"The {name} report disagrees at {corner}")
            row[name + "_ns"] = slack
        log = read(folder / "filter_unannotated.log").decode()
        drivers = ast.literal_eval(log.split("Reported nets:\n")[1].split("Filtered nets:")[0].strip())
        if len(drivers) != metric("timing__unannotated_net__count") or "Found 0 partially unannotated drivers." not in log:
            raise ValueError(f"Incomplete annotation report at {corner}")
        if names is None:
            names = set(drivers)
            record["unused_clock_outputs"] = unused(netlist.decode(), drivers)
        if set(drivers) != names or len(drivers) != len(names):
            raise ValueError(f"Different unannotated drivers at {corner}")
        record[corner] = row
    return record


def verified(row):
    detail = row.get("corners", {})
    if (detail.get("nl_sha256") != row.get("nl_sha256") or
            not re.fullmatch("[0-9a-f]{64}", detail.get("sta_sha256", "")) or
            detail.get("unused_clock_outputs", -1) < 0):
        return False
    for name in CORNERS:
        case = detail.get(name, {})
        if any(case.get(key) != 0 for key in COUNTERS):
            return False
        for key in ("setup_ns", "hold_ns"):
            value = case.get(key, math.nan)
            if not math.isfinite(value) or value < 0:
                return False
    return detail[SLOW]["setup_ns"] == row["setup_ns"] and detail[FAST]["hold_ns"] == row["hold_ns"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    print(json.dumps(extract(parser.parse_args().run), indent=2))
