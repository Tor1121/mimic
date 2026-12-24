# SPDX-License-Identifier: Apache-2.0
"""Read the four machine proof directories and compare with the real upload."""
from argparse import ArgumentParser
import json
import re
from pathlib import Path
from observe import digest, expect
from prove import programs, script, witnesses

HERE=Path(__file__).resolve().parent


def check_vector(trace,wanted,changed):
    # Yosys starts the dump at zero. Index one is the initial vector
    # and does not get its own time delimiter.
    delimiters=[int(t) for t in re.findall(r"^#(\d+)$",trace,re.M)]
    expect(delimiters==([0,2,3] if changed else [0,2]),"wrong trace length")
    lines=trace.split("#0\n",1)[1].split("\n#2",1)[0].splitlines()
    names={r.split()[4].lstrip(chr(92)):r.split()[3]
           for r in trace.splitlines() if r.startswith("$var wire ")}
    first={}
    for line in lines:
        if line.startswith("b"):
            bits,symbol=line[1:].split()
        elif line.startswith(("0","1")):
            bits,symbol=line[0],line[1:]
        else:
            continue
        if set(bits)<={"0","1"}:
            first[symbol]=int(bits,2)
    expect(first[names["second"]]==0,"missing initial vector")
    for name,n in re.findall(r"-set (\w+) (\d+)",wanted):
        if name in ("y","count"):
            # Internal derived values are fixed in the checked SAT job.
            continue
        expect(first[names[name]]==int(n),"wrong value on "+name)


def read(chip,records,root):
    machine=chip/"src/mimic_sm.v"
    selector,recorder=programs(records)
    files=(machine,HERE/"transition.sv",HERE/"prove.py",HERE/"records.json")
    report=dict(inputs={p.name:digest(p.read_bytes()) for p in files})
    for kind,capture in (("play",False),("capture",True)):
        for changed in (False,True):
            name=kind+("-bad" if changed else "")
            work=root/name
            expect((work/"step.ys").read_text()==script(machine,capture,changed),"different job")
            for key,words in (("record",recorder),("select",selector)):
                want=list(words)
                if changed and capture and key=="record":
                    want[7]=0x5006
                expect((work/(key+".hex")).read_text()=="".join(f"{w:04x}\n" for w in want),
                       "different instructions")
            log=(work/"log").read_text()
            goal="model found: FAIL!" if changed else "no model found: SUCCESS!"
            count=0 if changed else len(witnesses(capture))
            checks=11 if capture else 12
            expect(log.count("SAT proof finished")==1 and
                   "SAT proof finished - "+goal in log and "ERROR:" not in log,"unexpected verdict")
            expect(log.count("Import proof for assert:")==2*checks and
                   log.count("Import constraint from assume")==2*(count+2),"changed properties")
            expect(log.count("SAT solving finished - model found:")==count,"missing evidence")
            paths=["fault.vcd"] if changed else [f"w{i}.vcd" for i in range(count)]
            expect(set(paths)=={f.name for f in work.glob("*.vcd")},"different witnesses")
            assignments=(["-set slot 7 -set five 1 -set full 0" if capture else
                          "-set slot 31 -set playing 1 -set enabled 1 -set slow 0"]
                         if changed else witnesses(capture))
            for file,flags in zip(paths,assignments,strict=True):
                trace=(work/file).read_text()
                expect("$enddefinitions" in trace,"empty witness")
                check_vector(trace,flags,changed)
            report[name]=dict(assertions=checks,witnesses=count,
                result="counterexample" if changed else "proved")
    return report


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("chip","records","proof"):
        p.add_argument(key,type=Path)
    args=p.parse_args()
    print(json.dumps(read(args.chip.resolve(),args.records,args.proof),indent=2))
