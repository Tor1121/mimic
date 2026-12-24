# SPDX-License-Identifier: Apache-2.0
"""Bound the work delayed by arbitrary strobe trains and prove the physical spacing cases."""
from argparse import ArgumentParser
import json
from pathlib import Path
from prove import HERE, job


def window(src, out, h):
    faster = 4*h
    ordinary = 16*h
    code = f"""read_verilog -I{src} {src}/mimic_spi.v
read_verilog -formal -sv -DHALF={h} {HERE}/spi.sv
prep -top wires -flatten
async2sync
chformal -lower
opt_clean
check -assert
select -assert-any t:$assert
select -assert-any t:$assume
sat -seq {ordinary+5} -set-assumes -prove-asserts -verify -show pulse,we,re,addr,fifo,last,long_word,sck,filter -dump_vcd wrong{h}.vcd
"""
    # First pair permitted by these bounds. The fastest rate needs the
    # filter off for conforming writes. The slowest suffices for reads.
    side = "re" if h==4 else "we"
    for filt in ([0] if h==2 else [0,1]):
        code += (f"sat -seq {6+faster} -set-assumes -set filter {filt} "
                 f"-set-at 6 {side} 1 -set-at 6 fifo 1 -set-at {6+faster} fifo 1 "
                 f"-prove {side} 0 -prove-skip {5+faster} -falsify -show pulse,we,re,addr,sck,fifo,filter "
                 f"-dump_vcd gap{h}-{filt}.vcd\n")
    log = job(out,f"pace{h}",code)
    assert log.count("SUCCESS!")==1 and log.count("FAIL!")== (1 if h==2 else 2)
    print("pin samples",h,"or more per half, gaps",faster,ordinary,flush=True)


def maximum(short, n):
    """Cost of the most expensive sequence ending here in a given class.

    Rows are best achievable totals up to and including edge t. Appending
    a strobe on t takes the best prior row respecting the gap between
    the two actual classes. An empty prefix is always an option.
    """
    a, b = [0], [0]
    out = [0]
    long = 4*short
    for t in range(1,n+1):
        new_a = 1+max(a[max(0,t-short)],b[max(0,t-long)])
        new_b = 3+max(a[max(0,t-long)],b[max(0,t-long)])
        a.append(max(a[-1], new_a))
        b.append(max(b[-1], new_b))
        out.append(max(a[-1],b[-1]))
    return out


def bounds():
    result = {}
    for gap in (4,8,10,12,14,16):
        cost = maximum(gap,720)
        ceil = lambda n,d: (n+d-1)//d
        assert all(cost[t]==ceil(t,gap) for t in range(6*gap,len(cost)))
        budgets = {}
        for work in (297,298,396,397,496):
            finish = next(t for t,m in enumerate(cost) if t-m>=work)
            assert finish==ceil(work*gap,gap-1)
            budgets[work]=finish
        result[gap]=dict(fifo=gap,other=4*gap,bounds=budgets)
    return result


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p=ArgumentParser(description=__doc__)
    p.add_argument("--chip",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--half",nargs="+",choices=[2,3,4],type=int,default=[2,3,4])
    args=p.parse_args()
    if bool(args.chip)!=bool(args.out):
        p.error("Proving pin gaps takes both --chip and --out")
    print(json.dumps(bounds(),indent=2),flush=True)
    if args.chip:
        args.out.mkdir()
        for h in args.half:
            window(args.chip.resolve()/"src",args.out.resolve(),h)


if __name__=="__main__":
    main()
