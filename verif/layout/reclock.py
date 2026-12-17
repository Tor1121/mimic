"""Recheck the routed chip at several periods with the original I/O delays.

Run in the layout tool environment on a local build directory. Use only
trusted build products. The SDC and Tcl from the timing run are executable.
The first run must reproduce the two reported slacks at every corner.
The later runs change only the clock period in a temporary copy of the SDC.
For example, run "python3 verif/layout/reclock.py BUILD 48 48.5 49 50"
where sta and the libraries from the original build are available.
The exit code is 1 if any target misses timing, including pulse or gate
checks. The tool does not check route quality or electrical limits.
"""

import argparse
import gzip
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def timing(netlist, spef, corner, constraints):
    # Repeat the corner and library setup from OpenROAD.STAPostPNR.
    log = corner / "sta.log"
    if log.is_file():
        log = log.read_text()
    else:
        with gzip.open(corner / "sta.log.gz", "rt") as stream:
            log = stream.read()
    setup = [
        line[2:] for line in log.splitlines()
        if line.startswith(("+ set_cmd_units ", "+ define_corners ", "+ read_liberty "))
    ]
    if len(setup) != 5:
        raise ValueError("Expected the units, corner and three libraries in " + str(corner))
    commands = "\n".join(setup) + f"""
read_verilog {{{netlist}}}
link_design {{{netlist.name.split('.')[0]}}}
read_sdc {{{constraints}}}
read_spef {{{spef}}}
report_worst_slack -max -digits 7
report_worst_slack -min -digits 7
report_check_types -min_pulse_width -min_period -digits 6 -no_line_splits
report_check_types -clock_gating_setup -clock_gating_hold -digits 6 -no_line_splits
exit
"""
    process = subprocess.run(
        ["sta", "-no_splash", "-exit", "/dev/stdin"], input=commands,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    output = process.stdout
    slacks = re.findall(r"worst slack (max|min) ([-.0-9]+)", output)
    if process.returncode or "Error:" in output or [k for k, v in slacks] != ["max", "min"]:
        raise RuntimeError(output[-3000:])
    setup, hold = (float(v) for k, v in slacks)
    return setup, hold, "(VIOLATED)" in output


def check(build, targets):
    data = build.resolve() / "runs" / "wokwi"
    (stage,) = data.glob("*-openroad-stapostpnr")
    (netlist,) = (data / "final" / "nl").glob("*.nl.v")
    (spef,) = (f for f in (data / "final" / "spef" / "nom").iterdir()
               if f.name.endswith((".spef", ".spef.gz")))
    metrics = json.loads((stage / "state_out.json").read_text())["metrics"]
    corners = sorted(stage.glob("nom_*"))
    if len(corners) != 3:
        raise ValueError("Expected three nominal RC corners")
    print("MHz   corner                      setup (ns)   hold (ns)   timing")
    passed = True
    with tempfile.TemporaryDirectory() as tmp:
        if spef.suffix == ".gz":
            route = Path(tmp) / "route.spef"
            with gzip.open(spef, "rb") as source, route.open("wb") as target:
                shutil.copyfileobj(source, target)
            spef = route
        sdc = Path(tmp) / "trial.sdc"
        for corner in corners:
            original = (corner / "resolved.sdc").read_text()
            clocks = re.findall(r"^create_clock -name clk -period ([0-9.]+) ", original, re.M)
            if len(clocks) != 1 or original.count("create_clock ") != 1:
                raise ValueError("Expected one clock named clk in " + str(corner))
            clock = "create_clock -name clk -period " + clocks[0] + " "
            for target in [None, *targets]:
                mhz = target if target is not None else 1000 / float(clocks[0])
                change = f"create_clock -name clk -period {1000 / mhz:.8f} "
                sdc.write_text(original if target is None else original.replace(clock, change))
                setup, hold, violated = timing(netlist, spef, corner, sdc)
                if target is None:
                    for key, actual in (("setup", setup), ("hold", hold)):
                        expected = metrics[f"timing__{key}__ws__corner:{corner.name}"]
                        if abs(actual - expected) > 0.0002:
                            raise ValueError(f"Could not reproduce {key} at {corner.name}")
                met = min(setup, hold) >= 0 and not violated
                passed &= met
                label = "ref" if target is None else f"{mhz:g}"
                print(f"{label:>4s}  {corner.name:26s}  {setup:+10.5f}  {hold:+10.5f}   "
                      f"{'met' if met else 'failed'}", flush=True)
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="directory containing runs/wokwi")
    parser.add_argument("mhz", nargs="*", type=float, default=[48, 50],
                        help="target frequencies after the reference check (default 48 50)")
    args = parser.parse_args()
    if not all(math.isfinite(t) and t > 0 for t in args.mhz):
        parser.error("give frequencies in MHz as positive, finite numbers")
    raise SystemExit(0 if check(args.build, args.mhz) else 1)
