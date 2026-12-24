# SPDX-License-Identifier: Apache-2.0
"""Prove that recording every third clock stays lossless under page traffic."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
from observe import digest, expect

HERE=Path(__file__).resolve().parent
SIGNALS=("m_addr m_din m_ren m_wen f_page refill ptr pg_busy pg_have pg_jump pg_word "
         "wait_q fair_pages rx_have rx_run rx_addr rx_end rx_sm rx_word rx_look rx_poke "
         "rx_wr tx_run tx_have ans_have").split()
SHOW=("action,op,step,page_ok,quiet,ready,wr,rd,fill,rx_run,rx_end,rx_sm,rx_addr,dest,address,"
      "next_slot,push,pop,rx_have,m_wen,refill,f_page,ptr,setup,go,busy,have,jump,word,previous,popped")
CASES={
    "configure":"-set-at 1 action 0",
    "blank":"-set-at 1 action 1 -set-at 1 rx_have 1 -set-at 1 f_page 1",
    "first":"-set-at 1 next_slot 32 -set-at 1 rx_have 0",
    "last":"-set-at 1 next_slot 511 -set-at 1 rx_have 1",
    "alias":"-set-at 1 rx_have 1 -set-at 1 m_wen 1 -set-at 2 refill 1",
    "both":"-set-at 2 m_wen 1 -set-at 2 pop 1",
    "fast":"-set-at 1 rx_have 0 -set-at 2 pop 1 -set-at 3 m_wen 1",
    "late":"-set-at 1 rx_have 0 -set-at 2 pop 0 -set-at 3 pop 1",
    "four":"-set-at 1 rx_have 0 -set-at 4 rx_have 1 -set-at 4 f_page 1",
}
for ring in range(4):
    CASES["pointer"+str(ring)]="-set-at 1 wr "+str(ring)


def script(chip,wrong=False):
    src=chip/"src"
    exposed=" ".join("mimic_store/w:"+n for n in SIGNALS)
    job=f"""read_verilog -I{src} {src}/mimic_seq.v {src}/mimic_store.v {src}/mimic_fifo.v
proc
expose -input mimic_store/w:m_dout
expose {exposed}
expose mimic_fifo/w:rx_wr mimic_fifo/w:rx_rd
read_verilog -formal -sv -DRX_TOP=4'd{8 if wrong else 0} {HERE}/drain.sv
prep -top drain -flatten
memory_map
async2sync
opt_clean
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
"""
    sat="sat -seq 4 -set-assumes"
    job+=f"{sat} -prove-asserts {'-falsify' if wrong else '-verify'} -show {SHOW} -dump_vcd fail.vcd\n"
    if not wrong:
        for key,options in CASES.items():
            action="" if key in ("configure","blank") else "-set-at 1 action 2"
            job+=f"{sat} {action} {options} -show {SHOW} -dump_vcd {key}.vcd\n"
    return job


def run(chip,work,wrong):
    work.mkdir()
    (work/"drain.ys").write_text(script(chip,wrong))
    with (work/"log").open("w") as log:
        status=subprocess.run(["yosys","-Q","-T","drain.ys"],cwd=work,
                              stdout=log,stderr=subprocess.STDOUT)
    expect(status.returncode==0,"inspect "+str(work/"log"))
    log=(work/"log").read_text()
    expect(log.count("SAT proof finished")==1,"proof count")
    if wrong:
        expect("SAT proof finished - model found: FAIL!" in log and
               (work/"fail.vcd").stat().st_size,"wrong lane accepted")
    else:
        expect("SAT proof finished - no model found: SUCCESS!" in log,"invariant failed")
        expect(log.count("SAT solving finished - model found:")==len(CASES) and
               all((work/(key+".vcd")).stat().st_size for key in CASES),"empty case")
    print(work.name,"detected" if wrong else f"passed with {len(CASES)} cases",flush=True)


def sources(chip):
    src=chip/"src"
    return {file.name:digest(file.read_bytes()) for file in
            [src/("mimic_"+n+".v") for n in ("fifo","store","seq")]+
            [src/"mimic_regs.vh",HERE/"drain.sv",HERE/"drain.py"]}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("work",type=Path)
    args=p.parse_args()
    chip=args.chip.resolve()
    args.work.mkdir()
    before=sources(chip)
    for wrong in (False,True):
        run(chip,args.work/("high" if wrong else "low"),wrong)
    expect(before==sources(chip),"source changed")
    record=dict(inputs=before,witnesses=list(CASES),wrong_lane="detected")
    (args.work/"drain.json").write_text(json.dumps(record,indent=2)+"\n")
