# SPDX-License-Identifier: Apache-2.0
"""Recover each trace from the teaching pins. No chip model or assembler."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack, pack

# The observer does not import the workload, its assembler, or its model.
ORDER = [9,1,15,2,5,3,14,12,4,8,11,7,6,13,10,7,7,1]
SUITE = {f"w{w}-d{d}":(w,d,True,True) for w in (4,5) for d in (1,3)}
SUITE.update(priority=(5,3,False,True), alone=(5,3,False,False))


def digest(data):
    return sha256(data).hexdigest()


def expect(ok, what):
    if not ok:
        raise ValueError(what)


def waves(pins,outputs,width,divider,fair=True,workers=True):
    expect(len(pins)==len(outputs)>1730,"empty trace")
    expect(width in (4,5) and divider in (1,3), "unsupported mode")
    def tick(t):
        return (t+divider-1)//divider*divider
    def edges(bit):
        return [i for i,val in enumerate(pins) if val&bit and (i==0 or not pins[i-1]&bit)]
    expect(all((v&0x720)==0x100 for v in pins),"host selected or unexpected pin")
    lessons,queries=edges(64),edges(128)
    expect(lessons==list(range(50,1730,112)) and queries and queries[0]==1730,"lesson or query count")
    want=[256]*len(pins)
    # MOV ISR,X raises the capture marker one edge after the physical sample,
    # one edge before IN receives the result of the two sample synchronizers.
    raw=[]
    words=[]
    for begin in lessons:
        expect(pins[begin+1]&64 and not pins[begin+2]&64, "capture strobe")
        samples=[]
        for j in range(31):
            t=begin+3+j*3
            want[t+1]|=512
            value=pins[t]>>11
            expect(0<=value<(1<<width),"sample width")
            words.append(0xe000|value|(16 if width==4 else 0))
            samples.append(value)
        raw.append(samples)
        words.append(0xf000)
    # With two workers, SM1 retires at 200 + 198k. The two services
    # (selected reply and return) preserve this phase for the next query.
    gaps=set()
    available=0
    claims=[]
    for t in queries:
        expect(available+4<t and t+13<len(pins), "query overlaps previous service")
        key=pins[t]>>11
        expect(17<=key<=31 and all((p&0xf880)==(key<<11|128) for p in pins[t:t+14]),
               "unstable query")
        key-=16
        ask=tick(t+2)+2*divider
        start=end=None
        if workers and not fair:
            available=len(pins)
        else:
            grant=200+198*((ask-200+197)//198) if workers else ask
            start=tick(grant+100)
            end=start+31*divider
            again=grant+297 if workers else end
            available=tick(again+100)
            expect(available<len(pins) and again>=end, "incomplete return")
            if workers:
                gaps.update([grant+100,again+100])
            for j,x in enumerate(raw[key-1]):
                i=start+j*divider
                for step in range(divider):
                    want[i+step]|=x|(16 if width==4 else 0)
        for i in range(ask,available):
            want[i]&=~256
        claims.append([key,ask,start,end,available if start is not None else None])
        if start is None:
            break
    if workers:
        for i in (0,*range(102,len(want),99)):
            if i not in gaps:
                want[i]|=1024
    for i,(a,b) in enumerate(zip(outputs,want,strict=True)):
        expect(a==b,f"service clock {i} saw {a:04x}, expected {b:04x}")
    return dict(lessons=raw,dispatch=claims),words


def inspect(tape, info):
    expect(info["sha256"]==digest(tape) and info["clocks"]*16==len(tape),"bad tape digest")
    expect(len(tape)%16==0 and not any(any(tape[i::16]) for i in (13,14,15)),"reserved bits")
    sequence=list(iter_unpack("<HHBBIHB3x",tape))
    setup,stop=info["setup"],info["stop"]
    service=sequence[setup:stop]
    expect(setup==395+info["fair"] and len(sequence)==stop+1373,
           "run boundary")
    upload=sequence[:setup]
    expect(all(p==256 and m==0 and f in (0,2) and out==0
               and oe==(31 if i>=setup-4 else 0)
               for i,(p,m,f,a,v,out,oe) in enumerate(upload)), "unexpected upload")
    expect(all(f or (a==0 and v==0) for p,m,f,a,v,*_ in sequence),"dirty idle bus")
    ops=[(a,v) for _,_,f,a,v,*_ in upload if f]
    expect(len(ops)==173+info["fair"] and
           [v for a,v in ops if a==0x6b]==([1] if info["fair"] else []),
           "arbitration setup")
    expect(ops[-4:]==[(86,0xe01 if info["width"]==4 else 0x700),(86,0xf000),
                      (31,0xb2000020),(0,0xf0f if info["workers"] else 0xc0c)],
           "recorder or enable setup")
    expect(all(f==0 and oe==31 and mid==0 for p,mid,f,a,v,out,oe in service),
           "non-silent host or unexpected output enable")
    for i,(p,*_) in enumerate(sequence):
        if i:
            expect((p&31)==(sequence[i-1][5]&sequence[i-1][6]),f"missing loopback {i}")
    pins=[r[0] for r in service]
    outputs=[r[5] for r in service]
    expect((len(service)-1730)==700*len(info["order"]),"query schedule")
    expect([v>>11 for v in pins[1730::700]]==[16+i for i in info["order"]],"query identity")
    record,words=waves(pins,outputs,info["width"],info["divider"],info["fair"],info["workers"])
    suffix=sequence[stop:]
    expect(all((p,m,o,u)==(256,0,outputs[-1],31) for p,m,_,_,_,o,u in suffix),
           "unexpected pins while stopped")
    tail_commands=[(f,a,v) for p,m,f,a,v,*_ in suffix]
    tail_expect=[(2,0,0)]+[(0,0,0)]*410+[(2,27,32),(0,0,0)]
    for w in words:
        tail_expect.extend([(12,28,w),(0,0,0)])
    expect(tail_commands==tail_expect,"wrong readback or extra write")
    reads=[w for p,mid,f,a,w,*_ in suffix if f==12 and a==28]
    expect(reads==info["memory"]==words,"not all 480 generated instructions match")
    expect([w for _,_,f,a,w,*_ in sequence[:setup] if f==2 and a==27]==[0,512],
           "unexpected program upload")
    expect(len([w for _,_,f,a,w,*_ in sequence[:setup] if f==2 and a==28])==64,
           "unexpected payload upload")
    summary={k:info[k] for k in ("width","divider","seed","fair","workers","setup","stop","clocks","sha256")}
    summary.update(upload=digest(tape[:setup*16]),words=digest(pack("<480H",*words)),
                   pins=digest(pack("<"+"H"*len(outputs),*outputs)),dispatch=record["dispatch"])
    return summary


def inspect_all(root):
    rows={}
    expect({p.stem for p in root.glob("*.json")}==set(SUITE)==
           {p.stem for p in root.glob("*.bin")},"missing or unexpected recordings")
    for key,config in sorted(SUITE.items()):
        info=json.loads((root/(key+".json")).read_bytes())
        expect(tuple(info[k] for k in ("width","divider","fair","workers"))==config
               and type(info["fair"]) is type(info["workers"]) is bool,"wrong program")
        expect(info["seed"]==119 and info["order"]==(ORDER[:3] if key=="priority" else ORDER),
               "wrong stimulus")
        rows[key]=inspect((root/(key+".bin")).read_bytes(),info)
    for width in (4,5):
        group=[d for d in rows.values() if d["width"]==width]
        expect(len({d["words"] for d in group})==1,"different lessons")
        expect(len({d["pins"] for d in group})==len(group),"missing control")
    return rows


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    opts=p.parse_args()
    print(json.dumps(inspect_all(opts.root),indent=2))
