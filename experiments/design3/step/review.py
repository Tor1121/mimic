# SPDX-License-Identifier: Apache-2.0
"""Reconcile the four full step proofs and all reset controls with a staged chip."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess

from controls import COMMON, DIRECT, edit, trial
from prove import HERE, digest


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_steps(roots, direct, sources):
    jobs = [d for root in roots for d in sorted(root.glob("sm[0-3]"))]
    require(sorted(d.name for d in jobs) == ["sm0","sm1","sm2","sm3"], "Expected each machine once")
    totals = []
    for d in sorted(jobs,key=lambda a:a.name):
        i = int(d.name[2:])
        spec = (d/"step.ys").read_text()
        require(f"chparam -set SM_ID {i} -set MRX {int(i==0)} -set SUPPORT_COMPAT 1 mimic_sm\n" in spec
                and f"-DMACHINE=2'd{i} " in spec and ("-DDIRECT" in spec) == direct and
                "-DLEGACY" not in spec and "-DREACH" not in spec, f"Wrong step mode {i}")
        smt = (d/"step.smt2").read_text()
        count = smt.count("; yosys-smt2-assert ")
        require(count == 21 and smt.count("; yosys-smt2-assume ") >= 6, "Assertion or assumption count")
        receipt = json.loads((d/"receipt.json").read_bytes())
        require(receipt == dict(machine=i, direct=direct, legacy=False, files=sources, solver="bitwuzla",
                                assertions=count,result="passed"),f"Unmatched receipt {i}")
        checks = [line.split("  ", 2)[-1] for line in (d/"step.log").read_text().splitlines()
                  if line.startswith("##") and "waiting for solver" not in line]
        expected = ["Solver: bitwuzla"] + [f"Checking {kind} in step {step}.."
                    for step in (0,1) for kind in ("assumptions","assertions")] + ["Status: PASSED"]
        require(checks == expected and not (d/"failure.vcd").exists(), f"Incomplete solver check {i}")
        totals.append(count)
    return totals


def controls(folder, rtl, direct):
    cases = COMMON + (DIRECT if direct else ())
    require((folder/"mutant.v").read_text() == edit(rtl,cases), "Different mutant")
    script = (folder/"check.ys").read_text()
    require("-DREACH" in script and ("-DDIRECT" in script) == direct, "Not a reset check")
    stimuli = [cmd for i,c in enumerate(cases,1) for cmd in trial(i,c,direct)]
    require([s for s in script.splitlines() if s.startswith("sat ")] == stimuli,"Changed stimulus")
    log = (folder/"check.log").read_text()
    good = "SAT proof finished - no model found: SUCCESS!"
    bad = "SAT proof finished - model found: FAIL!"
    require([s for s in log.splitlines() if "SAT proof finished" in s] == [good,bad]*len(cases),
            "Expected a passing and failing pair for every edit")
    files = list(folder.glob("fault-*.vcd"))
    require(len(files) == len(cases), "Missing counterexamples")
    for i in range(1,len(cases)+1):
        vcd = (folder/f"fault-{i}.vcd").read_text()
        ref, = re.findall(r"(?m)^\$var wire 4 (v\d+) \\dut\.fault \$end$",vcd)
        states = re.findall(r"(?m)^b([01]{4}) "+ref+"$",vcd)
        require(states and set(states)=={f"{i:04b}"} and "#5\n" in vcd,f"Wrong witness {i}")
    return [case.name for case in cases]


def review(chip, folders, mutations):
    rtl = chip/"src/mimic_sm.v"
    sources = {f.name:digest(f) for f in (rtl,HERE/"contract.sv",HERE/"induction.sv")}
    direct = "direct_instr" in rtl.read_text()
    variant = "d2" if direct else "c2"
    version = json.loads((HERE.parent/"identity.json").read_bytes())["variants"][variant]
    require(subprocess.check_output(["git","write-tree"],cwd=chip,text=True).strip() == version["tree"],
            "Wrong staged revision")
    subprocess.run(["git","diff","--exit-code","--","src"],cwd=chip,check=True,stdout=subprocess.DEVNULL)
    return dict(variant=variant, source=version["src"],files=sources,
                assertions_by_machine=read_steps(folders,direct,sources),
                faults_detected=controls(mutations,rtl.read_text(),direct))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("mutations",type=Path)
    p.add_argument("proofs",type=Path,nargs="+")
    opts = p.parse_args()
    print(json.dumps(review(opts.chip,opts.proofs,opts.mutations), indent=2))
