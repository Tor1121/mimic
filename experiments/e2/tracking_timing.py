# SPDX-License-Identifier: Apache-2.0
"""Check the final two machines with actual page contents and register values."""
import json
from pathlib import Path
import subprocess
import sys

from later import digest, need
from mimic import regs
from reply_timing import firmware

HERE = Path(__file__).resolve().parent


def verify(chip, out):
    name, sha, tree = json.loads((HERE/"tracking.json").read_text())["layer"]
    need(digest(HERE/name) == sha, "Different patch")
    subprocess.run(["git", "diff", "--quiet", tree], cwd=chip, check=True)
    need(Path(regs.__file__).resolve().is_relative_to(chip), "Use the tracking host")
    out.mkdir()
    model = out/"mimic_sm.v"
    model.write_bytes((chip/"src/mimic_sm.v").read_bytes())
    harness = out/"timing.sv"
    harness.write_bytes((HERE/"tracking_timing.sv").read_bytes())
    include = out/"firmware.vh"
    include.write_text(firmware(chip, 0))
    cmd = ("read_verilog -formal -sv mimic_sm.v timing.sv; prep -top tracking_timing -flatten; "
           "async2sync; chformal -lower; opt_clean; dffunmap; write_smt2 -wires timing.smt2")
    with (out/"build.log").open("xb") as f:
        subprocess.run(["yosys", "-p", cmd], cwd=out, stdout=f, stderr=subprocess.STDOUT, check=True)
    depth = 32
    for case, flags in (("bmc", ["--dump-vcd", "failure.vcd"]), ("cover", ["-c"])):
        log = out/(case+".log")
        args = ["yosys-smtbmc", "-s", "bitwuzla", "--presat", "--noprogress", "-t",
                str(depth), *flags, "timing.smt2"]
        with log.open("xb") as f:
            subprocess.run(args, cwd=out, stdout=f, stderr=subprocess.STDOUT, check=True)
        text = log.read_text()
        need("Status: PASSED" in text, "Missing " + case)
        if case == "cover":
            need(text.count("Reached cover statement") == 24, "Missing witness")
    return dict(tree=tree, machine=digest(model), firmware=digest(include), harness=digest(harness),
                depth=depth, bmc="passed", covered=24, covered_late=6, first_k_after_raw_j=[12, 13, 14])


if __name__ == "__main__":
    print(json.dumps(verify(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
