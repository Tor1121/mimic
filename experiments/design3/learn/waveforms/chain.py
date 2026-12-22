# SPDX-License-Identifier: Apache-2.0
"""Learn complete SPI writes, play into a second package, decode its four serial outputs."""
from argparse import ArgumentParser
import json
from pathlib import Path
from struct import pack
import subprocess

from lessons import IDLE, ORDER, PITCH, START, book, exercise
from observe import digest, expect, waves

MODES=("clean","key","lesson","jumper","missing-clock","new")
CABLE=1<<25
RUN=1<<24


class Upload:
    def __init__(self):
        self.operations=[]

    def write(self,address,data):
        self.operations.append((address,data))


def preload(operations):
    stream=[]
    for address,value in operations:
        stream.extend([0]*8)
        width=2 if address==16 else 4
        for b in bytes([address|128])+value.to_bytes(width,"little"):
            for i in range(7,-1,-1):
                pin=(b>>i & 1)<<2
                stream.extend([pin]*3+[pin|2]*3)
        stream.extend([0]*6+[1]*10)
    return stream


def host_commands():
    from mimic.store import StoreHost
    from sample import install, receive
    first,second=Upload(),Upload()
    install(StoreHost(first),3,width=5)
    receive(StoreHost(second))
    return first.operations,second.operations


def setup():
    first,second=host_commands()
    a,b=preload(first),preload(second)
    expect(len(a)>=len(b) and len(a)>0,"boot alignment")
    b+=[1]*(len(a)-len(b))
    return [IDLE|(1<<16)]*96 + [RUN|IDLE|(1<<16)]*32 + [
        RUN|(x<<8)|(y<<16) for x,y in zip(a,b,strict=True)]


def stimulus(prefix,mode,seed=119):
    expect(mode in MODES,"unknown mode")
    data=book(seed+(mode=="new"),5)
    order=list(ORDER)
    if mode=="key":
        order[order.index(7)]=3
    levels=exercise(data,order)
    base=START+6*PITCH+3
    if mode=="lesson":
        # Change one payload bit at the two training sample instants
        # that cover the low and high halves. Leave adjacent inputs alone.
        for j in (17,18):
            levels[base+3*j]^=1<<12
    if mode=="missing-clock":
        expect(levels[base+3*20]&(1<<11),"clock high at final nibble")
        levels[base+3*20]^=1<<11
    # Enable takes effect 5 samples after the final rising SCK. The
    # command still includes 14 trailing quiet service clocks. The
    # cable now replaces the right hand host until the run is over.
    origin=len(prefix)-14
    seq=prefix + [RUN|CABLE|p for p in levels[14:]]
    if mode=="jumper":
        # Corrupt the listener's DQ0 on the first reply to query 7.
        # Neither chip receives the other chip's expected values.
        t=1730+700*ORDER.index(7)
        ask=((t+4)//3)*3+6
        start=300+198*((ask-200+197)//198)
        n=origin+start+1+3*17
        for i in range(n,n+6):
            seq[i]^=4<<16
    return "".join(f"{w:08x}\n" for w in seq).encode()


def read_upload(high):
    """Recover literal single-wire transactions, including 16-bit program writes."""
    packets=[]
    prev=1
    bits=[]
    for w in high:
        expect(w<8,"setup used unexpected pins")
        if w&1:
            if not prev&1:
                expect(len(bits) in (24,40),"incomplete boot")
                data=int("".join(bits),2).to_bytes(len(bits)//8,"big")
                expect(data[0]&128,"not a host write")
                packets.append((data[0]&127,int.from_bytes(data[1:],"little")))
                bits=[]
        elif not prev&2 and w&2:
            expect(w^prev==2,"unstable boot data")
            bits.append(str(w>>2))
        prev=w
    expect(not bits and prev==1,"unfinished upload")
    return packets


def transactions(pins):
    active=False
    previous=1
    packets=[]
    for t,w in enumerate(pins):
        expect(0<=w<64,"wrong inputs")
        if (w&1)==0:
            if not active:
                active=True
                start=t
                rises=[]
            if w&2 and not previous&2:
                expect(t>=3 and pins[t-3:t]==[w^2]*3 and pins[t:t+3]==[w]*3,"SCK or data width")
                rises.append((t,w>>2))
        elif active:
            active=False
            expect(9<=len(rises)<=14,"bad command shape")
            command=0
            for _,b in rises[:8]:
                expect(b<=1,"non-serial address")
                command=2*command+b
            expect(command in (0xa6,0xb6,0xc6,0xd6),"not a FIFO write")
            data=[(rises[j][0],rises[j-1][1]*16+rises[j][1]) for j in range(9,len(rises),2)]
            packets.append((start,t,command,data,len(rises)%2))
        else:
            expect(w==1,"clock or data active outside select")
        previous=w
    expect(not active,"incomplete playback")
    return packets


def serial(outputs,packets):
    """Use the observed FIFO strobes to predict every UART bit, including start and stop."""
    want=[15]*len(outputs)
    events=[]
    for selected,off,command,payload,partial in packets:
        lane=(command-0xa6)//16
        available=selected
        for rise,data in payload:
            start=max(available,rise+7)
            available=start+40
            expect(available<off,"UART frame outside transaction")
            bits=[0,*[(data>>bit)&1 for bit in range(8)],1]
            for j,bit in enumerate(bits):
                for i in range(start+4*j,start+4*j+4):
                    if not bit:
                        want[i]&=~(1<<lane)
            events.append((start,lane,data))
    for t,(a,b) in enumerate(zip(outputs,want,strict=True)):
        expect(a==b,f"serial mismatch at {t}, got {a:x} expected {b:x}")
    return events


def audit(drive,trace):
    seq=[int(w,16) for w in drive.splitlines()]
    lines=trace.splitlines()
    expect(len(lines)==len(seq)+1 and lines[-1]==f"DONE {len(seq)}".encode(),"missing cycles")
    rows=[[int(x,16) for x in line.split()] for line in lines[:-1]]
    expect(all(len(r)==3 and r[0]<1<<24 and r[1]<256 and r[2]<1<<24 for r in rows),"bad trace")
    plug=next(i for i,w in enumerate(seq) if w&CABLE)
    expect(all((w>>24)==(0 if i<96 else 1 if i<plug else 3) and not w&31
               for i,w in enumerate(seq)),"reset or jumper changed")
    a=[r[0] for r in rows]
    b=[r[2] for r in rows]
    origin=next(i for i in range(128,len(seq)) if a[i]&1024)
    expect(plug-origin==14,"wrong launch")
    expect(all(not v&0xff00ff for v in b),"second chip drove bidirectional pins")
    expect(all(v>>16==31 for v in a[origin:]),"output enables")
    expect(all(w&0x700==256 for w in seq[plug:]),"host active after upload")
    # The first 14 clocks finish CS deassertion with no training or query.
    levels=[IDLE]*14+[s&65535 for s in seq[plug:]]
    signals=[x&0xf7ff for x in a[origin:]]
    taken,words=waves(levels,signals,5,3)
    host=read_upload([s>>8&255 for s in seq[:plug]])
    listener=read_upload([r[1] for r in rows[:plug]])
    expect((host,listener)==host_commands(),"setup changed")
    for i,(cmd,row) in enumerate(zip(seq,rows,strict=True)):
        want=(cmd>>16)&255
        if i>=plug:
            want^=(a[i-1]&31)*2 | (a[i-1]>>8&1)
        expect(row[1]==want,f"wire state {i}")
    sourced=[(v&31)*2 | (v>>8&1) for v in a[plug-1:-1]]
    outgoing=transactions(sourced)
    incoming=transactions([r[1] for r in rows[plug:]])
    observed=[(v>>12)&15 for v in b[plug:]]
    events=serial(observed,incoming)
    expect(len(outgoing)==len(incoming)==len(taken["dispatch"]),"lost transaction")
    return dict(input_sha256=digest(drive),trace_sha256=digest(trace),
                service=origin,plug=plug,clocks=len(seq),writes=[len(host),len(listener)],
                upload_sha256=digest(b"".join(drive.splitlines()[:plug])),
                outputs_sha256=digest(pack("<"+"H"*len(signals),*signals)),
                words_sha256=digest(pack("<480H",*words)),
                order=[r[0] for r in taken["dispatch"]], sent=outgoing, received=incoming,
                serial=events)


def run(sim,folder,mode,seed):
    drive=stimulus(setup(),mode,seed)
    (folder/(mode+".hex")).write_bytes(drive)
    result=subprocess.run([sim], input=drive, capture_output=True)
    expect(not result.returncode, f"simulation {result.returncode} {result.stderr[-240:]}")
    (folder/(mode+".trace")).write_bytes(result.stdout)
    return audit(drive,result.stdout)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("sim",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--seed",type=int,default=119)
    p.add_argument("--all",action="store_true")
    args=p.parse_args()
    args.out.mkdir()
    for mode in MODES if args.all else ("clean",):
        summary=run(args.sim,args.out,mode,args.seed)
        (args.out/(mode+".json")).write_text(json.dumps(summary,indent=2)+"\n")
        print(mode,summary["clocks"],len(summary["serial"]),summary["outputs_sha256"],flush=True)
