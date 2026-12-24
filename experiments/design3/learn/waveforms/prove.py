# SPDX-License-Identifier: Apache-2.0
"""Prove recorder and player step rules for arbitrary inputs and all positions."""
from argparse import ArgumentParser
import json
from pathlib import Path
from struct import iter_unpack
import subprocess

from observe import digest, expect, inspect_all

HERE=Path(__file__).resolve().parent


def programs(records):
    rows=inspect_all(records)
    expect(rows==json.loads((HERE/"records.json").read_bytes()),"foreign recording")
    reference=None
    for name,info in rows.items():
        if not info["fair"]:
            continue
        tape=(records/(name+".bin")).read_bytes()
        upload=list(iter_unpack("<HHBBIHB3x",tape[:info["setup"]*16]))
        writes=[(a,v) for p,m,f,a,v,o,u in upload if f==2]
        cfg=dict(writes)
        want={0x40:info["divider"]<<16,0x41:0x4001f000,0x42:0xc0000,0x45:0xb415ec08,
              0x48:0x20000000,0x50:0x10000,0x51:0x4000b000,0x52:(info["width"]<<20)|0x90000,
              0x55:0x4005a400,0x58:0}
        harness=(HERE/"transition.sv").read_text()
        for a,v in want.items():
            expect(cfg[a]==v and f"32'h{v:08x}" in harness,"wrong machine configuration")
        memory=[v for a,v in writes if a==28]
        local=[v for a,v in writes if a==16]
        expect(len(local)==50 and len(memory)==64 and memory[:32]==local[6:38],"wrong selector")
        record=local[38:]
        expect(record[7]==0x5000+info["width"],"wrong sampler")
        record[7]=0x5005
        payload=(memory[:32],record+[0]*20)
        if reference is None:
            reference=payload
        expect(payload==reference,"programs differ beyond sample width")
    return reference


def witnesses(capture):
    if capture:
        return ([f"-set slot {p}" for p in range(12)]
                +[f"-set slot 7 -set five 1 -set full 0 -set y {j}" for j in range(31)]
                +["-set slot 7 -set five 0 -set full 0","-set slot 7 -set full 1",
                  "-set slot 10 -set full 1","-set slot 2 -set empty 1"])
    return ([f"-set slot {i} -set playing {mode} -set enabled 1 -set slow 0"
             for mode in range(2) for i in range(32)]
            +["-set slot 31 -set playing 1 -set enabled 0",
              "-set slot 20 -set playing 1 -set enabled 1 -set slow 1 -set count 2"])


def script(path, capture, damage):
    options=[]
    if b"direct_instr" in path.read_bytes():
        options.append("-DDIRECT")
    if capture:
        options.append("-DCAPTURE")
    else:
        options.append("-DEXIT="+("16'hf100" if damage else "16'hf000"))
    content=f"""read_verilog -formal "{path}"
chparam -set SM_ID {3 if capture else 2} -set MRX 0 -set SUPPORT_COMPAT 1 mimic_sm
proc
expose mimic_sm/w:stall mimic_sm/w:cod_tx_flip mimic_sm/w:held_valid mimic_sm/w:div_cnt mimic_sm/w:div_frac
rename mimic_sm machine
read_verilog -sv -formal {" ".join(options)} "{HERE/"transition.sv"}"
prep -top trace_step -flatten
memory_map
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""
    if damage:
        bits=("-set-at 1 slot 7 -set five 1 -set full 0" if capture else
              "-set-at 1 slot 31 -set playing 1 -set enabled 1 -set slow 0")
        content+=f"sat -seq 2 -set-assumes {bits} -prove-asserts -falsify -show-inputs -show-outputs -dump_vcd fault.vcd\n"
    else:
        for n,flags in enumerate(witnesses(capture)):
            content+=f"sat -seq 1 -set-assumes {flags} -show-inputs -dump_vcd w{n}.vcd\n"
        content+="sat -seq 2 -set-assumes -prove-asserts -verify -show-inputs -show-regs -dump_vcd fail.vcd\n"
    return content


def run(chip, programs, work, capture, damage):
    work.mkdir()
    rtl=chip/"src/mimic_sm.v"
    original=digest(rtl.read_bytes())
    selector,record=programs
    record=list(record)
    if capture and damage:
        record[7]=0x5006
    for name,words in (("select",selector),("record",record)):
        (work/(name+".hex")).write_text("".join(f"{w:04x}\n" for w in words))
    ys=script(rtl,capture,damage)
    (work/"step.ys").write_text(ys)
    with (work/"log").open("w") as log:
        result=subprocess.run(["yosys","-Q","-T","step.ys"],cwd=work,stdout=log,stderr=subprocess.STDOUT)
    expect(result.returncode==0,"see "+str(work/"log"))
    log=(work/"log").read_text()
    expect(original==digest(rtl.read_bytes()),"source changed")
    expect(log.count("SAT proof finished")==1,"not one proof")
    if damage:
        expect("SAT proof finished - model found: FAIL!" in log and (work/"fault.vcd").stat().st_size,
               "undetected edit")
    else:
        cases=witnesses(capture)
        expect(log.count("SAT solving finished - model found:")==len(cases) and
               all((work/f"w{i}.vcd").stat().st_size for i in range(len(cases))),"vacuous")
        expect("SAT proof finished - no model found: SUCCESS!" in log,"not proved")
    print(work.name,"detected" if damage else f"passed, {len(cases)} witnesses",flush=True)
    return original


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("chip","records","work"):
        p.add_argument(key,type=Path)
    opts=p.parse_args()
    opts.work.mkdir()
    code=programs(opts.records)
    proved=set()
    for name,capture in (("capture",True),("play",False)):
        for change in (False,True):
            directory=opts.work/(name+("-bad" if change else ""))
            proved.add(run(opts.chip.resolve(),code,directory,capture,change))
    expect(len(proved)==1,"different machines")
    print("source",proved.pop())
