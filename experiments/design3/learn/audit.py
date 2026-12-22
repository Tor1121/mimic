# SPDX-License-Identifier: Apache-2.0
"""Reconcile each proof, cover condition and negative test with its source files."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from collections import Counter

import commands
import prove
from read import HERE, check


def vcd(path):
    """Read the first input assignments from a Yosys SAT witness."""
    data = path.read_text()
    before, end, _ = data.partition("\n#2\n")
    check(bool(end) and before.count("$enddefinitions $end")==1, "no initial frame")
    numbers, widths, values = {}, {}, {}
    for line in before.splitlines():
        if line.startswith("$var "):
            _,_,width,number,name,_ = line.split()
            check(number not in numbers and int(width)>0, "duplicate or empty signal")
            numbers[number], widths[number] = name.lstrip("\\"), int(width)
        elif line.startswith("b") or line[:1] in ("0","1"):
            bits, token = line[1:].split() if line.startswith("b") else (line[0],line[1:])
            check(token in numbers and len(bits)==widths[token] and set(bits)<=set("01"),
                  "missing or invalid bit")
            check(numbers[token] not in values, "ambiguous value")
            values[numbers[token]]=int(bits,2)
    check(len(values)==len(numbers)>0, "missing initial value")
    return values


def expected(path, requirements):
    values=vcd(path)
    for name,value in requirements.items():
        check(values.get(name)==value, f"{path.name} expected {name}={value}")
    return values


def check_log(work, script_name, spec, design, positive, witnesses):
    check((work/script_name).read_text()==spec, "changed commands")
    log=(work/"log").read_text()
    matches=[s for s in log.splitlines() if s.startswith("SAT ") and "finished" in s]
    result=("no model found: SUCCESS!" if positive else "model found: FAIL!")
    required=["SAT solving finished - model found:"]*len(witnesses)+["SAT proof finished - "+result]
    check(matches==required and "ERROR:" not in log, "proof or coverage result")
    check({p.name for p in work.glob("*.vcd")}==(set(witnesses) if positive else {"fault.vcd"}),
          "extra or missing counterexample")
    # The clean Yosys run does one SAT query per witness, followed
    # by a two-state proof. Each assertion must enter that proof twice.
    # The witness queries have the same assumptions as the proof.
    source=design.read_text()
    for kind,prefix,count in [
        ("assert","Import proof for assert:",2),
        ("assume","Import constraint from assume cell:",2+len(witnesses)),
    ]:
        inputs=Counter(line for line in log.splitlines() if line.startswith(prefix))
        check(len(inputs)==source.count(kind+"(") and set(inputs.values())=={count},
              "missing or repeated "+kind)
        check(all(str(design)+":" in line for line in inputs), "wrong proof source")
    for path,needs in witnesses.items():
        expected(work/path,needs)


def settings(args):
    return {key:int(val) for key,val in re.findall(r"-set-at 1 (\w+) (\d+)",args)}


def check_response(directory,rtl):
    prove.check_constants()
    cases={}
    for i,(phase,extra) in enumerate(prove.WITNESSES):
        cases[f"case{i}.vcd"]=dict(phase=phase,**settings(extra))
    for mode in ("",*prove.CASES):
        work=directory/(mode or "clean")
        spec=prove.specification(rtl,rtl.read_bytes(),mode)
        check_log(work,"service.ys",spec,HERE/"steady.sv",not mode,{} if mode else cases)
        if mode:
            expected(work/"fault.vcd",settings(prove.CASES[mode]))
    return list(cases.values())


def check_author(directory,rtl):
    cases={f"pos{i}.vcd":dict(slot=i) for i in commands.SLOTS}
    for damaged in [False,True]:
        work=directory/("short" if damaged else "clean")
        spec=commands.specification(rtl,rtl.read_bytes(),damaged)
        check((work/"upload.hex").read_text()==commands.opcodes(damaged), "wrong program")
        check_log(work,"author.ys",spec,HERE/"author.sv",not damaged,{} if damaged else cases)
        if damaged:
            obs=expected(work/"fault.vcd",{"slot":15})
            check(1<=obs["key"]<=15,"short shift on a discarded key")
    return commands.SLOTS


def inspect(chip, writer, reader):
    rtl=chip.resolve()/"src/mimic_sm.v"
    variant="d2" if b"direct_instr" in rtl.read_bytes() else "c2"
    ids=json.loads((HERE.parent/"identity.json").read_bytes())["variants"][variant]
    check(subprocess.check_output(["git","write-tree"],cwd=chip,text=True).strip()==ids["tree"],
          "different index")
    subprocess.run(["git","diff","--quiet","--","src"],cwd=chip,check=True)
    expected_rtl=subprocess.check_output(["git","show",":src/mimic_sm.v"],cwd=chip)
    check(rtl.read_bytes()==expected_rtl, "machine RTL different from index")
    authors=check_author(writer,rtl)
    readers=check_response(reader,rtl)
    return dict(variant=variant,source=ids["src"],
                files={p.name:sha256(p.read_bytes()).hexdigest()
                       for p in [rtl,HERE/"author.sv",HERE/"steady.sv",HERE/"evidence/fair.json"]},
                author=authors, service=readers, counterexamples=["short",*prove.CASES])


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("writer",type=Path)
    p.add_argument("reader",type=Path)
    args=p.parse_args()
    print(json.dumps(inspect(args.chip,args.writer,args.reader),indent=2))
