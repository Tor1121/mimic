"""Observe reset assertion at zero and after the simulator has applied wire delays."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import reset_paths, timed_saved
else:
    import reset_paths
    import timed_saved

HERE = Path(__file__).resolve().parent


def source(sdf, corner):
    line, = (s for s in sdf.splitlines() if s.startswith("    (INTERCONNECT rst_n "))
    _, _, pin, *arcs = line.split()
    if not re.fullmatch(r"\w+\.A", pin) or len(arcs) not in (1, 2):
        raise ValueError("Different reset driver")
    t = arcs[-1].strip("()").split(":")
    if len(t) != 3 or not all(re.fullmatch(r"\d+\.\d{3}", v) for v in t):
        raise ValueError("Invalid reset flight time")
    return pin, int(t[0 if corner == "fast" else 2].replace(".", ""))


def compare(lines, times, flight, start):
    first = flight if start else 0
    want = [t - flight + first for t in times]
    required = [f"INPUT {start} {first}"]
    required.extend(f"SINK {i} {t}" for i, t in enumerate(want))
    required.append(f"ALL {len(times)}")
    observations = [s.strip() for s in lines if s.startswith(("INPUT", "SINK", "ALL ", "FATAL", "ERROR"))]
    if len(observations) != len(required):
        raise ValueError("Incomplete reset trace")
    for got, expected in zip(observations, required):
        if got != expected:
            raise ValueError(f"Expected {expected}, got {got}")
    digest = sha256(("\n".join(observations) + "\n").encode()).hexdigest()
    return dict(start_ps=start, first_ps=first, last_ps=max(want), late=sum(t > 10416 for t in want),
                sinks=len(want), trace_sha256=digest)


def inspect(chip, nl, sdf, corner, work):
    cells = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    std, ram = [cells / ("sg13cmos5l_" + k) / "verilog" for k in ("stdcell", "sram")]
    n = timed_saved.unpack(nl, work / "chip.v")
    s = timed_saved.unpack(sdf, work / "corner.sdf")
    subprocess.run([sys.executable, "-B", chip / "flow/sdf/prepare.py", "chip.v", "corner.sdf", corner],
                   cwd=work, check=True)
    timed_saved.connections(work)
    pin, flight = source((work / "trial.sdf").read_text(), corner)
    (work / "first.vh").write_text(f"wire incoming = user_project.{pin};\n")
    times = reset_paths.arrivals((work / "chip.v").read_text(), (work / "corner.sdf").read_text(), corner)
    if len(times) != 5534:
        raise ValueError("Unexpected chip")
    subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect",
                    "-Tmin" if corner == "fast" else "-Tmax", "-o", "image", "-s", "tb",
                    "-s", "annotate", std / "sg13cmos5l_udp.v", std / "sg13cmos5l_stdcell.v",
                    ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v",
                    "dut.v", HERE / "reset_edge.sv"], cwd=work, check=True)
    result = dict(nl_sha256=n, sdf_sha256=s, corner=corner, pin=pin, wire_ps=flight)
    for key, start in (("initial", 0), ("later", 20000)):
        run = subprocess.run(["vvp", "image", f"+start={start}"], text=True, cwd=work, capture_output=True)
        lines = (run.stdout + "\n" + run.stderr).splitlines()
        (work / (key + ".log")).write_text("\n".join(lines) + "\n")
        run.check_returncode()
        for line in lines:
            if "SDF WARNING" in line and not any(t + " not supported." in line for t in ("COND", "TIMINGCHECK")):
                raise ValueError(line)
        result[key] = compare(lines, [t[2] for t in times], flight, start)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("sdf", type=Path)
    parser.add_argument("corner", choices=["slow", "fast"])
    parser.add_argument("--keep", type=Path)
    args = parser.parse_args()
    inputs = args.chip.resolve(), args.netlist, args.sdf, args.corner
    if args.keep:
        args.keep.mkdir()
        inspect(*inputs, args.keep.resolve())
    else:
        with TemporaryDirectory() as d:
            inspect(*inputs, Path(d))
