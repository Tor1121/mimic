# SPDX-License-Identifier: Apache-2.0
"""Two short proofs on the receiver, plus edge-distance witnesses."""
from argparse import ArgumentParser
from pathlib import Path
from prove import job, HERE

MONITOR="sck_rise is_cmd rw bitcnt bytecnt"
CASES=((1,1),(2,2),(2,3),(3,2),(3,3),(3,4),(4,3),(4,4))


def command(src, top, model, ports, options):
    show=" ".join("mimic_spi/w:"+key for key in ports.split())
    return f"""read_verilog -I{src} {src}/mimic_spi.v
proc
expose {show}
read_verilog -formal -sv {options} {HERE}/{model}.sv
prep -top {top} -flatten
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
"""


def events(src,out,execute=job):
    code=command(src,"separation","spacing",MONITOR,"")
    show="-show we,re,rise,cmd,wr,octet,bitpos,addr,pulse,fifo,any_left,other_left,a,b,took"
    code+=f"""select -assert-none t:$assume
sat -seq 2 -prove-asserts -verify {show} -dump_vcd receiver-failed.vcd
"""
    for side in ("we","re"):
        for fifo in (0,1):
            code+=(f"sat -seq 2 -set-at 2 fifo {fifo} -prove {side} 0 -prove-skip 1 "
                   f"-falsify {show} -dump_vcd {side}-{fifo}.vcd\n")
    log=execute(out,"events",code)
    assert log.count("SUCCESS!")==1 and log.count("FAIL!")==4
    print("two or eight detected rising edges",flush=True)


def dwell(src,out,lo,hi,execute=job):
    gap=lo+hi
    code=command(src,"dwell","dwell","sck_rise",f"-DLO={lo} -DHI={hi}")
    code+=("select -assert-none" if gap==2 else "select -assert-any")+" t:$assume\n"
    show="-show rise,sck,filter,history,sample"
    code+=f"sat -seq {gap+5} -set-assumes -prove-asserts -verify {show} -dump_vcd early{lo}{hi}.vcd\n"
    # Demand a pair at the smallest proved separation. Starting from
    # arbitrary phase, delay the first sample so both pulses can occur.
    start=6+gap
    for filt in range(1 if gap==2 else 2):
        code+=(f"sat -seq {start+gap} -set-assumes -set filter {filt} "
               f"-set-at {start} sample 1 -prove sample 0 -prove-skip {start+gap-1}"
               f" -falsify {show} -dump_vcd pulse{lo}{hi}-{filt}.vcd\n")
    log=execute(out,f"dwell{lo}{hi}",code)
    assert log.count("SUCCESS!")==1 and log.count("FAIL!")== (1 if gap==2 else 2)
    print(lo,hi,"gap",gap,flush=True)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    src=args.chip.resolve()/"src"
    args.out.mkdir()
    events(src,args.out)
    for lo,hi in CASES:
        dwell(src,args.out,lo,hi)
