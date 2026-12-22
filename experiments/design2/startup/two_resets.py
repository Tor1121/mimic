"""Check the first reset wire and every sink on two assertions in one timing run."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import reset_edge, reset_paths, timed_saved
else:
    import reset_edge
    import reset_paths
    import timed_saved

HERE = Path(__file__).resolve().parent


def cell_ps(delay):
    """Convert the SDF decimal in ns to a binary double, then to 10 ps ticks."""
    return 10 * int((delay / 1000) * 100 + .5)


def observe(chip, netlist, sdf, corner, work, trace):
    ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    cells, ram = [ref / ("sg13cmos5l_" + k) / "verilog" for k in ("stdcell", "sram")]
    result = dict(corner=corner, nl_sha256=timed_saved.unpack(netlist, work / "chip.v"),
                  sdf_sha256=timed_saved.unpack(sdf, work / "corner.sdf"))
    subprocess.run([sys.executable, "-B", chip / "flow/sdf/prepare.py", "chip.v", "corner.sdf", corner],
                   cwd=work, check=True)
    timed_saved.connections(work)
    pin, flight = reset_edge.source((work / "trial.sdf").read_text(), corner)
    (work / "first.vh").write_text(f"wire incoming = user_project.{pin};\n")
    result.update(pin=pin, wire_ps=flight)
    inputs = (work / "chip.v").read_text(), (work / "corner.sdf").read_text(), corner
    decimal = reset_paths.arrivals(*inputs)
    paths = reset_paths.arrivals(*inputs, round_cell=cell_ps)
    if len(paths) != 5534:
        raise ValueError("Wrong number of reset inputs")
    result["rounded_differently"] = sum(a[2] != b[2] for a, b in zip(paths, decimal, strict=True))
    subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect",
                    "-Tmin" if corner == "fast" else "-Tmax", "-o", "image",
                    "-s", "tb", "-s", "annotate", cells / "sg13cmos5l_udp.v",
                    cells / "sg13cmos5l_stdcell.v", ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    ram / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v", "dut.v", HERE / "two_resets.sv"],
                   cwd=work, check=True)
    run = subprocess.run(["vvp", "image"], cwd=work, text=True, capture_output=True)
    lines = (run.stdout + "\n" + run.stderr).splitlines()
    taps = [line for line in lines if line.startswith(("INPUT", "SINK", "ALL ", "FATAL", "ERROR"))]
    if trace:
        with trace.open("x") as f:
            f.write("\n".join(taps) + "\n")
    if run.returncode:
        raise RuntimeError("Failed to measure both assertions\n" + "\n".join(taps[-3:]))
    for line in lines:
        if "SDF WARNING" in line and not any(k + " not supported." in line for k in ("COND", "TIMINGCHECK")):
            raise ValueError(line)
    n = len(paths) + 2
    for mode, start, group in (("initial", 0, taps[:n]), ("later", 200000, taps[n:])):
        result[mode] = reset_edge.compare(group, [row[2] for row in paths], flight, start)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("netlist", type=Path)
    p.add_argument("sdf", type=Path)
    p.add_argument("corner", choices=["fast", "slow"])
    p.add_argument("--trace", type=Path, help="new file for raw observations")
    args = p.parse_args()
    with TemporaryDirectory() as temp:
        print(json.dumps(observe(args.chip.resolve(), args.netlist, args.sdf, args.corner,
                                 Path(temp), args.trace), sort_keys=True))
