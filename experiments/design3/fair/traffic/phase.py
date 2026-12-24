# SPDX-License-Identifier: Apache-2.0
"""Check fixed-phase service and exercise aligned and misaligned strobes."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from prove import EXPOSE, HERE, job

WATCH=("id owner hold pend pages_en addr fair_pages duplicate ask jump busy wait_q setup go "
       "ew refill rx_at_ptr h_bus left turns delay")
SHOW=("id,owner,busy,hold,pend,phase,credit,delay,left,budget,grant,duplicate,"
      "conflict,jump,slot,h_re,h_we,h_addr,ask,go,setup,ew,refill,rx_at_ptr")
TOGETHER="-set-at 1 busy 0 -set-at 1 pages_en 15 -set-at 1 page_mask 1048575 -set-at 1 choose 3"
CASES={
    "tied":TOGETHER+" -set-at 1 slot 2 -set-at 2 budget 397 -set-at 2 grant 298",
    "offset":TOGETHER+" -set-at 1 slot 1 -set-at 2 budget 396 -set-at 2 grant 297",
    "duplicate":"-set-at 1 duplicate 1 -set-at 1 budget 496 -set-at 1 grant 397",
    "word":"-set-at 1 h_we 1 -set-at 1 h_addr 38 -set-at 1 conflict 1 -set-at 1 left 98",
    "jump":"-set-at 1 h_re 1 -set-at 1 h_addr 87 -set-at 1 conflict 1 -set-at 1 left 2",
    "handoff":"-set-at 1 jump 1 -set-at 1 credit 0 -set-at 2 busy 1 -set-at 2 credit 0",
    "poll":"-set-at 1 h_re 1 -set-at 1 h_addr 29 -set-at 1 slot 2 -set-at 1 busy 1",
}


def script(src,wrong):
    sat=f"sat -seq 2 -set-assumes -show {SHOW}"
    text=f"""read_verilog -I{src} {src}/mimic_seq.v {src}/mimic_store.v
proc
expose -input mimic_store/w:m_dout
expose {' '.join('mimic_store/w:'+k for k in EXPOSE.split())}
read_verilog -formal -sv -DSTRUCTURE {HERE.parent}/progress.sv
proc
expose {' '.join('progress/w:'+k for k in WATCH.split())}
read_verilog -formal -sv {'-DOFF_PHASE' if wrong else ''} {HERE}/phase.sv
hierarchy -check -top phase_test
proc
flatten
memory_collect
opt_clean
async2sync
opt_expr -keepdc
opt_clean
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""
    if wrong:
        return text+(sat+" -set-at 1 h_addr 38 -set-at 1 h_we 1 -set-at 1 conflict 1 "
                     "-set-at 1 slot 1 -prove-asserts -falsify -dump_vcd shifted.vcd\n")
    text+=sat+" -prove-asserts -verify -dump_vcd failure.vcd\n"
    for name,options in CASES.items():
        text+=f"{sat} {options} -dump_vcd {name}.vcd\n"
    return text


def sources(src):
    inputs=[src/"mimic_seq.v",src/"mimic_store.v",src/"mimic_regs.vh",
            HERE/"phase.py",HERE/"phase.sv",HERE.parent/"progress.sv"]
    return {p.name:sha256(p.read_bytes()).hexdigest() for p in inputs}


def run(src,work,review):
    if not review:
        work.mkdir()
    files=sources(src)
    report=dict(inputs=files,aligned="proved",off_phase="detected",cases=list(CASES))
    for key in ("aligned","shifted"):
        wrong=key=="shifted"
        code=script(src,wrong)
        if not review:
            job(work,key,code)
        if (work/(key+".ys")).read_text()!=code:
            raise ValueError("wrong induction")
        output=(work/(key+".log")).read_text()
        goal="model found: FAIL!" if wrong else "no model found: SUCCESS!"
        if (output.count("SAT proof finished")!=1 or "SAT proof finished - "+goal not in output or
                "ERROR:" in output or "Import proof for assert:" not in output):
            raise ValueError("unexpected verdict")
        paths=[key] if wrong else CASES
        if output.count("SAT solving finished - model found:")!=(0 if wrong else len(paths)):
            raise ValueError("missing case")
        for name in paths:
            if "$enddefinitions" not in (work/(name+".vcd")).read_text():
                raise ValueError("missing trace")
    if sources(src)!=files:
        raise ValueError("changed source")
    return report


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("--review",action="store_true")
    opts=p.parse_args()
    print(json.dumps(run(opts.chip.resolve()/"src",opts.work,opts.review),indent=2))
