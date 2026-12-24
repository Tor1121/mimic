# SPDX-License-Identifier: Apache-2.0
"""Witness service times from reset inside the unmodified four-machine circuit."""
from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from struct import pack
import subprocess

from observe import expect,digest

HERE=Path(__file__).resolve().parent


def review(trace,first,tape):
    words,reads,writes=[],[],[]
    loaded=0
    events={}
    for line in trace.splitlines():
        if line.startswith("T "):
            _,t,*values=line.split()
            t=int(t)
            expect(t==len(events),"skipped clock")
            push,x,fill,pop,y,buffer,fetch,refill,jump,write,address,data=(
                int(v,16) for v in values)
            expect(fill==len(words)-len(reads) and fill<=1,"queue level")
            expect(buffer==len(reads)-len(writes),"store level")
            if push:
                n=len(words)
                # The pad is sampled two edges before the successful IN.
                clock=55+112*(n//32)+3*(n%32)
                expect(t==clock and fill==0,"wrong sample clock")
                at=16*(first+t-2)
                pads=int.from_bytes(tape[at:at+2],"little")
                value=0xf000 if n%32==31 else 0xe000|(pads>>11)
                expect(x==value,"pad to instruction mismatch")
                words.append((t,x))
            if pop:
                when,what=words[len(reads)]
                expect(what==y and 1<=t-when<=2 and fill==1,"wrong FIFO pop")
                reads.append(t)
            if write:
                when,what=words[len(writes)]
                expect(not (fetch or refill) and buffer and address==32+len(writes),"write conflict")
                expect(what==data and 2<=t-when<=4 and reads[len(writes)]<t,"data or latency")
                writes.append(t)
            events[t]=[push,pop,buffer,fetch,refill,jump,write]
            loaded+=fetch
        elif line.startswith("OK "):
            expect(line==f"OK {first+1730}","short replay")
        else:
            expect("$finish" in line,"unrecognized output "+line)
    expect(len(events)==1730 and f"OK {first+1730}" in trace,"missing finish")
    expect(len(words)==len(writes)==len(reads)==480 and loaded>480,"missing transfers")
    expect(digest(pack("<480H",*(d for t,d in words)))==
           json.loads((HERE/"records.json").read_text())["w5-d3"]["words"],"different page contents")
    pop=Counter(p-w[0] for p,w in zip(reads,words,strict=True))
    latency=Counter(p-w[0] for p,w in zip(writes,words,strict=True))
    longest=[[t,d,reads[i],writes[i]] for i,(t,d) in enumerate(words) if writes[i]-t==4]
    expect(latency[4]>0,"upper bound not observed")
    w=longest[0][0]
    return dict(push_to_pop=dict(sorted(pop.items())),push_to_sram=dict(sorted(latency.items())),
                observed_four=longest,page_reads=loaded,
                columns="clock push pop buffered page_fetch refill page_jump write".split(),
                example=[[t]+events[t] for t in range(w,w+5)])


def run(chip,records,work,audit=False):
    src=chip/"src"
    tape=(records/"w5-d3.bin").read_bytes()
    info=json.loads((HERE/"records.json").read_text())["w5-d3"]
    expect(digest(tape)==info["sha256"],"wrong replay")
    first=info["setup"]
    n=first+1730
    tape=tape[:16*n]
    expect(set(tape[4::16])=={0,2} and not any(tape[first*16+4::16]),"different host activity")
    rows="".join(tape[i:i+16][::-1].hex()+"\n" for i in range(0,len(tape),16))
    if audit:
        expect((work/"tape.hex").read_text()==rows,"different inputs")
        print(json.dumps(review((work/"log").read_text(),first,tape),indent=2))
        return
    work.mkdir()
    (work/"tape.hex").write_text(rows)
    sources=[src/("mimic_"+n+".v") for n in ("cfg","sm","seq","fifo","mrx","crc","core","store")]
    sources.extend([chip/"verif/replay/replay_top.v",HERE/"scope.sv"])
    subprocess.run(["iverilog","-g2012","-s","observe_capture","-I",src,"-o","scope",
                    "-DCOUNT="+str(n),"-DFIRST="+str(first),*sources],cwd=work,check=True)
    with (work/"log").open("w") as out:
        subprocess.run(["vvp","scope"],cwd=work,check=True,stdout=out,stderr=subprocess.STDOUT)
    result=review((work/"log").read_text(),first,tape)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("chip","records","work"):
        p.add_argument(name,type=Path)
    p.add_argument("--audit",action="store_true",help="read the saved tape and log")
    args=p.parse_args()
    run(args.chip.resolve(),args.records,args.work,args.audit)
