#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prove a step for a staged ordinary PIO engine. Retain scripts and counterexamples."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPOSE = ("stall div_cnt div_frac exec_instr cod_tx_flip active evaluate "
          "held_valid held_data held_dir held_set").split()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args, log):
    with log.open("w") as out:
        done = subprocess.run(args, cwd=log.parent, stdout=out, stderr=subprocess.STDOUT)
    if done.returncode:
        raise SystemExit(f"{log} failed\n{log.read_text()[-1400:]}")


def step_script(files, machine, direct, legacy):
    source = files[0]
    defines = [f"-DMACHINE=2'd{machine}"]
    if direct:
        defines.append("-DDIRECT")
    if legacy:
        defines.append("-DLEGACY")
    return f"""read_verilog -formal "{source}"
chparam -set SM_ID {machine} -set MRX {int(machine == 0)} -set SUPPORT_COMPAT 1 mimic_sm
proc
expose {' '.join('mimic_sm/w:' + name for name in EXPOSE)}
read_verilog -formal -sv {' '.join(defines)} "{files[1]}" "{files[2]}"
prep -top induction -flatten
async2sync
chformal -lower
opt -full
check -assert
select -assert-any t:$assert
dffunmap
write_smt2 -wires step.smt2
"""


def check(source, dst, machine, direct, legacy):
    dst.mkdir()
    files = (source, HERE / 'contract.sv', HERE / 'induction.sv')
    identity = {path.name: digest(path) for path in files}
    (dst / "step.ys").write_text(step_script(files,machine,direct,legacy))
    command(["yosys", "-Q", "-T", "step.ys"], dst / "elaborate.log")
    command(["yosys-smtbmc", "-s", "bitwuzla", "--presat", "--unroll", "--noprogress",
             "-t", "2", "--dump-vcd", "failure.vcd", "step.smt2"], dst / "step.log")
    log = (dst / "step.log").read_text()
    if "Status: PASSED" not in log or "Checking assertions in step 1" not in log:
        raise SystemExit(f"unknown proof result in {dst}")
    if identity != {path.name: digest(path) for path in files}:
        raise SystemExit("source changed during proof")
    receipt = dict(machine=machine, direct=direct, legacy=legacy, files=identity,
                   solver="bitwuzla", assertions=(dst / "step.smt2").read_text().count("; yosys-smt2-assert "),
                   result="passed")
    (dst / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(f"SM{machine} passed", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--machines", type=int, choices=range(4), nargs="+", default=range(4))
    p.add_argument("--legacy", action="store_true", help="require all extra control bits low")
    args = p.parse_args()
    source = (args.chip / 'src/mimic_sm.v').resolve(strict=True)
    rtl = source.read_text()
    if "SUPPORT_COMPAT" not in rtl or "held_valid" not in rtl:
        p.error("use a staged C2 or D2 machine")
    args.output.mkdir()
    direct = "direct_instr" in rtl
    for machine in args.machines:
        check(source, args.output / f"sm{machine}", machine, direct, args.legacy)


if __name__ == "__main__":
    main()
