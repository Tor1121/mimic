# SPDX-License-Identifier: Apache-2.0
"""Run or audit the three saved CRC verdicts with routed delays."""
import argparse
from contextlib import nullcontext
from importlib.util import module_from_spec, spec_from_file_location
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from validate import COMMANDS, COUNT, RAM, coverage, digest, inspect, require, warning_plan, workload

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "checks"))
from inherited import ORIGIN, files

ORIGINAL = "773f7fb7de14f41ede6586c1e976e08766734a80"
PREPARE = "3653daa74bd4fc442ff7f55b233b8dc0ae11b09c57b435b5e1b26a8cd4712693"
VPI = "0a482f6a27724d5a13befcfdca55fb46acf62e5691fa35c00e58de3c27103dbe"
DERIVED = ("dut.v", "trial.sdf", "connections.vh", "timed.vh", "timed_saved.sv",
           "timed_saved.py", "requests.vh")
RAW = ("vvp.exit", "run.log", "paths.txt")


def inherited(work, chip, count):
    """Specialize only the old monitor width in two private scratch copies."""
    require(ORIGIN == ORIGINAL, "Different workload revision")
    source = files(work).parent
    startup = source / "startup"
    sys.path[:0] = [str(startup), str(source / "delays"), str(chip / "sw"), str(chip / "sw/tests")]
    for suffix, uses, upper in [("py", 5, 1), ("sv", 2, 0)]:
        name = "timed_saved." + suffix
        text = (startup / name).read_text()
        require(text.count("5534") == uses and text.count("5533") == upper, "Different width sites")
        (work / name).write_text(text.replace("5534", str(count)).replace("5533", str(count-1)))
    spec = spec_from_file_location("timed_saved", work / "timed_saved.py")
    archived = module_from_spec(spec)
    spec.loader.exec_module(archived)
    import annotation
    import check
    import last_pins
    import memory
    for module, parent in ((check, startup), (last_pins, startup),
                           (annotation, source / "delays"), (memory, source / "delays")):
        require(Path(module.__file__).parent == parent, f"Different reference module {module.__name__}")
    last_pins.stimulus(work, 48)
    workload(work / "requests.vh")
    return archived


def pdk():
    base = Path(os.environ["PDK_ROOT"]).resolve() / "ihp-sg13cmos5l/libs.ref"
    cells = base / "sg13cmos5l_stdcell/verilog"
    ram = base / "sg13cmos5l_sram/verilog"
    return [cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
            ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram / (RAM + ".v")]


def prepare(chip, variant, netlist, sdf, corner, work):
    count = COUNT[variant]
    prep = chip / "flow/sdf"
    require(digest(prep / "prepare.py") == PREPARE and digest(prep / "audit.c") == VPI,
            "Different SDF preparation or timing readback")
    archived = inherited(work, chip, count)
    nl_hash = archived.unpack(netlist, work / "chip.v")
    sdf_hash = archived.unpack(sdf, work / "corner.sdf")
    subprocess.run([sys.executable, "-B", prep / "prepare.py", "chip.v", "corner.sdf", corner],
                   cwd=work, check=True)
    archived.connections(work)
    sequential = coverage((work / "dut.v").read_text(), (work / "timed.vh").read_text(), count)
    expected = warning_plan(work / "trial.sdf", sequential)
    record = dict(variant=variant, corner=corner, reference=ORIGINAL, nl_sha256=nl_hash,
                  sdf_sha256=sdf_hash, commands_sha256=COMMANDS, clock_gates=len(sequential)-count,
                  derived={name: digest(work / name) for name in DERIVED},
                  models={path.name: digest(path) for path in pdk()})
    return archived, expected, record


def simulate(chip, work, corner):
    delay = "-Tmin" if corner == "fast" else "-Tmax"
    subprocess.run(["iverilog-vpi", chip / "flow/sdf/audit.c"], cwd=work, check=True)
    subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", delay, "-o", "image",
                    "-s", "tb", "-s", "annotate", *pdk(), "dut.v", "timed_saved.sv"],
                   cwd=work, check=True)
    # Wait for both streams to finish before combining diagnostics.
    log, errors = work / "run.log", work / "stderr.log"
    with log.open("xb") as out, errors.open("xb") as err:
        run = subprocess.run(["vvp", "-M.", "-maudit", "image", "-sdf-verbose"],
                             cwd=work, stdout=out, stderr=err)
    with log.open("ab") as out, errors.open("rb") as err:
        out.write(b"\n")
        shutil.copyfileobj(err, out)
    (work / "vvp.exit").write_text(f"{run.returncode}\n")
    run.check_returncode()


def run(chip, variant, netlist, sdf, corner, work, audit=None):
    archived, warnings, result = prepare(chip, variant, netlist, sdf, corner, work)
    print(f"Prepared {variant} {corner}, {COUNT[variant]} state bits, "
          f"{len(warnings)} expected timing warnings", flush=True)
    if audit:
        for name in RAW:
            shutil.copyfile(audit / name, work / name)
        inputs = {**result["derived"], "chip.v": result["nl_sha256"], "corner.sdf": result["sdf_sha256"]}
        for name, original in inputs.items():
            if (audit / name).exists():
                require(digest(audit / name) == original, f"Changed retained {name}")
    else:
        simulate(chip, work, corner)
    for name, expected in result["derived"].items():
        require(digest(work / name) == expected, f"Changed simulation input {name}")
    result.update(inspect(work, COUNT[variant], corner, warnings, archived))
    text = json.dumps(result, sort_keys=True, allow_nan=False)
    if audit:
        saved = json.loads((audit / "result.json").read_bytes())
        require(text == json.dumps(saved, sort_keys=True, allow_nan=False), "Receipt differs from raw evidence")
    (work / "result.json").write_text(text + "\n")
    print(text, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("variant", choices=COUNT)
    p.add_argument("netlist", type=Path)
    p.add_argument("sdf", type=Path)
    p.add_argument("corner", choices=("fast", "slow"))
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--keep", type=Path, help="retain a new simulation directory")
    mode.add_argument("--audit", type=Path, help="recheck an existing run without simulating")
    args = p.parse_args()
    if not __debug__:
        p.error("annotation checks require Python assertions")
    if args.keep:
        args.keep.mkdir()
    with nullcontext(args.keep) if args.keep else TemporaryDirectory() as directory:
        run(args.chip.resolve(), args.variant, args.netlist, args.sdf, args.corner,
            Path(directory).resolve(), args.audit)
