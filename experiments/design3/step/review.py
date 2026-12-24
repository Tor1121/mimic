# SPDX-License-Identifier: Apache-2.0
"""Reconcile the four full step proofs and all reset controls with a staged chip."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess

from controls import COMMON, DIRECT, control_script, edit
from prove import HERE, digest, step_script


def require(condition, message):
    if not condition:
        raise ValueError(message)


def smt_sites(text):
    """Match named checks to every source location, excluding the legacy-only constraint."""
    source = (HERE/"induction.sv").read_text().splitlines()
    for kind, size in (("assert",21), ("assume",8)):
        target = []
        legacy = False
        for n, line in enumerate(source,1):
            if line.startswith("`ifdef LEGACY"):
                legacy = True
            if line.startswith("`endif"):
                legacy = False
            if not legacy and re.search(r"\b"+kind+r"\s*\(",line):
                target.append(n)
        tag = "; yosys-smt2-"+kind+" "
        marks = re.findall(r"(?m)^"+tag+r"(\d+) .*induction\.sv:(\d+)\.",text)
        require(len(marks)==text.count(tag)==size and sorted(int(i) for i,_ in marks)==list(range(size))
                and sorted(int(pos) for _,pos in marks)==target, "Wrong "+kind+" locations")


def read_steps(roots, direct, sources, rtl):
    jobs = [d for root in roots for d in sorted(root.glob("sm[0-3]"))]
    require(sorted(d.name for d in jobs) == ["sm0","sm1","sm2","sm3"], "Expected each machine once")
    totals = []
    for d in sorted(jobs,key=lambda a:a.name):
        i = int(d.name[2:])
        spec = (d/"step.ys").read_text()
        files = (rtl.resolve(), HERE/"contract.sv", HERE/"induction.sv")
        require(spec == step_script(files,i,direct,False), f"Wrong step commands for machine {i}")
        smt = (d/"step.smt2").read_text()
        count = smt.count("; yosys-smt2-assert ")
        smt_sites(smt)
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
    require(script==control_script(cases,direct), "Changed reset or stimulus commands")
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
                assertions_by_machine=read_steps(folders,direct,sources,rtl),
                faults_detected=controls(mutations,rtl.read_text(),direct))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("mutations",type=Path)
    p.add_argument("proofs",type=Path,nargs="+")
    opts = p.parse_args()
    print(json.dumps(review(opts.chip,opts.proofs,opts.mutations), indent=2))
