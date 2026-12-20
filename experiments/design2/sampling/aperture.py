"""Refer the setup and hold limits to the clock at the chip input."""
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
import json
import re
import sys


def unique(regex, text):
    matches = re.findall(regex, text, flags=re.M)
    if len(matches) != 1:
        raise ValueError(f"Expected one match for {regex!r}")
    return matches[0]


def threshold(folder, pin, edge, kind):
    """Read one setup or hold report. Keep both clock edge numbers."""
    tag = f"{pin}-{edge}-{kind}"
    text = (folder / (tag + ".txt")).read_text()
    entry, = json.loads((folder / (tag + ".json")).read_text())["checks"]
    port = ("uio_in" if pin < 8 else "ui_in") + f"[{pin % 8}]"
    if (entry["type"], entry["path_type"], entry["startpoint"]) != ("check", kind, port):
        raise ValueError(f"{tag} starts on a different path")
    if (entry["source_clock_edge"], entry["target_clock_edge"]) != ("rise", edge):
        raise ValueError(f"{tag} observes a different edge")
    if not entry["endpoint"].endswith("/D") or entry["source_path"][-1]["pin"] != entry["endpoint"]:
        raise ValueError("Missing sample input")
    if entry["source_clock"] != "clk" or entry["target_clock"] != "clk":
        raise ValueError("Unexpected clock")
    if entry["crpr"] != 0:
        raise ValueError("Nonzero correction to the clock paths")
    lines = re.findall(r"^\s*[-.0-9]+\s+([-.0-9]+)\s+clock clk'? \(rise edge\)\s*$", text, re.M)
    launch, capture = map(Decimal, lines)
    external = Decimal(unique(r"^\s*([-.0-9]+)\s+[-.0-9]+ [\^v] input external delay\s*$", text))
    slack = Decimal(unique(r"^\s*([-.0-9]+)\s+slack \(MET\)\s*$", text))
    if abs(float(slack) - 1e9 * entry["slack"]) > 0.006:
        raise ValueError("Mismatch between text and JSON slacks")
    if not "clock uncertainty" in text or "library " + ("setup" if kind == "max" else "hold") + " time" not in text:
        raise ValueError("Missing uncertainty or timing check")
    # Positive setup slack permits a later change. Positive hold slack
    # permits an earlier one. Remove the launch to capture edge spacing.
    instant = launch + external - capture + (slack if kind == "max" else -slack)
    # Report an enclosing interval. Allow an extra picosecond at either
    # end for the precision of the exported constraints and reports.
    if kind == "max":
        t = int((1000 * instant).to_integral_value(rounding=ROUND_FLOOR)) - 1
    else:
        t = int((1000 * instant).to_integral_value(rounding=ROUND_CEILING)) + 1
    return entry["endpoint"], t


def budget(*ranges):
    """Bound displacement from a single free choice of phase, in ps."""
    left = min(low for low, high in ranges)
    right = max(high for low, high in ranges)
    if any(high < low for low, high in ranges):
        raise ValueError("Backwards setup and hold limits")
    debit = (right - left + 1) // 2
    if debit >= 7270:
        raise ValueError("Timing interval uses all the available jitter")
    return 7270 - debit


def observe(folder):
    result = []
    falls, rises = set(), set()
    for pin in range(16):
        intervals = []
        for edge in ("rise", "fall"):
            a, low = threshold(folder, pin, edge, "max")
            b, high = threshold(folder, pin, edge, "min")
            if a != b:
                raise ValueError("Setup and hold use different registers")
            (rises if edge == "rise" else falls).add(a)
            intervals.append([low, high])
        result.append(dict(pin=pin, rise=intervals[0], fall=intervals[1],
                           remaining_ps=budget(*intervals)))
    if len(falls) != 1 or len(rises) != 16 or falls & rises:
        raise ValueError("Different sampler topology")
    return result


if __name__ == "__main__":
    print(json.dumps(observe(Path(sys.argv[1])), indent=2))
