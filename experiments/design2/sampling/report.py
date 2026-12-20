"""Read a sweep for one timing corner, with one or three high times."""
from pathlib import Path
import json
import re
import sys

from aperture import observe
from bounds import prove
from loadcheck import disconnected, minimum_pulse


def check(final, folder, percent, full):
    sdc, = (final / "sdc").glob("*.sdc")
    netlist, = (final / "nl").glob("*.nl.v")
    constraints = (folder / "trial.sdc").read_text()
    mask = r" -waveform \{0 ([.0-9]+)\}"
    value, = re.findall(mask, constraints)
    if re.sub(mask, "", constraints) != sdc.read_text():
        raise ValueError("Only the clock waveform may change")
    if abs(float(value) - 20.8333 * percent / 100) > 0.000001:
        raise ValueError("High time does not match the directory")
    lines = (folder / "sta.log").read_text()
    if re.search(r"^(Error|Warning)", lines, re.M):
        raise ValueError("Review STA messages before using these numbers")
    metrics = {}
    for field, name in (("max", "setup_ns"), ("min", "hold_ns")):
        slack, = re.findall(rf"worst slack {field} ([-.0-9]+)", lines)
        metrics[name] = float(slack)
    violations = (folder / "violations.txt").read_text()
    metrics["unused_clock_outputs"] = disconnected(violations, netlist.read_text(), constraints)
    metrics["minimum_capacitance"] = metrics["unused_clock_outputs"] + 1
    passage = (folder / "min_pulse_width.txt").read_text()
    metrics["pulse"], metrics["pulse_ns"] = minimum_pulse(passage)
    if full:
        metrics["timing"] = []
        for pin in observe(folder):
            for kind in ("min", "max"):
                path = (folder / f"{pin['pin']}-fall-{kind}.txt").read_text()
                t, = re.findall(r"^\s*[\d.]+\s+([\d.]+)\s+clock clk' \(rise edge\)\s*$", path, re.M)
                if abs(float(t) - float(value)) > 0.00002:
                    raise ValueError("Timing report uses a different falling edge")
            limit, count = prove([(pin["rise"], pin["fall"], percent)])
            metrics["timing"].append([pin["pin"], *pin["rise"], *pin["fall"], limit, count])
    return dict(high_pct=percent, **metrics)


def report(final, root, full):
    values = (45, 50, 55) if full else (50,)
    cases = [check(final, root / str(p), p, full) for p in values]
    data = {"cases": cases}
    if full:
        data["envelope"] = []
        for i in range(16):
            measured = [(c["timing"][i][1:3], c["timing"][i][3:5], c["high_pct"]) for c in cases]
            data["envelope"].append([i, *prove(measured)])
    return data


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled")
    mode = sys.argv[3]
    if mode not in ("combined", "control"):
        raise SystemExit("Choose combined or control")
    data = report(Path(sys.argv[1]), Path(sys.argv[2]), mode == "combined")
    print(json.dumps(data, indent=2))
